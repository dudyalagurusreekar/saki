"""
SAKI Phase 5.1 — Animation State Manager
========================================
Manages the avatar's current animation state and produces structured animation
commands for the frontend renderer.

The manager is the execution side of the animation subsystem. It owns:
  * the current animation state (delegated to AnimationStateMachine),
  * coordination of animation priorities and preemption/interruption,
  * animation-completion handling and return-to-idle behaviour,
  * validation of every command before it is handed to the frontend,
  * production of a structured, frontend-ready animation command.

The manager is deliberately decoupled from how commands are delivered. It
invokes an optional ``on_command`` callback (default: record to an internal
sink) so the same manager can feed a WebSocket bridge, an HTTP endpoint, or
a test harness without change. It never plays a GLB animation itself and
never addresses bones; the frontend avatar renderer executes the commands.
"""

from __future__ import annotations

import asyncio
import time
import threading
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional

from backend.services.animation_state_machine import (
    AnimationPriority,
    AnimationState,
    AnimationStateMachine,
    TransitionResult,
    _coerce_priority,
    clip_is_canonical,
    clip_is_supported,
    clip_behaviour,
    fallback_clip_for,
    is_saki_candidate_enabled,
    loop_for_clip,
    preferred_ml_clip_for,
    transition_duration_for,
)


# ---------------------------------------------------------------------------
# Frontend communication contract
# ---------------------------------------------------------------------------
#
# Structured animation command produced by the backend and consumed by the
# frontend avatar renderer. Adapts the existing frontend contract
# (frontend/src/components/avatar/types.ts -> AvatarBehaviorCommand:
# { clip, blend_time, blendshape_targets, state }) while carrying the Phase 5
# fields (animation_id, priority, loop, transition_duration, request_id).
#
# Frontend mapping notes (AvatarAnimationController.play):
#   animation_id / clip      -> clip name passed to mixer.clipAction
#   transition_duration      -> crossfadeDuration
#   loop                     -> loop (THREE.LoopRepeat vs LoopOnce)
#   state                    -> informs AvatarState / expression controller


class CommandStatus(str, Enum):
    PENDING = "pending"
    PLAYING = "playing"
    COMPLETED = "completed"
    INTERRUPTED = "interrupted"
    CANCELLED = "cancelled"
    REJECTED = "rejected"
    FALLBACK = "fallback"


@dataclass
class AnimationCommand:
    """A validated, frontend-ready animation command."""

    animation_id: str
    state: str
    priority: str
    loop: bool
    transition_duration: float
    request_id: str
    conversation_id: Optional[str] = None
    turn_id: Optional[str] = None
    clip: str = ""
    blend_time: float = 0.35
    blendshape_targets: Dict[str, float] = field(default_factory=dict)
    expression: str = "neutral"
    status: str = CommandStatus.PENDING.value
    timestamp: float = field(default_factory=time.time)
    reason: str = ""
    cancelled: bool = False
    fallback_clip: str = "LIB_idle"
    gaze: str = "user"
    head_action: str = "none"
    camera_hint: str = "conversational"
    phase: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "animation_id": self.animation_id,
            "state": self.state,
            "priority": self.priority,
            "loop": self.loop,
            "transition_duration": self.transition_duration,
            "request_id": self.request_id,
            "conversation_id": self.conversation_id,
            "turn_id": self.turn_id,
            "clip": self.clip or self.animation_id,
            "blend_time": self.blend_time,
            "blendshape_targets": self.blendshape_targets,
            "expression": self.expression,
            "status": self.status,
            "timestamp": self.timestamp,
            "reason": self.reason,
            "cancelled": self.cancelled,
            "fallback_clip": self.fallback_clip or fallback_clip_for(self.animation_id),
            "gaze": self.gaze,
            "head_action": self.head_action,
            "camera_hint": self.camera_hint,
            "phase": self.phase or self.state,
        }


def new_request_id() -> str:
    return f"req_{uuid.uuid4().hex[:12]}"


# ---------------------------------------------------------------------------
# Manager
# ---------------------------------------------------------------------------

class AnimationStateManager:
    """Coordinates animation state, priority, and frontend command emission."""

    def __init__(
        self,
        state_machine: Optional[AnimationStateMachine] = None,
        on_command: Optional[Callable[[AnimationCommand], None]] = None,
    ) -> None:
        self._lock = threading.RLock()
        self._state_machine = state_machine or AnimationStateMachine()
        self._on_command = on_command
        self._command_sink: List[AnimationCommand] = []

        self._current_command: Optional[AnimationCommand] = None
        self._current_state = AnimationState.IDLE
        self._current_priority = AnimationPriority.NORMAL
        self._current_request_id: Optional[str] = None

        self._stats = {
            "commands_emitted": 0,
            "commands_rejected": 0,
            "interruptions": 0,
            "cancellations": 0,
            "fallbacks": 0,
            "return_to_idle": 0,
            "cooldown_skips": 0,
        }
        self._clip_last_played_at: Dict[str, float] = {}
        self._clip_play_counts: Dict[str, int] = {}
        self._last_transition_time: float = 0.0

    # -- configuration ---------------------------------------------------

    def set_command_handler(self, on_command: Callable[[AnimationCommand], None]) -> None:
        """Register the sink that delivers commands to the frontend."""
        with self._lock:
            self._on_command = on_command

    def get_state_machine(self) -> AnimationStateMachine:
        return self._state_machine

    # -- queries ---------------------------------------------------------

    def get_current_state(self) -> AnimationState:
        with self._lock:
            return self._current_state

    def get_current_command(self) -> Optional[AnimationCommand]:
        with self._lock:
            return self._current_command

    def get_command_history(self) -> List[AnimationCommand]:
        with self._lock:
            return list(self._command_sink)

    def get_stats(self) -> Dict[str, int]:
        with self._lock:
            return dict(self._stats)

    def get_observability_snapshot(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "current_state": self._current_state.value,
                "current_clip": self._current_animation_clip(),
                "current_priority": self._current_priority.value,
                "prefer_motion_library": self._state_machine.get_prefer_motion_library(),
                "recent_clips": self._state_machine.get_recent_clips(),
                "clip_play_counts": dict(self._clip_play_counts),
                "stats": dict(self._stats),
            }

    def is_clip_in_cooldown(self, clip_id: str, cooldown_seconds: float) -> bool:
        if cooldown_seconds <= 0:
            return False
        with self._lock:
            last_t = self._clip_last_played_at.get(clip_id)
            return last_t is not None and (time.time() - last_t) < cooldown_seconds

    # -- command validation ----------------------------------------------

    @staticmethod
    def validate_command(command: AnimationCommand) -> tuple[bool, str]:
        """Validate every animation command before it is sent to the frontend.

        Returns (ok, reason). A command is invalid if its animation clip is not
        a verified canonical or Phase 5C motion-library clip, or its
        priority/state are malformed.
        """
        if not command.animation_id or not clip_is_supported(command.animation_id):
            return False, f"non-canonical or missing animation_id: {command.animation_id!r}"
        try:
            AnimationState(command.state.upper())
        except (ValueError, AttributeError):
            return False, f"invalid animation state: {command.state!r}"
        try:
            AnimationPriority(command.priority.lower())
        except (ValueError, AttributeError):
            return False, f"invalid priority: {command.priority!r}"
        if command.transition_duration < 0 or command.transition_duration > 10:
            return False, f"invalid transition_duration: {command.transition_duration}"
        return True, "valid"

    # -- event intake ----------------------------------------------------

    def request_transition(
        self,
        target_state: AnimationState,
        intent: Optional[str] = None,
        emotion: Optional[str] = None,
        priority: object = AnimationPriority.NORMAL,
        request_id: Optional[str] = None,
        conversation_id: Optional[str] = None,
        turn_id: Optional[str] = None,
        blendshape_targets: Optional[Dict[str, float]] = None,
        expression: str = "neutral",
        clip: Optional[str] = None,
        force: bool = False,
        min_cooldown_seconds: float = 0.0,
        gaze: str = "user",
        head_action: str = "none",
        camera_hint: str = "conversational",
        phase: str = "",
    ) -> Optional[AnimationCommand]:
        """Handle a behaviour-planning / user-interaction event.

        Requests a state transition through the state machine and, if approved,
        builds and validates a structured animation command. Returns the
        command (or None when the transition is rejected / no-action).

        When ``clip`` is provided and is a verified supported clip (LIB_* or
        approved ML_*), it is used directly. Rejected/missing clips safely fall
        back to a verified canonical clip.
        """
        priority = _coerce_priority(priority)
        request_id = request_id or new_request_id()

        with self._lock:
            if (
                min_cooldown_seconds > 0
                and not force
                and priority != AnimationPriority.INTERRUPT
                and clip
                and self.is_clip_in_cooldown(clip, min_cooldown_seconds)
            ):
                self._stats["cooldown_skips"] += 1
                clip = fallback_clip_for(clip)

        result: TransitionResult = self._state_machine.transition_to(
            target_state=target_state,
            intent=intent,
            emotion=emotion,
            priority=priority,
            request_id=request_id,
            force=force,
        )

        with self._lock:
            if not result.allowed:
                self._stats["commands_rejected"] += 1
                cmd = AnimationCommand(
                    animation_id=self._current_animation_clip(),
                    state=self._current_state.value,
                    priority=self._current_priority.value,
                    loop=self._current_loop(),
                    transition_duration=self._current_duration(),
                    request_id=request_id,
                    conversation_id=conversation_id,
                    turn_id=turn_id,
                    status=CommandStatus.REJECTED.value,
                    reason=result.reason,
                )
                self._dispatch(cmd)
                return cmd

            if result.no_action:
                # Same animation already active: do not re-trigger.
                current = self._current_command
                if current is None:
                    current = self._build_command(
                        result, intent=intent, emotion=emotion,
                        blendshape_targets=blendshape_targets or {},
                        expression=expression,
                        conversation_id=conversation_id,
                        turn_id=turn_id,
                    )
                    current.status = CommandStatus.PLAYING.value
                    self._current_command = current
                    self._command_sink.append(current)
                    self._stats["commands_emitted"] += 1
                    self._dispatch(current)
                return current

            # Clip override (e.g. supplied by the gesture coordinator) takes
            # precedence when it is a verified supported clip; otherwise resolve
            # from intent/state or fallback safely.
            fallback_used = False
            if clip and clip_is_supported(clip):
                clip_override = clip
            else:
                clip_override = None
                if clip:
                    fallback_used = True
                    self._stats["fallbacks"] += 1
            clip = clip_override or result.animation_id
            if clip_override:
                loop, duration = clip_behaviour(clip)
            else:
                loop = result.loop
                duration = result.transition_duration

            cmd = self._build_command(
                result,
                intent=intent,
                emotion=emotion,
                blendshape_targets=blendshape_targets or {},
                expression=expression,
                conversation_id=conversation_id,
                turn_id=turn_id,
            )
            cmd.animation_id = clip
            cmd.clip = clip
            cmd.loop = loop
            cmd.blend_time = duration
            cmd.transition_duration = duration
            cmd.fallback_clip = fallback_clip_for(clip)
            cmd.gaze = gaze
            cmd.head_action = head_action
            cmd.camera_hint = camera_hint
            cmd.phase = phase or result.to_state.value
            cmd.state = result.to_state.value
            cmd.priority = result.priority.value
            cmd.request_id = result.request_id
            cmd.status = CommandStatus.FALLBACK.value if fallback_used else CommandStatus.PLAYING.value
            cmd.reason = result.reason

            now = time.time()
            self._current_state = result.to_state
            self._current_priority = result.priority
            self._current_request_id = result.request_id
            self._current_command = cmd
            self._last_transition_time = now
            self._clip_last_played_at[clip] = now
            self._clip_play_counts[clip] = self._clip_play_counts.get(clip, 0) + 1

            self._command_sink.append(cmd)
            self._stats["commands_emitted"] += 1
            self._dispatch(cmd)
            return cmd

    # -- lifecycle: completion / interruption ----------------------------

    def handle_animation_completed(self, request_id: str) -> Optional[AnimationCommand]:
        """Called by the frontend when a non-looping animation finishes.

        Returns a return-to-idle command when appropriate (one-shot gestures,
        greetings, posture changes, locomotion stops). Looping animations
        (idle, speaking, listening, thinking) do not auto-return.
        """
        with self._lock:
            current = self._current_command
            if current is None or current.request_id != request_id:
                return None

            clip = current.animation_id
            is_loop, _ = clip_behaviour(clip)

            if is_loop:
                current.status = CommandStatus.COMPLETED.value
                self._dispatch(current)
                return current

            # Non-looping clip finished: return to idle.
            return self._return_to_idle(
                reason=f"animation {clip} completed",
                follow_up_request_id=new_request_id(),
            )

    def handle_interruption(self, request_id: str, reason: str = "interrupted") -> Optional[AnimationCommand]:
        """Cancel/interrupt the currently playing animation for request_id."""
        with self._lock:
            current = self._current_command
            if current is None:
                return None
            if current.request_id != request_id:
                # Not the active request; nothing to cancel.
                return None

            self._stats["interruptions"] += 1
            current.status = CommandStatus.INTERRUPTED.value
            current.cancelled = True
            current.reason = reason
            self._dispatch(current)

            return self._return_to_idle(
                reason=reason,
                follow_up_request_id=new_request_id(),
            )

    def handle_cancellation(self, request_id: str, reason: str = "cancelled") -> Optional[AnimationCommand]:
        """Cancel a pending/active command without returning to idle."""
        with self._lock:
            current = self._current_command
            if current is None or current.request_id != request_id:
                return None
            self._stats["cancellations"] += 1
            current.status = CommandStatus.CANCELLED.value
            current.cancelled = True
            current.reason = reason
            self._dispatch(current)
            self._current_command = None
            self._current_state = AnimationState.IDLE
            self._current_priority = AnimationPriority.NORMAL
            self._current_request_id = None
            return current

    # -- internal helpers ------------------------------------------------

    def _return_to_idle(
        self,
        reason: str,
        follow_up_request_id: Optional[str] = None,
    ) -> AnimationCommand:
        follow_up_request_id = follow_up_request_id or new_request_id()
        result = self._state_machine.reset_to_idle(request_id=follow_up_request_id)

        conv_id = None
        turn_id_val = None
        current = self._current_command
        if current is not None:
            conv_id = current.conversation_id
            turn_id_val = current.turn_id

        cmd = self._build_command(
            result,
            intent=None,
            emotion=None,
            blendshape_targets={},
            expression="neutral",
            conversation_id=conv_id,
            turn_id=turn_id_val,
        )
        cmd.animation_id = result.animation_id
        cmd.clip = result.animation_id
        cmd.loop = result.loop
        cmd.blend_time = result.transition_duration
        cmd.transition_duration = result.transition_duration
        cmd.state = result.to_state.value
        cmd.priority = result.priority.value
        cmd.request_id = result.request_id
        cmd.status = CommandStatus.PLAYING.value if result.allowed else CommandStatus.FALLBACK.value
        cmd.reason = reason or result.reason

        with self._lock:
            self._current_state = result.to_state
            self._current_priority = result.priority
            self._current_request_id = result.request_id
            self._current_command = cmd
            self._command_sink.append(cmd)
            self._stats["return_to_idle"] += 1
            self._stats["commands_emitted"] += 1
        self._dispatch(cmd)
        return cmd

    def _build_command(
        self,
        result: TransitionResult,
        intent: Optional[str],
        emotion: Optional[str],
        blendshape_targets: Dict[str, float],
        expression: str,
        conversation_id: Optional[str] = None,
        turn_id: Optional[str] = None,
    ) -> AnimationCommand:
        clip = result.animation_id
        loop, duration = clip_behaviour(clip)
        return AnimationCommand(
            animation_id=clip,
            state=result.to_state.value,
            priority=result.priority.value,
            loop=loop,
            transition_duration=duration,
            request_id=result.request_id,
            conversation_id=conversation_id,
            turn_id=turn_id,
            clip=clip,
            blend_time=duration,
            blendshape_targets=dict(blendshape_targets),
            expression=expression,
            status=CommandStatus.PENDING.value,
            reason=result.reason,
        )

    def _current_animation_clip(self) -> str:
        try:
            return self._state_machine.get_current_animation()[0]
        except Exception:
            return "LIB_idle"

    def _current_loop(self) -> bool:
        try:
            return self._state_machine.get_current_animation()[1]
        except Exception:
            return True

    def _current_duration(self) -> float:
        try:
            return self._state_machine.get_current_animation()[2]
        except Exception:
            return 0.40

    def _dispatch(self, command: AnimationCommand) -> None:
        handler = self._on_command
        if handler is not None:
            try:
                handler(command)
            except Exception:
                # Never let a delivery failure corrupt state; sink still holds it.
                pass

    async def dispatch_async(self, command: AnimationCommand) -> None:
        """Asynchronously dispatch a command (non-blocking delivery)."""
        loop = asyncio.get_event_loop()
        handler = self._on_command
        if handler is not None:
            if asyncio.iscoroutinefunction(handler):
                await handler(command)
            else:
                await loop.run_in_executor(None, handler, command)


# Module-level singleton using central candidate avatar configuration.
animation_state_manager = AnimationStateManager(
    state_machine=AnimationStateMachine(prefer_saki_library=is_saki_candidate_enabled())
)
