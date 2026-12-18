"""
SAKI Phase 8C — Candidate SAKI_* Animation Integration Tests
============================================================
Verifies:
  * All 25 SAKI_* clips registered in animation_state_machine & loop/one-shot settings
  * Full state coverage (IDLE, LISTENING, THINKING, SPEAKING, GREETING, EMOTIONAL,
    FRUSTRATED, SURPRISED, SITTING, STANDING, WALKING, TURNING)
  * Backward compatibility with existing LIB_* canonical clips
  * BehaviorPlanner semantic + emotional routing, cooldowns, frequency moderation & no-repeat
  * GestureCoordinator select_saki_gesture anti-repetition & cooldowns
  * ContextBehaviorEngine voice-session lifecycle (listening -> thinking -> speaking -> interrupted -> idle)
  * Isolated /candidate-model endpoint serving candidate GLB without touching production GLB
"""

import os
import unittest

from backend.routes.behavior import get_isolated_candidate_model
from backend.services.animation_state_machine import (
    ALL_SUPPORTED_ANIMATION_IDS,
    AnimationPriority,
    AnimationState,
    AnimationStateMachine,
    CLIP_BEHAVIOUR,
    SAKI_ANIMATION_CLIPS,
    clip_behaviour,
    clip_is_saki_library,
    clip_is_supported,
    fallback_clip_for,
    resolve_clip_for_state,
)
from backend.services.animation_state_manager import AnimationStateManager
from backend.services.behavior_planner import (
    BehaviorPlanner,
    SAKI_ANIMATION_CLIP_REGISTRY,
)
from backend.services.context_behavior_engine import ContextBehaviorEngine, TurnPhase
from backend.services.gesture_coordinator import GestureCoordinator, SAKI_GESTURE_LIBRARY


EXPECTED_25_SAKI_CLIPS = {
    "SAKI_idle_breathing",
    "SAKI_idle_weight_shift",
    "SAKI_posture_adjust",
    "SAKI_subtle_head_look",
    "SAKI_relaxed_hands",
    "SAKI_explain_hands",
    "SAKI_open_palm",
    "SAKI_gentle_nod",
    "SAKI_agreement_nod",
    "SAKI_thinking",
    "SAKI_emphasis_subtle",
    "SAKI_listening_posture",
    "SAKI_concerned",
    "SAKI_reassuring",
    "SAKI_thoughtful",
    "SAKI_surprised",
    "SAKI_calm_attentive",
    "SAKI_greeting_wave",
    "SAKI_greeting_namaste",
    "SAKI_sit_down",
    "SAKI_sit_idle",
    "SAKI_stand_up",
    "SAKI_turning",
    "SAKI_walk",
    "SAKI_walk_stop",
}


class TestPhase8CSakiStateMachine(unittest.TestCase):
    def test_all_25_saki_clips_registered_with_loop_rules(self):
        self.assertEqual(SAKI_ANIMATION_CLIPS, EXPECTED_25_SAKI_CLIPS)
        for clip in EXPECTED_25_SAKI_CLIPS:
            self.assertTrue(clip_is_saki_library(clip))
            self.assertTrue(clip_is_supported(clip))
            self.assertIn(clip, ALL_SUPPORTED_ANIMATION_IDS)
            self.assertIn(clip, CLIP_BEHAVIOUR)
            self.assertTrue(fallback_clip_for(clip).startswith("LIB_"))

        # Loop vs one-shot invariants
        for loop_clip in ("SAKI_idle_breathing", "SAKI_idle_weight_shift", "SAKI_listening_posture", "SAKI_thinking", "SAKI_sit_idle", "SAKI_walk"):
            self.assertTrue(clip_behaviour(loop_clip)[0], f"{loop_clip} should loop")
        for oneshot in ("SAKI_greeting_wave", "SAKI_greeting_namaste", "SAKI_sit_down", "SAKI_stand_up", "SAKI_turning", "SAKI_walk_stop", "SAKI_gentle_nod"):
            self.assertFalse(clip_behaviour(oneshot)[0], f"{oneshot} must be one-shot")

    def test_state_machine_resolves_all_required_states_to_saki(self):
        expected = {
            AnimationState.IDLE: "SAKI_idle_breathing",
            AnimationState.LISTENING: "SAKI_listening_posture",
            AnimationState.THINKING: "SAKI_thinking",
            AnimationState.SPEAKING: "SAKI_open_palm",
            AnimationState.GREETING: "SAKI_greeting_wave",
            AnimationState.EMOTIONAL: "SAKI_reassuring",
            AnimationState.FRUSTRATED: "SAKI_concerned",
            AnimationState.SURPRISED: "SAKI_surprised",
            AnimationState.SITTING: "SAKI_sit_idle",
            AnimationState.STANDING: "SAKI_idle_breathing",
            AnimationState.WALKING: "SAKI_walk",
            AnimationState.TURNING: "SAKI_turning",
        }
        for st, clip in expected.items():
            m = AnimationStateMachine(prefer_saki_library=True)
            res = m.transition_to(st, request_id=f"req_{st.value}")
            self.assertTrue(res.allowed, f"transition to {st.value} failed")
            self.assertEqual(res.animation_id, clip)

        # Do not force emotional clip over conversational explain gesture
        self.assertEqual(
            resolve_clip_for_state(AnimationState.SPEAKING, intent="explain", emotion="sad", prefer_saki_library=True),
            "SAKI_explain_hands",
        )


class TestPhase8CBehaviorPlanner(unittest.TestCase):
    def test_semantic_and_emotional_saki_mappings(self):
        planner = BehaviorPlanner(prefer_saki_library=True, min_gesture_interval=0.0, per_gesture_cooldown=0.0)
        self.assertIn("reassuring", SAKI_ANIMATION_CLIP_REGISTRY)

        self.assertEqual(planner.plan_behavior("Hello Saki!", is_greeting=True, now=100.0).resolved_clip, "SAKI_greeting_wave")
        self.assertEqual(planner.plan_behavior("Namaste Saki", now=110.0).resolved_clip, "SAKI_greeting_namaste")
        self.assertEqual(planner.plan_behavior("Could you explain how shaders work?", intent="explain", now=120.0).resolved_clip, "SAKI_open_palm")
        self.assertEqual(planner.plan_behavior("Yes got it, perfect!", intent="agree", now=130.0).resolved_clip, "SAKI_agreement_nod")
        self.assertEqual(planner.plan_behavior("Are you listening?", intent="listen", now=140.0).resolved_clip, "SAKI_listening_posture")
        self.assertEqual(planner.plan_behavior("Don't worry, it's okay", emotion="reassuring", now=150.0).resolved_clip, "SAKI_reassuring")
        self.assertEqual(planner.plan_behavior("Why did the build fail?", intent="complex_reasoning", now=160.0).resolved_clip, "SAKI_thinking")
        self.assertEqual(planner.plan_behavior("Whoa really?!", emotion="surprised", now=170.0).resolved_clip, "SAKI_surprised")
        self.assertEqual(planner.plan_behavior("Sounds steady.", emotion="calm", tone="calm", now=180.0).resolved_clip, "SAKI_calm_attentive")

    def test_gesture_frequency_moderation_cooldown_and_no_repeat(self):
        planner = BehaviorPlanner(prefer_saki_library=True, min_gesture_interval=5.0, per_gesture_cooldown=10.0)
        c1 = planner.plan_behavior("Explain step one cleanly", intent="explain", now=1000.0)
        self.assertEqual(c1.resolved_clip, "SAKI_open_palm")

        # Immediately following sentence within cooldown throttles to calm_attentive
        c2 = planner.plan_behavior("Explain step two cleanly", intent="explain", now=1001.0)
        self.assertEqual(c2.resolved_clip, "SAKI_calm_attentive")
        self.assertLessEqual(c2.gesture_intensity, 0.3)

        # After cooldown window passes, next explain rotates rather than repeating SAKI_open_palm immediately
        c3 = planner.plan_behavior("Explain step three cleanly", intent="explain", now=1006.0)
        self.assertEqual(c3.resolved_clip, "SAKI_explain_hands")
        self.assertNotEqual(c3.resolved_clip, c1.resolved_clip)


class TestPhase8CVoiceLifecycleAndEndpoint(unittest.TestCase):
    def test_saki_context_engine_voice_turn_and_interruption(self):
        sm = AnimationStateManager(state_machine=AnimationStateMachine(prefer_saki_library=True))
        coord = GestureCoordinator()
        eng = ContextBehaviorEngine(state_manager=sm, coordinator=coord, prefer_saki_library=True)
        conv = "phase8c_voice_conv"

        c_listen = eng.on_user_listening(conv, interaction_mode="voice", mic_state="granted")
        self.assertEqual(c_listen.animation_id, "SAKI_listening_posture")

        c_think = eng.on_thinking_started(conv, turn_id="t1", query="why does light bend?", emotion="thoughtful")
        self.assertEqual(c_think.animation_id, "SAKI_thinking")

        c_speak = eng.on_speech_started(conv, turn_id="t1", query="explain refraction", intent="explain")
        self.assertIn(c_speak.animation_id, SAKI_ANIMATION_CLIPS)

        # User interrupts speaking -> returns immediately to listening
        c_int = eng.on_interrupted(conv, turn_id="t1", reason="user_barge_in")
        self.assertEqual(eng.get_context(conv).phase, TurnPhase.INTERRUPTED)
        self.assertEqual(c_int.priority, AnimationPriority.INTERRUPT.value)
        self.assertEqual(c_int.animation_id, "SAKI_gentle_nod")

        # Turn finishes -> neutral standing idle
        c_idle = eng.on_turn_completed(conv, turn_id="t1")
        self.assertEqual(c_idle.animation_id, "SAKI_idle_breathing")

        # Coordinator anti-repetition across multiple gestures
        seen = [
            coord.select_saki_gesture(intent="explain", query="explain clearly", cooldown_seconds=0.0).clip
            for _ in range(4)
        ]
        for idx in range(1, len(seen)):
            self.assertNotEqual(seen[idx], seen[idx - 1])
        self.assertEqual(len(SAKI_GESTURE_LIBRARY), 15)

    def test_isolated_candidate_model_endpoint(self):
        resp = get_isolated_candidate_model()
        self.assertTrue(os.path.isfile(resp.path))
        self.assertTrue(resp.path.endswith("saki_avatar_candidate.glb"))


if __name__ == "__main__":
    unittest.main()
