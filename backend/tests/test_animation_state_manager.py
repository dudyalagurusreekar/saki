"""
SAKI Phase 5 Task 1 — Animation State Manager unit tests.

Covers:
  * Current animation state management
  * Structured animation command production for the frontend
  * Command validation before emission
  * Return-to-idle on animation completion
  * Interruption and cancellation
  * Priority coordination
  * Repeated / concurrent event handling
  * Mocked frontend communication (command sink)
"""

import threading
import unittest
from unittest.mock import MagicMock

from backend.services.animation_state_manager import (
    AnimationStateManager,
    AnimationCommand,
    CommandStatus,
    animation_state_manager,
)
from backend.services.animation_state_machine import (
    AnimationState,
    AnimationPriority,
)

CANONICAL_IDS = set([
    "LIB_idle", "LIB_idle_shift", "LIB_greeting_namaste", "LIB_namaste_hold",
    "LIB_greeting_wave", "LIB_communication_explain", "LIB_communication_point",
    "LIB_communication_thumbsup", "LIB_thinking", "LIB_listening_nod",
    "LIB_walk", "LIB_turning", "LIB_sitting_down", "LIB_sitting_idle",
    "LIB_standing_up", "LIB_reach", "LIB_pickup_place", "LIB_stop",
])


class TestAnimationCommand(unittest.TestCase):
    def test_command_to_dict_shape(self):
        cmd = AnimationCommand(
            animation_id="LIB_idle",
            state="IDLE",
            priority="normal",
            loop=True,
            transition_duration=0.4,
            request_id="req_1",
            clip="LIB_idle",
            blend_time=0.4,
            blendshape_targets={"Smile": 0.32},
            expression="friendly_smile",
        )
        d = cmd.to_dict()
        self.assertEqual(d["animation_id"], "LIB_idle")
        self.assertEqual(d["state"], "IDLE")
        self.assertEqual(d["priority"], "normal")
        self.assertTrue(d["loop"])
        self.assertEqual(d["transition_duration"], 0.4)
        self.assertEqual(d["request_id"], "req_1")
        self.assertEqual(d["clip"], "LIB_idle")
        self.assertEqual(d["blend_time"], 0.4)
        self.assertEqual(d["blendshape_targets"], {"Smile": 0.32})
        self.assertEqual(d["expression"], "friendly_smile")
        self.assertEqual(d["status"], "pending")

    def test_validate_command_accepts_valid(self):
        cmd = AnimationCommand(animation_id="LIB_walk", state="WALKING", priority="normal",
                               loop=True, transition_duration=0.45, request_id="req_1")
        ok, reason = AnimationStateManager.validate_command(cmd)
        self.assertTrue(ok)
        self.assertEqual(reason, "valid")

    def test_validate_command_rejects_non_canonical_clip(self):
        cmd = AnimationCommand(animation_id="NOT_A_CLIP", state="IDLE", priority="normal",
                               loop=True, transition_duration=0.4, request_id="req_1")
        ok, reason = AnimationStateManager.validate_command(cmd)
        self.assertFalse(ok)
        self.assertIn("non-canonical", reason)

    def test_validate_command_rejects_bad_state(self):
        cmd = AnimationCommand(animation_id="LIB_idle", state="NOT_A_STATE", priority="normal",
                               loop=True, transition_duration=0.4, request_id="req_1")
        ok, reason = AnimationStateManager.validate_command(cmd)
        self.assertFalse(ok)

    def test_validate_command_rejects_bad_priority(self):
        cmd = AnimationCommand(animation_id="LIB_idle", state="IDLE", priority="critical",
                               loop=True, transition_duration=0.4, request_id="req_1")
        ok, reason = AnimationStateManager.validate_command(cmd)
        self.assertFalse(ok)

    def test_validate_command_rejects_bad_duration(self):
        cmd = AnimationCommand(animation_id="LIB_idle", state="IDLE", priority="normal",
                               loop=True, transition_duration=-1.0, request_id="req_1")
        ok, reason = AnimationStateManager.validate_command(cmd)
        self.assertFalse(ok)


class TestAnimationStateManagerBasics(unittest.TestCase):
    def setUp(self):
        self.emitted = []
        self.manager = AnimationStateManager(on_command=lambda c: self.emitted.append(c))

    def test_request_transition_emits_command(self):
        cmd = self.manager.request_transition(AnimationState.SPEAKING, intent="explain",
                                              priority=AnimationPriority.NORMAL, request_id="r1")
        self.assertIsNotNone(cmd)
        self.assertEqual(cmd.animation_id, "LIB_communication_explain")
        self.assertEqual(cmd.state, "SPEAKING")
        self.assertEqual(cmd.priority, "normal")
        self.assertTrue(cmd.loop)
        self.assertEqual(cmd.clip, "LIB_communication_explain")
        self.assertEqual(cmd.status, "playing")
        self.assertEqual(len(self.emitted), 1)
        self.assertEqual(self.emitted[0].request_id, "r1")

    def test_command_is_validated_before_emission(self):
        # Every emitted command must carry a canonical clip.
        for c in self.emitted:
            self.assertIn(c.animation_id, CANONICAL_IDS)

    def test_repeated_same_animation_not_retriggered(self):
        self.manager.request_transition(AnimationState.SPEAKING, intent="explain",
                                        priority=AnimationPriority.NORMAL, request_id="r_same")
        count_before = len(self.emitted)
        cmd = self.manager.request_transition(AnimationState.SPEAKING, intent="explain",
                                              priority=AnimationPriority.NORMAL, request_id="r_same")
        self.assertEqual(cmd.animation_id, "LIB_communication_explain")
        # Same request id, same animation: no new emission.
        self.assertEqual(len(self.emitted), count_before)


class TestReturnToIdleAndCompletion(unittest.TestCase):
    def setUp(self):
        self.emitted = []
        self.manager = AnimationStateManager(on_command=lambda c: self.emitted.append(c))

    def test_non_looping_completion_returns_to_idle(self):
        cmd = self.manager.request_transition(AnimationState.GREETING, intent="greet",
                                              priority=AnimationPriority.HIGH, request_id="r_greet")
        self.assertEqual(cmd.animation_id, "LIB_greeting_wave")
        self.assertFalse(cmd.loop)

        done = self.manager.handle_animation_completed(cmd.request_id)
        self.assertIsNotNone(done)
        self.assertEqual(done.animation_id, "LIB_idle")
        self.assertEqual(done.state, "IDLE")

    def test_looping_animation_does_not_auto_return(self):
        cmd = self.manager.request_transition(AnimationState.SPEAKING, intent="explain",
                                              priority=AnimationPriority.NORMAL, request_id="r_speak")
        self.assertTrue(cmd.loop)
        done = self.manager.handle_animation_completed(cmd.request_id)
        # Looping animations remain as-is; no return-to-idle command emitted.
        self.assertEqual(done.animation_id, "LIB_communication_explain")
        self.assertEqual(done.state, "SPEAKING")

    def test_completion_for_unknown_request_returns_none(self):
        self.assertIsNone(self.manager.handle_animation_completed("req_unknown"))


class TestInterruptionAndCancellation(unittest.TestCase):
    def setUp(self):
        self.emitted = []
        self.manager = AnimationStateManager(on_command=lambda c: self.emitted.append(c))

    def test_interruption_marks_current_and_returns_idle(self):
        cmd = self.manager.request_transition(AnimationState.SPEAKING, intent="explain",
                                              priority=AnimationPriority.NORMAL, request_id="r_spk")
        ires = self.manager.handle_interruption(cmd.request_id, reason="barge-in")
        self.assertIsNotNone(ires)
        self.assertEqual(ires.animation_id, "LIB_idle")
        self.assertEqual(ires.state, "IDLE")
        # The interrupted command is marked cancelled/interrupted in place.
        self.assertEqual(cmd.status, "interrupted")
        self.assertTrue(cmd.cancelled)

    def test_interruption_of_unknown_request_returns_none(self):
        self.assertIsNone(self.manager.handle_interruption("req_unknown"))

    def test_cancellation_clears_current_command(self):
        cmd = self.manager.request_transition(AnimationState.SPEAKING, intent="explain",
                                              priority=AnimationPriority.NORMAL, request_id="r_spk")
        cres = self.manager.handle_cancellation(cmd.request_id, reason="cancelled")
        self.assertIsNotNone(cres)
        self.assertTrue(cres.cancelled)
        self.assertEqual(cres.status, "cancelled")
        self.assertIsNone(self.manager.get_current_command())

    def test_cancellation_of_unknown_request_returns_none(self):
        self.assertIsNone(self.manager.handle_cancellation("req_unknown"))


class TestPriorityCoordination(unittest.TestCase):
    def test_low_priority_blocked_while_high_active(self):
        manager = AnimationStateManager()
        manager.request_transition(AnimationState.SPEAKING, priority=AnimationPriority.HIGH,
                                   request_id="high")
        rej = manager.request_transition(AnimationState.LISTENING, priority=AnimationPriority.LOW,
                                         request_id="low")
        self.assertEqual(rej.status, "rejected")
        self.assertIn("insufficient", rej.reason)

    def test_interrupt_preempts_high_priority(self):
        manager = AnimationStateManager()
        manager.request_transition(AnimationState.SPEAKING, priority=AnimationPriority.HIGH,
                                   request_id="high")
        result = manager.request_transition(AnimationState.IDLE, priority=AnimationPriority.INTERRUPT,
                                            request_id="int")
        self.assertEqual(result.status, "playing")
        self.assertEqual(result.state, "IDLE")


class TestConcurrentEventHandling(unittest.TestCase):
    def test_concurrent_requests_are_thread_safe(self):
        manager = AnimationStateManager()
        errors = []

        def worker(prefix):
            try:
                for i in range(20):
                    state = AnimationState.SPEAKING if i % 2 == 0 else AnimationState.IDLE
                    manager.request_transition(state, intent="explain",
                                               priority=AnimationPriority.NORMAL,
                                               request_id=f"{prefix}-{i}")
            except Exception as exc:  # pragma: no cover - defensive
                errors.append(exc)

        threads = [threading.Thread(target=worker, args=(f"t{n}",)) for n in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        self.assertEqual(errors, [])
        # State must be a valid animation state at all times.
        final = manager.get_current_state()
        self.assertIsInstance(final, AnimationState)
        # Every emitted command must carry a canonical clip.
        for cmd in manager.get_command_history():
            self.assertIn(cmd.animation_id, CANONICAL_IDS)

    def test_mock_frontend_handler_receives_all_commands(self):
        received = []
        manager = AnimationStateManager(on_command=lambda c: received.append(c))
        manager.request_transition(AnimationState.GREETING, intent="greet",
                                   priority=AnimationPriority.HIGH, request_id="c1")
        manager.request_transition(AnimationState.SPEAKING, intent="explain",
                                   priority=AnimationPriority.INTERRUPT, request_id="c2")
        self.assertEqual(len(received), 2)
        self.assertEqual(received[0].animation_id, "LIB_greeting_wave")
        self.assertEqual(received[1].animation_id, "LIB_communication_explain")


class TestModuleSingleton(unittest.TestCase):
    def test_singleton_exists_and_is_manager(self):
        self.assertIsInstance(animation_state_manager, AnimationStateManager)


class TestCommandPayloadAndDelivery(unittest.TestCase):
    """Backend-to-frontend command delivery contract (mocked frontend)."""

    def setUp(self):
        self.received = []
        self.manager = AnimationStateManager(on_command=lambda c: self.received.append(c))

    def test_emitted_command_has_valid_frontend_shape(self):
        cmd = self.manager.request_transition(
            AnimationState.SPEAKING, intent="explain",
            priority=AnimationPriority.NORMAL, request_id="r1",
            conversation_id="conv1", turn_id="turn1",
        )
        self.assertIsNotNone(cmd)
        d = cmd.to_dict()
        for field in ("animation_id", "state", "priority", "loop", "transition_duration",
                      "request_id", "clip", "blend_time", "conversation_id", "turn_id",
                      "blendshape_targets", "expression", "status"):
            self.assertIn(field, d, f"missing field {field}")
        self.assertEqual(d["conversation_id"], "conv1")
        self.assertEqual(d["turn_id"], "turn1")
        self.assertIn(d["animation_id"], CANONICAL_IDS)
        # One command emitted.
        self.assertEqual(len(self.received), 1)
        self.assertEqual(self.received[0].request_id, "r1")

    def test_all_18_canonical_via_manager(self):
        for state in AnimationState:
            m = AnimationStateManager()
            cmd = m.request_transition(state, request_id=f"req_{state.value}")
            self.assertIsNotNone(cmd)
            self.assertIn(cmd.animation_id, CANONICAL_IDS,
                          f"{state.value} resolved to non-canonical {cmd.animation_id}")

    def test_missing_clip_falls_back_and_invalid_rejected(self):
        # A state without a dedicated clip falls back to LIB_idle (canonical).
        m = AnimationStateManager()
        cmd = m.request_transition(AnimationState.EMOTIONAL, request_id="r1")
        self.assertEqual(cmd.animation_id, "LIB_idle")
        # validate_command rejects non-canonical clips.
        ok, _ = AnimationStateManager.validate_command(
            AnimationCommand(animation_id="NOT_A_CLIP", state="IDLE", priority="normal",
                             loop=True, transition_duration=0.4, request_id="r1"))
        self.assertFalse(ok)

    def test_repeated_command_does_not_duplicate(self):
        self.manager.request_transition(
            AnimationState.GREETING, intent="greet",
            priority=AnimationPriority.HIGH, request_id="same",
        )
        before = len(self.received)
        cmd = self.manager.request_transition(
            AnimationState.GREETING, intent="greet",
            priority=AnimationPriority.HIGH, request_id="same",
        )
        self.assertEqual(cmd.animation_id, "LIB_greeting_wave")
        # Same request id + same animation => no re-emission.
        self.assertEqual(len(self.received), before)

    def test_priority_interruption_and_recovery(self):
        self.manager.request_transition(
            AnimationState.SPEAKING, intent="explain",
            priority=AnimationPriority.HIGH, request_id="high",
        )
        # Low priority cannot preempt high.
        rej = self.manager.request_transition(
            AnimationState.LISTENING, intent="listen",
            priority=AnimationPriority.LOW, request_id="low",
        )
        self.assertEqual(rej.status, "rejected")
        # Interrupt preempts high and returns to idle.
        ires = self.manager.request_transition(
            AnimationState.IDLE, priority=AnimationPriority.INTERRUPT,
            request_id="int",
        )
        self.assertEqual(ires.status, "playing")
        self.assertEqual(ires.animation_id, "LIB_idle")
        # After interrupt (back to NORMAL idle), speaking is allowed again.
        speak = self.manager.request_transition(
            AnimationState.SPEAKING, intent="explain",
            priority=AnimationPriority.NORMAL, request_id="speak",
        )
        self.assertEqual(speak.status, "playing")
        self.assertEqual(speak.animation_id, "LIB_communication_explain")

    def test_animation_completion_returns_to_idle(self):
        cmd = self.manager.request_transition(
            AnimationState.GREETING, intent="greet",
            priority=AnimationPriority.HIGH, request_id="g1",
        )
        self.assertEqual(cmd.animation_id, "LIB_greeting_wave")
        self.assertFalse(cmd.loop)
        done = self.manager.handle_animation_completed(cmd.request_id)
        self.assertIsNotNone(done)
        self.assertEqual(done.animation_id, "LIB_idle")
        self.assertEqual(done.state, "IDLE")
        self.assertEqual(done.status, "playing")

    def test_looping_animation_does_not_return_to_idle(self):
        cmd = self.manager.request_transition(
            AnimationState.SPEAKING, intent="explain",
            priority=AnimationPriority.NORMAL, request_id="s1",
        )
        self.assertTrue(cmd.loop)
        done = self.manager.handle_animation_completed(cmd.request_id)
        self.assertEqual(done.animation_id, "LIB_communication_explain")
        self.assertEqual(done.state, "SPEAKING")

    def test_interruption_marks_current_and_returns_idle(self):
        cmd = self.manager.request_transition(
            AnimationState.SPEAKING, intent="explain",
            priority=AnimationPriority.NORMAL, request_id="s1",
        )
        ires = self.manager.handle_interruption(cmd.request_id, reason="barge-in")
        self.assertIsNotNone(ires)
        self.assertEqual(ires.animation_id, "LIB_idle")
        self.assertEqual(cmd.status, "interrupted")
        self.assertTrue(cmd.cancelled)


if __name__ == "__main__":
    unittest.main()
