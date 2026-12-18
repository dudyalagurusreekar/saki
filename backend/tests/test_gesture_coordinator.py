"""
SAKI Phase 5 Task 3 — Gesture Coordinator unit tests.

Covers:
  * Gesture selection (intent + emotion + keyword → gesture → clip)
  * Intent-to-gesture mapping
  * All gesture profiles resolve to verified canonical clips
  * Gesture priorities (greeting = high, others = normal)
  * Repeated gesture prevention (no-action guard)
  * Left/right hand selection
  * Missing / non-canonical animation fallback
  * Neutral-pose recovery
  * Emotion-driven category override
  * Concurrent gesture requests (thread safety)
  * resolve_to_animation_command output shape
"""

import threading
import unittest

from backend.services.gesture_coordinator import (
    GestureCoordinator,
    GestureCategory,
    GestureCommand,
    GestureCommandStatus,
    gesture_coordinator,
    GESTURE_LIBRARY,
    GESTURE_BY_ID,
    GestureProfile,
)

from backend.services.animation_state_machine import (
    AnimationState,
    AnimationPriority,
    clip_is_canonical,
)

EXPECTED_CLIPS = {
    "LIB_greeting_wave",
    "LIB_namaste_hold",
    "LIB_communication_explain",
    "LIB_communication_point",
    "LIB_communication_thumbsup",
    "LIB_thinking",
    "LIB_listening_nod",
    "LIB_idle",
    "LIB_idle_shift",
}


class TestGestureLibrary(unittest.TestCase):
    def test_library_is_non_empty(self):
        self.assertGreaterEqual(len(GESTURE_LIBRARY), 8)

    def test_all_profiles_use_verified_canonical_clips(self):
        for gid, profile in GESTURE_LIBRARY.items():
            self.assertTrue(clip_is_canonical(profile.clip),
                            f"{gid} uses non-canonical clip {profile.clip}")
            self.assertTrue(clip_is_canonical(profile.fallback),
                            f"{gid} fallback non-canonical {profile.fallback}")
            self.assertTrue(profile.is_valid())

    def test_expected_clips_present(self):
        present = {p.clip for p in GESTURE_LIBRARY.values()}
        for clip in EXPECTED_CLIPS:
            self.assertIn(clip, present, f"expected clip {clip} missing from library")

    def test_gesture_by_id_inverse_lookup(self):
        for gid, profile in GESTURE_LIBRARY.items():
            self.assertIs(GESTURE_BY_ID[gid], profile)

    def test_each_category_has_at_least_one_profile(self):
        cats = {p.category for p in GESTURE_LIBRARY.values()}
        for cat in GestureCategory:
            self.assertIn(cat, cats, f"category {cat.value} has no profile")


class TestGestureSelection(unittest.TestCase):
    def setUp(self):
        self.coordinator = GestureCoordinator()

    def test_greeting_intent_selects_wave(self):
        cmd = self.coordinator.select_gesture(intent="greet", query="hello",
                                              request_id="r1")
        self.assertEqual(cmd.gesture_id, "open_palm_greeting")
        self.assertEqual(cmd.clip, "LIB_greeting_wave")
        self.assertEqual(cmd.category, "greeting")
        self.assertEqual(cmd.hand, "right")
        self.assertFalse(cmd.loop)

    def test_namaste_keyword_selects_namaste(self):
        cmd = self.coordinator.select_gesture(intent="greet", query="namaste saki",
                                              request_id="r2")
        self.assertEqual(cmd.gesture_id, "namaste_greeting")
        self.assertEqual(cmd.clip, "LIB_namaste_hold")
        self.assertEqual(cmd.hand, "both")
        self.assertTrue(cmd.loop)

    def test_explain_intent_selects_one_hand_conversational(self):
        cmd = self.coordinator.select_gesture(intent="explain", query="explain this",
                                              request_id="r3")
        self.assertEqual(cmd.gesture_id, "one_hand_conversational")
        self.assertEqual(cmd.clip, "LIB_communication_explain")
        self.assertEqual(cmd.hand, "right")
        self.assertTrue(cmd.loop)

    def test_thinking_intent_selects_thinking_pose(self):
        cmd = self.coordinator.select_gesture(intent="think", query="how does this work",
                                              request_id="r4")
        self.assertEqual(cmd.gesture_id, "thinking_pose")
        self.assertEqual(cmd.clip, "LIB_thinking")
        self.assertTrue(cmd.loop)

    def test_point_intent_selects_pointing(self):
        cmd = self.coordinator.select_gesture(intent="point", query="point over there",
                                              request_id="r5")
        self.assertEqual(cmd.gesture_id, "pointing")
        self.assertEqual(cmd.clip, "LIB_communication_point")
        self.assertEqual(cmd.hand, "right")
        self.assertFalse(cmd.loop)

    def test_acknowledge_intent_selects_thumbsup(self):
        cmd = self.coordinator.select_gesture(intent="acknowledge", query="great job",
                                              request_id="r6")
        self.assertEqual(cmd.gesture_id, "acknowledgement")
        self.assertEqual(cmd.clip, "LIB_communication_thumbsup")
        self.assertEqual(cmd.hand, "right")
        self.assertFalse(cmd.loop)

    def test_listen_intent_selects_listening_nod(self):
        cmd = self.coordinator.select_gesture(intent="listen", query="hear me out",
                                              request_id="r7")
        self.assertEqual(cmd.gesture_id, "listening_nod")
        self.assertEqual(cmd.clip, "LIB_listening_nod")
        self.assertEqual(cmd.hand, "head")
        self.assertTrue(cmd.loop)

    def test_unknown_intent_falls_back_to_neutral_idle(self):
        cmd = self.coordinator.select_gesture(intent="unknown_intent", query="blah",
                                              request_id="r8")
        self.assertEqual(cmd.gesture_id, "neutral_idle")
        self.assertEqual(cmd.clip, "LIB_idle")
        self.assertEqual(cmd.hand, "none")
        self.assertTrue(cmd.loop)


class TestGesturePriorities(unittest.TestCase):
    def setUp(self):
        self.coordinator = GestureCoordinator()

    def test_greeting_is_normal_by_default(self):
        cmd = self.coordinator.select_gesture(intent="greet", request_id="r1")
        self.assertEqual(cmd.priority, AnimationPriority.NORMAL.value)

    def test_namaste_greeting_is_high_priority(self):
        cmd = self.coordinator.select_gesture(intent="namaste", request_id="r2")
        self.assertEqual(cmd.priority, AnimationPriority.HIGH.value)

    def test_idle_shift_is_low_priority(self):
        # idle_shift has no intents; select via neutral category default won't pick it.
        # Directly verify profile priority.
        profile = GESTURE_BY_ID["idle_shift"]
        self.assertEqual(profile.priority, AnimationPriority.LOW.value)


class TestRepeatedGesturePrevention(unittest.TestCase):
    def setUp(self):
        self.coordinator = GestureCoordinator()

    def test_same_gesture_same_request_is_no_action(self):
        cmd1 = self.coordinator.select_gesture(intent="greet", query="hello",
                                               request_id="r_same")
        self.assertEqual(cmd1.status, GestureCommandStatus.PLAYING.value)
        cmd2 = self.coordinator.select_gesture(intent="greet", query="hello",
                                               request_id="r_same")
        self.assertEqual(cmd2.status, GestureCommandStatus.NO_ACTION.value)
        self.assertIn("no change", cmd2.reason)

    def test_different_request_allows_retrigger(self):
        cmd1 = self.coordinator.select_gesture(intent="greet", query="hello",
                                               request_id="r_a")
        cmd2 = self.coordinator.select_gesture(intent="greet", query="hello",
                                               request_id="r_b")
        self.assertEqual(cmd1.status, GestureCommandStatus.PLAYING.value)
        self.assertEqual(cmd2.status, GestureCommandStatus.PLAYING.value)

    def test_force_reselect_overrides_no_action(self):
        cmd1 = self.coordinator.select_gesture(intent="greet", query="hello",
                                               request_id="r_force")
        self.assertEqual(cmd1.status, GestureCommandStatus.PLAYING.value)
        cmd2 = self.coordinator.select_gesture(intent="greet", query="hello",
                                               request_id="r_force", force=True)
        self.assertEqual(cmd2.status, GestureCommandStatus.PLAYING.value)


class TestEmotionOverride(unittest.TestCase):
    def setUp(self):
        self.coordinator = GestureCoordinator()

    def test_frustrated_override_to_neutral(self):
        cmd = self.coordinator.select_gesture(intent="explain", emotion="frustrated",
                                              query="explain", request_id="r1")
        self.assertEqual(cmd.gesture_id, "neutral_idle")
        self.assertEqual(cmd.clip, "LIB_idle")

    def test_celebrating_override_to_acknowledgement(self):
        cmd = self.coordinator.select_gesture(intent="explain", emotion="celebrating",
                                              query="great", request_id="r2")
        self.assertEqual(cmd.gesture_id, "acknowledgement")
        self.assertEqual(cmd.clip, "LIB_communication_thumbsup")

    def test_curious_override_to_thinking(self):
        cmd = self.coordinator.select_gesture(intent="explain", emotion="curious",
                                              query="how", request_id="r3")
        self.assertEqual(cmd.gesture_id, "thinking_pose")
        self.assertEqual(cmd.clip, "LIB_thinking")

    def test_surprised_override_to_greeting(self):
        cmd = self.coordinator.select_gesture(intent="explain", emotion="surprised",
                                              query="wow", request_id="r4")
        self.assertEqual(cmd.category, "greeting")


class TestNeutralPoseRecovery(unittest.TestCase):
    def setUp(self):
        self.coordinator = GestureCoordinator()

    def test_reset_to_neutral(self):
        cmd = self.coordinator.reset_to_neutral(request_id="r1",
                                                conversation_id="c1",
                                                turn_id="t1")
        self.assertEqual(cmd.gesture_id, "neutral_idle")
        self.assertEqual(cmd.clip, "LIB_idle")
        self.assertTrue(cmd.loop)
        self.assertEqual(cmd.conversation_id, "c1")
        self.assertEqual(cmd.turn_id, "t1")
        self.assertEqual(cmd.status, GestureCommandStatus.PLAYING.value)
        self.assertEqual(cmd.reason, "returned to neutral")


class TestResolveToAnimationCommand(unittest.TestCase):
    def setUp(self):
        self.coordinator = GestureCoordinator()
        self.cmd = self.coordinator.select_gesture(
            intent="explain", query="explain this", request_id="r1",
            conversation_id="c1", turn_id="t1",
        )

    def test_output_shape(self):
        from backend.services.animation_state_machine import AnimationState
        ac = self.coordinator.resolve_to_animation_command(self.cmd, AnimationState.SPEAKING)
        for field in ("animation_id", "clip", "state", "priority", "loop",
                      "transition_duration", "blend_time", "request_id",
                      "conversation_id", "turn_id", "blendshape_targets",
                      "expression", "gesture_id", "category", "hand",
                      "duration", "reason", "fallback_used"):
            self.assertIn(field, ac, f"missing field {field}")
        self.assertEqual(ac["animation_id"], ac["clip"])
        self.assertEqual(ac["clip"], "LIB_communication_explain")
        self.assertTrue(clip_is_canonical(ac["animation_id"]))
        self.assertEqual(ac["conversation_id"], "c1")
        self.assertEqual(ac["turn_id"], "t1")

    def test_non_canonical_clip_falls_back_to_idle(self):
        from backend.services.animation_state_machine import AnimationState
        bad = GestureCommand(
            gesture_id="bad", category="greeting", clip="NOT_A_CLIP",
            loop=False, priority="normal", duration=1.0, hand="right",
            transition_behaviour="x", request_id="r1",
        )
        ac = self.coordinator.resolve_to_animation_command(bad, AnimationState.IDLE)
        self.assertEqual(ac["clip"], "LIB_idle")
        self.assertTrue(clip_is_canonical(ac["animation_id"]))


class TestConcurrentGestureRequests(unittest.TestCase):
    def test_concurrent_selection_is_thread_safe(self):
        coordinator = GestureCoordinator()
        errors = []

        def worker(prefix):
            try:
                for i in range(20):
                    intent = "greet" if i % 2 == 0 else "explain"
                    coordinator.select_gesture(
                        intent=intent, query="hello",
                        request_id=f"{prefix}-{i}",
                    )
            except Exception as exc:  # pragma: no cover - defensive
                errors.append(exc)

        threads = [threading.Thread(target=worker, args=(f"t{n}",)) for n in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        self.assertEqual(errors, [])
        # Last gesture must be a valid gesture id.
        last = coordinator.get_last_gesture()
        self.assertIn(last, GESTURE_BY_ID)


class TestModuleSingleton(unittest.TestCase):
    def test_singleton_exists_and_is_coordinator(self):
        self.assertIsInstance(gesture_coordinator, GestureCoordinator)


if __name__ == "__main__":
    unittest.main()
