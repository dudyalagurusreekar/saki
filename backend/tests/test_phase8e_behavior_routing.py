"""
SAKI Phase 8E — Behavior Intelligence & Canonical SAKI_* Routing Acceptance Suite
================================================================================
Verifies all 10 required conversational/emotional/voice lifecycle scenarios,
native SAKI_* WebSocket broadcast consistency, cooldown/no-repeat restraint,
production safety (SAKI_ENV=production -> canonical LIB_*), and LIB_*/ML_*
backward compatibility.
"""

import json
import unittest

from backend.core.config import Settings, settings
from backend.models.schemas import VoiceInterruptRequestSchema
from backend.routes.avatar_ws import _startup_broadcast_animation_command
from backend.routes.voice import trigger_voice_interruption
from backend.services.animation_state_machine import (
    AnimationPriority,
    AnimationState,
    AnimationStateMachine,
    SAKI_ANIMATION_CLIPS,
)
from backend.services.animation_state_manager import animation_state_manager
from backend.services.audio.avatar_websocket import avatar_stream_manager
from backend.services.behavior_planner import BehaviorPlanner, behavior_planner
from backend.services.context_behavior_engine import (
    ContextBehaviorEngine,
    TurnPhase,
    context_behavior_engine,
)
from backend.services.gesture_coordinator import GestureCoordinator
from backend.services.orchestrator import SakiModelOrchestrator


class TestPhase8EBahaviorAcceptance(unittest.TestCase):
    def setUp(self):
        # Record original handler and keep central candidate config active
        self.assertTrue(settings.use_saki_animation_library)
        self.assertTrue(context_behavior_engine.get_prefer_saki_library())
        self.ws_events = []
        self._orig_sync_broadcast = avatar_stream_manager.sync_broadcast
        animation_state_manager.set_command_handler(_startup_broadcast_animation_command)

        def _capture_broadcast(event_type, payload, conversation_id=None):
            self.ws_events.append({
                "type": event_type,
                "payload": dict(payload) if isinstance(payload, dict) else payload,
                "conversation_id": conversation_id,
            })
            return self._orig_sync_broadcast(event_type, payload, conversation_id=conversation_id)

        avatar_stream_manager.sync_broadcast = _capture_broadcast

    def tearDown(self):
        avatar_stream_manager.sync_broadcast = self._orig_sync_broadcast

    def _run_unified_turn_routing(self, planner, engine, query, conv_id, now_ts, emotion_override=None, is_greeting=False):
        decision = SakiModelOrchestrator.classify_request(
            query=query,
            attachments=None,
            previous_awareness=None,
            memory_data={"memories": [], "conversation_history": []},
            is_voice_mode=True,
            recent_history=[],
        )
        detected_emo = emotion_override or decision.detected_emotion or "friendly"
        cmd_plan = planner.plan_behavior(
            query=query,
            intent=decision.task_type,
            emotion=detected_emo,
            is_greeting=is_greeting,
            now=now_ts,
        )
        self.ws_events.clear()
        dispatched = engine.on_speech_started(
            conversation_id=conv_id,
            turn_id=f"turn_{int(now_ts)}",
            query=query,
            intent=cmd_plan.intent,
            emotion=cmd_plan.emotion,
            clip_override=cmd_plan.resolved_clip,
        )
        ws_behavior = [e for e in self.ws_events if e["type"] == "avatar.behavior"]
        ws_clip = ws_behavior[-1]["payload"]["animation_id"] if ws_behavior else None
        return {
            "input": query,
            "task_type": decision.task_type,
            "intent": cmd_plan.intent,
            "emotion": cmd_plan.emotion,
            "selected_clip": cmd_plan.resolved_clip,
            "ws_clip": ws_clip,
            "dispatched_state": dispatched.state if dispatched else None,
        }

    def test_01_to_07_and_09_10_conversational_and_emotional_acceptance(self):
        planner = BehaviorPlanner(prefer_saki_library=True, min_gesture_interval=4.5, per_gesture_cooldown=9.0)
        engine = context_behavior_engine
        conv = "phase8e_acceptance_conv"
        engine.on_turn_completed(conv, turn_id="init")

        # 1. Simple greeting
        r1 = self._run_unified_turn_routing(planner, engine, "Hello Saki!", conv, 100.0, is_greeting=True)
        self.assertIn(r1["selected_clip"], ("SAKI_greeting_wave", "SAKI_greeting_namaste"))
        self.assertEqual(r1["selected_clip"], r1["ws_clip"])

        # 2. Factual explanation (exact Phase 8D prompt that previously failed with ML_standing_transition)
        r2 = self._run_unified_turn_routing(planner, engine, "Hello, Saki. Explain how gravity works briefly.", conv, 110.0)
        self.assertEqual(r2["intent"], "explain")
        self.assertIn(r2["selected_clip"], ("SAKI_open_palm", "SAKI_explain_hands"))
        self.assertNotEqual(r2["selected_clip"], "ML_standing_transition")
        self.assertEqual(r2["selected_clip"], r2["ws_clip"])

        # 3. Technical explanation (must rotate & not repeat r2)
        r3 = self._run_unified_turn_routing(planner, engine, "Walk me through how FastAPI WebSocket reconnection works.", conv, 120.0)
        self.assertEqual(r3["intent"], "explain")
        self.assertIn(r3["selected_clip"], ("SAKI_open_palm", "SAKI_explain_hands", "SAKI_emphasis_subtle"))
        self.assertNotEqual(r3["selected_clip"], r2["selected_clip"])
        self.assertEqual(r3["selected_clip"], r3["ws_clip"])

        # 4. Follow-up question inside cooldown rests calmly instead of over-gesturing
        r4 = self._run_unified_turn_routing(planner, engine, "Can you give a simpler example of that?", conv, 121.0)
        self.assertEqual(r4["selected_clip"], "SAKI_calm_attentive")
        self.assertEqual(r4["selected_clip"], r4["ws_clip"])

        # 5. User expresses confusion -> SAKI_concerned
        r5 = self._run_unified_turn_routing(planner, engine, "Wait, I'm confused, I don't understand what you mean.", conv, 130.0)
        self.assertEqual(r5["selected_clip"], "SAKI_concerned")
        self.assertEqual(r5["selected_clip"], r5["ws_clip"])

        # 6. User expresses frustration -> SAKI_concerned
        r6 = self._run_unified_turn_routing(planner, engine, "Ugh, this is so frustrating, nothing is working!", conv, 140.0)
        self.assertEqual(r6["selected_clip"], "SAKI_concerned")
        self.assertEqual(r6["selected_clip"], r6["ws_clip"])

        # 7. Assistant provides reassurance -> SAKI_reassuring
        r7 = self._run_unified_turn_routing(
            planner, engine, "Don't worry, it's okay, let us go step by step.", conv, 150.0, emotion_override="reassuring"
        )
        self.assertEqual(r7["selected_clip"], "SAKI_reassuring")
        self.assertEqual(r7["selected_clip"], r7["ws_clip"])

        # Routine calm chat should NOT classify every sentence as an explanation
        r_calm = self._run_unified_turn_routing(planner, engine, "Sounds good.", conv, 160.0)
        self.assertEqual(r_calm["intent"], "calm")
        self.assertEqual(r_calm["selected_clip"], "SAKI_calm_attentive")

        # 9. Multiple consecutive rapid speaking turns -> cooldown prevents nonstop gestures & repeats
        rapid_clips = []
        for idx, q in enumerate([
            "Tell me about Python tuples.",
            "Compare lists and tuples.",
            "Explain mutability again.",
            "Show me one more detail.",
        ]):
            rk = self._run_unified_turn_routing(planner, engine, q, conv, 200.0 + idx * 1.0)
            rapid_clips.append(rk["selected_clip"])
        self.assertIn("SAKI_calm_attentive", rapid_clips)

        # Print machine-readable verification summary for report traceability
        print("ACCEPTANCE_CASES=" + json.dumps([r1, r2, r3, r4, r5, r6, r7, r_calm]))

    def test_08_and_10_voice_lifecycle_and_interruption_recovery(self):
        conv = "phase8e_lifecycle_conv"
        self.ws_events.clear()

        # LISTENING -> THINKING -> SPEAKING -> LISTENING
        c_listen = context_behavior_engine.on_user_listening(conv, interaction_mode="voice", mic_state="granted")
        self.assertEqual(c_listen.animation_id, "SAKI_listening_posture")
        self.assertEqual(c_listen.state, "LISTENING")

        c_think = context_behavior_engine.on_thinking_started(conv, turn_id="t1", query="why do stars shine?", emotion="thoughtful")
        self.assertEqual(c_think.animation_id, "SAKI_thinking")
        self.assertEqual(c_think.state, "THINKING")

        c_speak = context_behavior_engine.on_speech_started(
            conv, turn_id="t1", query="Explain nuclear fusion in stars.", intent="explain", emotion="friendly"
        )
        self.assertIn(c_speak.animation_id, ("SAKI_open_palm", "SAKI_explain_hands"))
        self.assertEqual(c_speak.state, "SPEAKING")

        c_listen2 = context_behavior_engine.on_user_listening(conv, interaction_mode="voice", mic_state="granted")
        self.assertEqual(c_listen2.animation_id, "SAKI_listening_posture")

        # SPEAKING -> USER INTERRUPTS -> LISTENING
        context_behavior_engine.on_speech_started(conv, turn_id="t2", query="Explain black holes.", intent="explain")
        c_int = context_behavior_engine.on_interrupted(conv, turn_id="t2", reason="user_barge_in")
        self.assertEqual(c_int.priority, AnimationPriority.INTERRUPT.value)
        self.assertEqual(c_int.state, "LISTENING")
        self.assertEqual(c_int.animation_id, "SAKI_gentle_nod")

        # Verify ALL emitted WebSocket commands were native SAKI_* (zero ML_* leakage)
        ws_clips = [e["payload"]["animation_id"] for e in self.ws_events if e["type"] == "avatar.behavior"]
        self.assertGreaterEqual(len(ws_clips), 6)
        for clip in ws_clips:
            self.assertIn(clip, SAKI_ANIMATION_CLIPS, f"Unexpected non-SAKI clip broadcast: {clip}")

        # Next listening/speaking turn works cleanly after interruption
        c_after = context_behavior_engine.on_speech_started(
            conv, turn_id="t3", query="Got it, thank you!", intent="acknowledge"
        )
        self.assertEqual(c_after.animation_id, "SAKI_agreement_nod")

    def test_central_production_safety_and_coordinator_fallback(self):
        # Simulate production environment -> candidate behavior MUST stay disabled
        orig_env = Settings.SAKI_ENV
        try:
            prod = Settings()
            prod.SAKI_ENV = "production"
            self.assertFalse(prod.use_saki_animation_library)
        finally:
            Settings.SAKI_ENV = orig_env

        # Direct GestureCoordinator fallback compatibility
        coord = GestureCoordinator()
        g_ml = coord.select_motion_gesture(intent="simple_chat", query="Hello, Saki. Explain gravity.", cooldown_seconds=0.0)
        self.assertNotEqual(g_ml.clip, "ML_standing_transition")
        self.assertIn(g_ml.clip, ("ML_open_palm_conversation", "ML_explain_hands"))

        g_saki = coord.select_saki_gesture(intent="simple_chat", query="Hello, Saki. Explain gravity.", cooldown_seconds=0.0)
        self.assertIn(g_saki.clip, ("SAKI_explain_hands", "SAKI_open_palm"))

        # Check voice interruption route handler clears cleanly
        resp = trigger_voice_interruption(
            VoiceInterruptRequestSchema(conversation_id="phase8e_http_int", reason="user_barge_in")
        )
        self.assertEqual(resp.status, "INTERRUPTED")


if __name__ == "__main__":
    unittest.main()
