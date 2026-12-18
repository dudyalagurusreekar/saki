"""
SAKI Phase 5 Task 1 — Animation State Machine unit tests.

Covers:
  * Valid state transitions
  * Invalid state transitions
  * Repeated animation requests (no-re-trigger guard)
  * Animation priority / preemption
  * Emotion -> animation mapping
  * Intent -> animation mapping
  * All 18 canonical animation mappings
  * Missing / non-canonical animation fallback
"""

import unittest

from backend.services.animation_state_machine import (
    AnimationState,
    AnimationPriority,
    AnimationStateMachine,
    TransitionResult,
    clip_is_canonical,
    CANONICAL_ANIMATION_IDS,
    resolve_clip_for_state,
    map_emotion_to_state,
    map_intent_to_state,
    is_transition_valid,
    clip_behaviour,
)


class TestCanonicalAnimationInventory(unittest.TestCase):
    def test_exactly_18_canonical_animation_ids(self):
        self.assertEqual(len(CANONICAL_ANIMATION_IDS), 18)

    def test_all_canonical_ids_are_verified_clips(self):
        for clip_id in CANONICAL_ANIMATION_IDS:
            self.assertTrue(clip_is_canonical(clip_id), f"{clip_id} not canonical")

    def test_known_canonical_ids_present(self):
        expected = [
            "LIB_idle", "LIB_idle_shift", "LIB_greeting_namaste", "LIB_namaste_hold",
            "LIB_greeting_wave", "LIB_communication_explain", "LIB_communication_point",
            "LIB_communication_thumbsup", "LIB_thinking", "LIB_listening_nod",
            "LIB_walk", "LIB_turning", "LIB_sitting_down", "LIB_sitting_idle",
            "LIB_standing_up", "LIB_reach", "LIB_pickup_place", "LIB_stop",
        ]
        for clip_id in expected:
            self.assertIn(clip_id, CANONICAL_ANIMATION_IDS, f"missing {clip_id}")


class TestStateTransitions(unittest.TestCase):
    def setUp(self):
        self.machine = AnimationStateMachine()

    def test_initial_state_is_idle(self):
        self.assertEqual(self.machine.get_current_state(), AnimationState.IDLE)

    def test_valid_idle_to_speaking(self):
        result = self.machine.transition_to(AnimationState.SPEAKING, request_id="req_1")
        self.assertTrue(result.allowed)
        self.assertEqual(result.to_state, AnimationState.SPEAKING)
        self.assertEqual(result.animation_id, "LIB_communication_explain")

    def test_valid_speaking_to_idle(self):
        self.machine.transition_to(AnimationState.SPEAKING, request_id="req_1")
        result = self.machine.transition_to(AnimationState.IDLE, request_id="req_2")
        self.assertTrue(result.allowed)
        self.assertEqual(result.to_state, AnimationState.IDLE)
        self.assertEqual(result.animation_id, "LIB_idle")

    def test_idle_to_all_states_valid(self):
        targets = [
            AnimationState.SPEAKING, AnimationState.LISTENING, AnimationState.THINKING,
            AnimationState.GREETING, AnimationState.CELEBRATING, AnimationState.FRUSTRATED,
            AnimationState.SURPRISED, AnimationState.EMOTIONAL, AnimationState.SITTING,
            AnimationState.STANDING, AnimationState.WALKING, AnimationState.TURNING,
        ]
        for target in targets:
            m = AnimationStateMachine()
            result = m.transition_to(target, request_id="req_x")
            self.assertTrue(result.allowed, f"IDLE -> {target.value} should be valid")

    def test_any_state_to_idle_always_valid(self):
        for state in AnimationState:
            if state == AnimationState.IDLE:
                continue
            m = AnimationStateMachine(start_state=state)
            result = m.transition_to(AnimationState.IDLE, request_id="req_x")
            self.assertTrue(result.allowed, f"{state.value} -> IDLE should be valid")

    def test_invalid_transition_is_rejected(self):
        self.machine.transition_to(AnimationState.SPEAKING, request_id="req_1")
        result = self.machine.transition_to(AnimationState.SITTING, request_id="req_2")
        self.assertFalse(result.allowed)
        self.assertEqual(result.to_state, AnimationState.SPEAKING)  # unchanged
        self.assertIn("not permitted", result.reason)

    def test_same_state_transition_is_valid(self):
        self.machine.transition_to(AnimationState.SPEAKING, request_id="req_1")
        result = self.machine.transition_to(AnimationState.SPEAKING, request_id="req_2")
        self.assertTrue(result.allowed)

    def test_transition_stats_track_rejections(self):
        self.machine.transition_to(AnimationState.SPEAKING, request_id="req_1")
        self.machine.transition_to(AnimationState.SITTING, request_id="req_2")  # invalid
        stats = self.machine.stats()
        self.assertGreaterEqual(stats["rejected_count"], 1)


class TestRepeatedAnimationGuard(unittest.TestCase):
    def test_same_animation_not_retriggered(self):
        machine = AnimationStateMachine()
        r1 = machine.transition_to(AnimationState.SPEAKING, intent="explain",
                                   priority=AnimationPriority.NORMAL, request_id="req_same")
        self.assertTrue(r1.allowed)
        self.assertFalse(r1.no_action)
        r2 = machine.transition_to(AnimationState.SPEAKING, intent="explain",
                                   priority=AnimationPriority.NORMAL, request_id="req_same")
        self.assertTrue(r2.no_action)
        self.assertEqual(machine.get_current_animation()[0], "LIB_communication_explain")


class TestPriority(unittest.TestCase):
    def test_higher_priority_preempts_lower(self):
        machine = AnimationStateMachine()
        machine.transition_to(AnimationState.SPEAKING, priority=AnimationPriority.NORMAL, request_id="low")
        result = machine.transition_to(AnimationState.CELEBRATING, priority=AnimationPriority.HIGH,
                                       request_id="high")
        self.assertTrue(result.allowed)
        self.assertEqual(result.animation_id, "LIB_communication_thumbsup")

    def test_lower_priority_cannot_preempt_higher(self):
        machine = AnimationStateMachine()
        machine.transition_to(AnimationState.SPEAKING, priority=AnimationPriority.HIGH, request_id="high")
        result = machine.transition_to(AnimationState.LISTENING, priority=AnimationPriority.LOW,
                                       request_id="low")
        self.assertFalse(result.allowed)
        self.assertEqual(machine.get_current_state(), AnimationState.SPEAKING)

    def test_interrupt_preempts_anything(self):
        machine = AnimationStateMachine()
        machine.transition_to(AnimationState.SPEAKING, priority=AnimationPriority.HIGH, request_id="high")
        result = machine.transition_to(AnimationState.IDLE, priority=AnimationPriority.INTERRUPT,
                                       request_id="int")
        self.assertTrue(result.allowed)
        self.assertTrue(result.should_cancel_current)


class TestEmotionIntentMapping(unittest.TestCase):
    def test_emotion_to_state(self):
        self.assertEqual(map_emotion_to_state("celebrating"), AnimationState.CELEBRATING)
        self.assertEqual(map_emotion_to_state("curious"), AnimationState.THINKING)
        self.assertEqual(map_emotion_to_state("neutral"), AnimationState.IDLE)
        self.assertEqual(map_emotion_to_state(None), AnimationState.IDLE)
        self.assertEqual(map_emotion_to_state("unknown_emotion"), AnimationState.IDLE)

    def test_intent_to_state(self):
        self.assertEqual(map_intent_to_state("greet"), AnimationState.GREETING)
        self.assertEqual(map_intent_to_state("explain"), AnimationState.SPEAKING)
        self.assertEqual(map_intent_to_state("think"), AnimationState.THINKING)
        self.assertEqual(map_intent_to_state("listen"), AnimationState.LISTENING)
        self.assertEqual(map_intent_to_state(None), AnimationState.IDLE)

    def test_intent_clip_override(self):
        self.assertEqual(resolve_clip_for_state(AnimationState.IDLE, intent="point"),
                         "LIB_communication_point")
        self.assertEqual(resolve_clip_for_state(AnimationState.IDLE, intent="reach"),
                         "LIB_reach")
        self.assertEqual(resolve_clip_for_state(AnimationState.IDLE, intent="sit_down"),
                         "LIB_sitting_down")
        self.assertEqual(resolve_clip_for_state(AnimationState.IDLE, intent="stop"),
                         "LIB_stop")

    def test_greeting_namaste_variant(self):
        # Namaste resolves to LIB_namaste_hold, mirroring behavior_planner's
        # ANIMATION_CLIP_REGISTRY ("namaste" gesture -> LIB_namaste_hold).
        self.assertEqual(resolve_clip_for_state(AnimationState.GREETING, intent="namaste"),
                         "LIB_namaste_hold")
        self.assertEqual(resolve_clip_for_state(AnimationState.GREETING, intent="greet"),
                         "LIB_greeting_wave")


class TestAllStateClipMappings(unittest.TestCase):
    def test_every_state_resolves_to_canonical_clip(self):
        for state in AnimationState:
            # Use a fresh machine so each state is reached from IDLE (the
            # only state that can reach every other state directly).
            machine = AnimationStateMachine()
            result = machine.transition_to(state, request_id=f"req_{state.value}")
            self.assertTrue(result.allowed, f"transition to {state.value} should be allowed")
            self.assertTrue(clip_is_canonical(result.animation_id),
                            f"{state.value} resolved to non-canonical {result.animation_id}")

    def test_expected_default_clips(self):
        expected = {
            AnimationState.IDLE: "LIB_idle",
            AnimationState.SPEAKING: "LIB_communication_explain",
            AnimationState.LISTENING: "LIB_listening_nod",
            AnimationState.THINKING: "LIB_thinking",
            AnimationState.GREETING: "LIB_greeting_wave",
            AnimationState.CELEBRATING: "LIB_communication_thumbsup",
            AnimationState.WALKING: "LIB_walk",
            AnimationState.TURNING: "LIB_turning",
            AnimationState.SITTING: "LIB_sitting_idle",
            AnimationState.STANDING: "LIB_idle",
        }
        for state, clip in expected.items():
            self.assertEqual(resolve_clip_for_state(state), clip)


class TestMissingFallback(unittest.TestCase):
    def test_non_canonical_clip_falls_back_to_idle(self):
        machine = AnimationStateMachine()
        # Force a state whose default resolves through the safety fallback path.
        result = machine.transition_to(AnimationState.FRUSTRATED, request_id="req_fr")
        self.assertTrue(result.allowed)
        self.assertEqual(result.animation_id, "LIB_idle")

    def test_emotion_states_without_dedicated_clip_use_idle(self):
        for state in (AnimationState.FRUSTRATED, AnimationState.SURPRISED, AnimationState.EMOTIONAL):
            result = AnimationStateMachine().transition_to(state, request_id="req")
            self.assertEqual(result.animation_id, "LIB_idle",
                             f"{state.value} should fall back to LIB_idle")

    def test_clip_behaviour_returns_loop_and_duration(self):
        loop, duration = clip_behaviour("LIB_idle")
        self.assertTrue(loop)
        self.assertGreater(duration, 0)
        loop, duration = clip_behaviour("LIB_greeting_wave")
        self.assertFalse(loop)


if __name__ == "__main__":
    unittest.main()
