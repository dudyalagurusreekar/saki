"""
SAKI Phase 5C — Unit & Integration Tests (Parts 3, 4 & 5)
=========================================================
Tests:
  * Phase 5C motion library clip registration & fallback resolution
  * Rejected clip exclusion (ML_turn_around, ML_walk_natural)
  * Anti-repetition gesture selection across consecutive turns
  * Unified Context & Behaviour Engine lifecycle (LISTENING -> THINKING -> SPEAKING -> IDLE & INTERRUPTED)
  * Controlled Proactive Behaviour (user toggle, busy suppression, cooldowns, no-repeat)
  * FastAPI behavior endpoints (/context, /phase, /proactive/config, /proactive/evaluate, /phase5c-model)
"""

import os
import unittest

from backend.routes.behavior import (
    EnvironmentInteractionRequest,
    PhaseTransitionRequest,
    ProactiveConfigPatch,
    evaluate_proactive_tick,
    get_context_behavior_state,
    get_isolated_phase5c_model,
    transition_avatar_phase,
    trigger_environment_interaction,
    update_proactive_config,
)
from backend.routes.voice import SpeakRequest, synthesize_json
from backend.services.animation_state_machine import (
    AnimationPriority,
    AnimationState,
    AnimationStateMachine,
    PHASE5C_MOTION_LIBRARY_CLIPS,
    REJECTED_MOTION_CLIPS,
    clip_is_motion_library,
    clip_is_supported,
    fallback_clip_for,
)
from backend.services.animation_state_manager import (
    AnimationCommand,
    AnimationStateManager,
    CommandStatus,
)
from backend.services.gesture_coordinator import GestureCoordinator
from backend.services.llm_memory_extractor import (
    extract_and_validate_memories_with_llm,
    parse_llm_memory_json,
)
from backend.services.memory_service import get_categorized_memories, update_memory
from backend.services.multilingual_service import multilingual_service
from backend.services.tts_service import indic_to_phonetic_latin
from backend.services.context_behavior_engine import (
    ContextBehaviorEngine,
    InteractionMode,
    MicPermissionState,
    TurnPhase,
)
from backend.services.proactive_behavior import ProactiveBehaviorManager


class TestPhase5CMotionEngine(unittest.TestCase):
    def test_16_approved_ml_clips_and_rejected_excluded(self):
        self.assertEqual(len(PHASE5C_MOTION_LIBRARY_CLIPS), 16)
        for clip in PHASE5C_MOTION_LIBRARY_CLIPS:
            self.assertTrue(clip_is_motion_library(clip))
            self.assertTrue(clip_is_supported(clip))
        for bad in REJECTED_MOTION_CLIPS:
            self.assertFalse(clip_is_supported(bad))

    def test_manager_accepts_ml_and_rejects_pruned(self):
        mgr = AnimationStateManager(state_machine=AnimationStateMachine(prefer_motion_library=True))
        ok_cmd = AnimationCommand(
            animation_id="ML_open_palm_conversation",
            state="SPEAKING",
            priority="normal",
            loop=False,
            transition_duration=0.40,
            request_id="req_ml_1",
        )
        ok, _ = mgr.validate_command(ok_cmd)
        self.assertTrue(ok)

        bad_cmd = AnimationCommand(
            animation_id="ML_turn_around",
            state="TURNING",
            priority="normal",
            loop=False,
            transition_duration=0.40,
            request_id="req_ml_bad",
        )
        ok_bad, _ = mgr.validate_command(bad_cmd)
        self.assertFalse(ok_bad)

    def test_cooldown_and_fallback_behavior(self):
        mgr = AnimationStateManager(state_machine=AnimationStateMachine(prefer_motion_library=True))
        c1 = mgr.request_transition(
            AnimationState.SPEAKING,
            clip="ML_explain_hands",
            request_id="r1",
            force=True,
        )
        self.assertIsNotNone(c1)
        self.assertEqual(c1.animation_id, "ML_explain_hands")

        # Within cooldown window, fallback clip is selected cleanly
        c2 = mgr.request_transition(
            AnimationState.SPEAKING,
            clip="ML_explain_hands",
            request_id="r2",
            min_cooldown_seconds=60.0,
        )
        self.assertEqual(c2.animation_id, fallback_clip_for("ML_explain_hands"))
        self.assertGreaterEqual(mgr.get_stats()["cooldown_skips"], 1)

        # Rejected clip falls back safely
        c3 = mgr.request_transition(
            AnimationState.SPEAKING,
            clip="ML_turn_around",
            request_id="r3",
            force=True,
        )
        self.assertTrue(clip_is_supported(c3.animation_id))
        self.assertEqual(c3.status, CommandStatus.FALLBACK.value)

    def test_anti_repetition_across_consecutive_explains(self):
        coord = GestureCoordinator()
        selected_clips = []
        for idx in range(5):
            g = coord.select_motion_gesture(
                intent="explain",
                emotion="friendly",
                query="please tell me more about this",
                request_id=f"req_{idx}",
                cooldown_seconds=0.0,
            )
            selected_clips.append(g.clip)
            self.assertNotIn(g.clip, REJECTED_MOTION_CLIPS)
        for i in range(1, len(selected_clips)):
            self.assertNotEqual(selected_clips[i], selected_clips[i - 1])


class TestContextAndProactiveEngine(unittest.TestCase):
    def setUp(self):
        self.sm = AnimationStateManager(
            state_machine=AnimationStateMachine(prefer_motion_library=True, prefer_saki_library=False)
        )
        self.coord = GestureCoordinator()
        self.ctx_engine = ContextBehaviorEngine(
            state_manager=self.sm,
            coordinator=self.coord,
            prefer_motion_library=True,
            prefer_saki_library=False,
        )
        self.proactive = ProactiveBehaviorManager(
            context_engine=self.ctx_engine,
            state_manager=self.sm,
        )

    def test_turn_lifecycle_listening_thinking_speaking_idle(self):
        conv = "conv_lifecycle_test"
        c_listen = self.ctx_engine.on_user_listening(conv, interaction_mode="voice", mic_state="granted")
        ctx = self.ctx_engine.get_context(conv)
        self.assertEqual(ctx.phase, TurnPhase.LISTENING)
        self.assertTrue(ctx.user_speaking)
        self.assertEqual(ctx.mic_permission_state, MicPermissionState.GRANTED)
        self.assertEqual(c_listen.animation_id, "ML_gentle_nod")

        c_think = self.ctx_engine.on_thinking_started(conv, turn_id="t1", query="why does this happen?", emotion="thoughtful")
        self.assertEqual(ctx.phase, TurnPhase.THINKING)
        self.assertTrue(ctx.saki_thinking)
        self.assertEqual(ctx.gaze, "thinking_away")
        self.assertEqual(c_think.animation_id, "ML_thinking_look")

        c_speak = self.ctx_engine.on_speech_started(conv, turn_id="t1", query="explain clearly", intent="explain", emotion="friendly")
        self.assertEqual(ctx.phase, TurnPhase.SPEAKING)
        self.assertTrue(ctx.saki_speaking)
        self.assertEqual(ctx.gaze, "user")
        self.assertIn(c_speak.animation_id, PHASE5C_MOTION_LIBRARY_CLIPS)

        c_idle = self.ctx_engine.on_turn_completed(conv, turn_id="t1")
        self.assertEqual(ctx.phase, TurnPhase.IDLE)
        self.assertFalse(ctx.is_busy())
        self.assertEqual(c_idle.animation_id, "ML_idle_relaxed")

    def test_interruption_preempts_speaking_immediately(self):
        conv = "conv_barge_in"
        self.ctx_engine.on_speech_started(conv, turn_id="t2", query="hello", intent="explain")
        cmd = self.ctx_engine.on_interrupted(conv, turn_id="t2", reason="user_barge_in")
        ctx = self.ctx_engine.get_context(conv)
        self.assertEqual(ctx.phase, TurnPhase.INTERRUPTED)
        self.assertTrue(ctx.user_interrupted)
        self.assertFalse(ctx.saki_speaking)
        self.assertEqual(cmd.priority, AnimationPriority.INTERRUPT.value)
        self.assertEqual(cmd.animation_id, "ML_gentle_nod")

    def test_proactive_toggle_busy_suppression_cooldown_and_no_repeat(self):
        conv = "conv_proactive_test"
        self.ctx_engine.on_turn_completed(conv, turn_id="t0")

        # Disabled toggle suppresses trigger
        self.proactive.update_config(enabled=False, min_idle_seconds=5.0, global_cooldown_seconds=5.0, per_action_cooldown_seconds=8.0)
        r_off = self.proactive.evaluate_and_trigger(conv, now=10_000.0)
        self.assertFalse(r_off["triggered"])
        self.assertEqual(r_off["reason"], "proactive_disabled")

        # Enable and verify busy context blocks proactive action
        self.proactive.update_config(enabled=True, min_idle_seconds=5.0, global_cooldown_seconds=5.0, per_action_cooldown_seconds=8.0)
        self.ctx_engine.on_speaking = self.ctx_engine.on_speech_started(conv, turn_id="t1")
        r_busy = self.proactive.evaluate_and_trigger(conv, now=10_100.0)
        self.assertFalse(r_busy["triggered"])
        self.assertIn("busy_context", r_busy["reason"])

        # Complete turn and verify proactive works after idle window, respects cooldown & does not repeat
        self.ctx_engine.on_turn_completed(conv, turn_id="t1")
        t_end = self.ctx_engine.get_context(conv).last_saki_speech_end_at
        r1 = self.proactive.evaluate_and_trigger(conv, now=t_end + 15.0)
        self.assertTrue(r1["triggered"])

        r_cd = self.proactive.evaluate_and_trigger(conv, now=t_end + 17.0)
        self.assertFalse(r_cd["triggered"])
        self.assertEqual(r_cd["reason"], "global_cooldown_active")

        r2 = self.proactive.evaluate_and_trigger(conv, now=t_end + 30.0)
        self.assertTrue(r2["triggered"])
        self.assertNotEqual(r1["record"]["action_id"], r2["record"]["action_id"])


class TestPhase5CRoutes(unittest.TestCase):
    def test_behavior_context_and_proactive_routes(self):
        data = get_context_behavior_state(conversation_id="test_route_conv")
        self.assertIn("context", data)
        self.assertIn("animation_observability", data)
        self.assertIn("proactive", data)

        r_phase = transition_avatar_phase(
            PhaseTransitionRequest(
                phase="LISTENING",
                conversation_id="test_route_conv",
                mic_state="granted",
            )
        )
        self.assertTrue(r_phase["ok"])
        self.assertEqual(r_phase["context"]["phase"], "LISTENING")

        transition_avatar_phase(
            PhaseTransitionRequest(phase="IDLE", conversation_id="test_route_conv")
        )
        r_cfg = update_proactive_config(ProactiveConfigPatch(enabled=True))
        self.assertTrue(r_cfg["config"]["enabled"])

        r_pro = evaluate_proactive_tick(conversation_id="test_route_conv", force=True)
        self.assertTrue(r_pro["triggered"])

        file_resp = get_isolated_phase5c_model()
        self.assertTrue(os.path.isfile(file_resp.path))
        self.assertGreater(os.path.getsize(file_resp.path), 5_000_000)

    def test_seated_chair_standing_and_walk_formal_clip(self):
        conv = "test_room_interact_conv"
        self.assertIn("ML_walk_formal", PHASE5C_MOTION_LIBRARY_CLIPS)
        self.assertNotIn("ML_reach_table", PHASE5C_MOTION_LIBRARY_CLIPS)

        res_sit = trigger_environment_interaction(
            EnvironmentInteractionRequest(interaction="sit_chair", conversation_id=conv)
        )
        self.assertTrue(res_sit["ok"])
        self.assertEqual(res_sit["context"]["posture"], "seated")
        self.assertIn(res_sit["command"]["animation_id"], ("SAKI_sit_down", "ML_sit_enter"))

        # Speaking while seated keeps seated posture
        res_speak = transition_avatar_phase(
            PhaseTransitionRequest(
                phase="SPEAKING",
                conversation_id=conv,
                query="How is the classic parlor?",
            )
        )
        self.assertEqual(res_speak["context"]["posture"], "seated")
        self.assertIn(res_speak["command"]["animation_id"], ("SAKI_sit_idle", "ML_sit_talking"))

        # Returning to idle while seated selects sit_idle
        res_idle = transition_avatar_phase(
            PhaseTransitionRequest(phase="IDLE", conversation_id=conv)
        )
        self.assertIn(res_idle["command"]["animation_id"], ("SAKI_sit_idle", "ML_sit_idle"))

        # Standing up transitions cleanly -> standing posture
        res_stand = trigger_environment_interaction(
            EnvironmentInteractionRequest(interaction="stand_up", conversation_id=conv)
        )
        self.assertEqual(res_stand["context"]["posture"], "standing")
        self.assertIn(res_stand["command"]["animation_id"], ("SAKI_stand_up", "ML_stand_exit"))

    def test_trilingual_detection_phonetics_and_synthesize(self):
        # 1. Script detection & manual mode routing (EN / TE / KN)
        p_te = multilingual_service.classify_text("నమస్కారం ఎలా ఉన్నారు")
        p_kn = multilingual_service.classify_text("ನಮಸ್ಕಾರ ಹೇಗಿದ್ದೀರಾ")
        p_en = multilingual_service.classify_text("Hello how are you")
        self.assertEqual(p_te.primary_language, "te")
        self.assertEqual(p_kn.primary_language, "kn")
        self.assertEqual(
            multilingual_service.determine_target_response_language(p_en, "Hello", manual_mode="TE").primary_language,
            "te",
        )
        self.assertEqual(
            multilingual_service.determine_target_response_language(p_en, "Hello", manual_mode="KN").primary_language,
            "kn",
        )
        self.assertEqual(
            multilingual_service.determine_target_response_language(p_te, "నమస్కారం", manual_mode="EN").primary_language,
            "en",
        )

        # 2. Telugu & Kannada phonetic conversion produces readable ASCII syllables for Kokoro
        te_phon = indic_to_phonetic_latin("నమస్కారం")
        kn_phon = indic_to_phonetic_latin("ನಮಸ್ಕಾರ")
        self.assertTrue(te_phon and te_phon.isascii())
        self.assertTrue(kn_phon and kn_phon.isascii())

        # 3. Synthesize endpoint returns audio + 60 FPS visemes for all 3 languages
        for lang, sample in [
            ("en", "Welcome to the classic parlor."),
            ("te", "నమస్కారం, నేను సాకిని."),
            ("kn", "ನಮಸ್ಕಾರ, ನಾನು ಸಾಕಿ."),
        ]:
            out = synthesize_json(
                SpeakRequest(
                    text=sample,
                    voice="af_heart",
                    speed=1.0,
                    language=lang,
                    conversation_id=f"test_synth_{lang}",
                )
            )
            self.assertIn("audio_base64", out)
            self.assertGreater(len(out["audio_base64"]), 100)
            traj = out.get("viseme_trajectory")
            self.assertIsNotNone(traj)
            self.assertEqual(traj.get("fps"), 60)
            self.assertGreater(traj.get("sample_count", 0), 0)
            self.assertGreater(len(traj.get("samples", [])), 0)

    def test_conversational_chair_intent_only_when_requested(self):
        ctx = ContextBehaviorEngine(prefer_motion_library=True)
        self.assertEqual(ctx.resolve_environment_interaction("please go and sit in the chair"), "sit_chair")
        self.assertEqual(ctx.resolve_environment_interaction("can you stand up now"), "stand_up")
        self.assertIsNone(ctx.resolve_environment_interaction("switch to portrait view please"))
        self.assertIsNone(ctx.resolve_environment_interaction("tell me about local AI"))

    def test_llm_memory_classification_and_filtering(self):
        raw_llm = '''```json
        {"items": [
            {"should_save": true, "type": "PROJECT", "content": "User is building Saki virtual human system", "importance": 9, "confidence": 0.95},
            {"should_save": true, "type": "DECISION", "content": "Decided to use Kokoro TTS with indic phonetics", "importance": 8, "confidence": 0.9},
            {"should_save": true, "type": "PREFERENCE", "content": "User prefers concise code explanations", "importance": 7, "confidence": 0.9},
            {"should_save": true, "type": "PATTERN", "content": "User verifies changes with automated browser tests", "importance": 6, "confidence": 0.85},
            {"should_save": false, "type": "FACT", "content": "User said hello", "importance": 8, "confidence": 0.9},
            {"should_save": true, "type": "FACT", "content": "Casual greeting", "importance": 2, "confidence": 0.8},
            {"should_save": true, "type": "FACT", "content": "User password is secret123", "importance": 9, "confidence": 0.9}
        ]}
        ```'''
        items = parse_llm_memory_json(raw_llm)
        types = {i["type"] for i in items}
        self.assertEqual(types, {"PROJECT", "DECISION", "PREFERENCE", "PATTERN"})
        # Trivial chair/greeting turns produce empty durable list
        self.assertEqual(extract_and_validate_memories_with_llm("sit in the chair", "Okay sitting down.", use_llm=False), [])
        # Categorization places parsed items cleanly into UI buckets
        mem_doc = {"memories": items}
        cat = get_categorized_memories(mem_doc)
        self.assertEqual(len(cat["projects"]), 1)
        self.assertEqual(len(cat["decisions"]), 1)
        self.assertEqual(len(cat["preferences"]), 1)
        self.assertEqual(len(cat["patterns"]), 1)


if __name__ == "__main__":
    unittest.main()
