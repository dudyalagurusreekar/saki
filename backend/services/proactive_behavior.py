"""
SAKI Phase 5C — Controlled Autonomous / Proactive Behaviour Engine
==================================================================
Provides subtle, lifelike, zero-LLM autonomous avatar micro-reactions while idle,
strictly bounded by user toggle, interaction context validation, priorities,
cooldowns, and anti-repetition guards.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from backend.core.config import settings
from backend.services.animation_state_machine import AnimationPriority, AnimationState, clip_behaviour
from backend.services.animation_state_manager import AnimationCommand, AnimationStateManager, animation_state_manager
from backend.services.context_behavior_engine import (
    ContextBehaviorEngine,
    ConversationContextState,
    EXPRESSION_PRESETS,
    TurnPhase,
    context_behavior_engine,
)


@dataclass(frozen=True)
class ProactiveActionSpec:
    action_id: str
    clip: str
    gaze: str
    expression: str
    head_action: str
    cooldown_seconds: float
    description: str


SAKI_PROACTIVE_ACTION_POOL: tuple[ProactiveActionSpec, ...] = (
    ProactiveActionSpec(
        action_id="weight_shift",
        clip="SAKI_idle_weight_shift",
        gaze="user",
        expression="friendly_smile",
        head_action="none",
        cooldown_seconds=30.0,
        description="Subtle standing weight shift while waiting attentively",
    ),
    ProactiveActionSpec(
        action_id="curious_glance",
        clip="SAKI_subtle_head_look",
        gaze="glance_left",
        expression="curious",
        head_action="curious_tilt",
        cooldown_seconds=45.0,
        description="Gentle look around before returning gaze to the user",
    ),
    ProactiveActionSpec(
        action_id="posture_settle",
        clip="SAKI_posture_adjust",
        gaze="user",
        expression="neutral",
        head_action="none",
        cooldown_seconds=45.0,
        description="Relaxed natural posture reset",
    ),
    ProactiveActionSpec(
        action_id="attentive_acknowledgement",
        clip="SAKI_gentle_nod",
        gaze="user",
        expression="warm_smile",
        head_action="gentle_nod",
        cooldown_seconds=50.0,
        description="Soft attentive nod showing readiness to engage",
    ),
)

PROACTIVE_ACTION_POOL: tuple[ProactiveActionSpec, ...] = (
    ProactiveActionSpec(
        action_id="weight_shift",
        clip="ML_idle_weight_shift",
        gaze="user",
        expression="friendly_smile",
        head_action="none",
        cooldown_seconds=30.0,
        description="Subtle standing weight shift while waiting attentively",
    ),
    ProactiveActionSpec(
        action_id="curious_glance",
        clip="ML_head_turn",
        gaze="glance_left",
        expression="curious",
        head_action="curious_tilt",
        cooldown_seconds=45.0,
        description="Gentle look around before returning gaze to the user",
    ),
    ProactiveActionSpec(
        action_id="posture_settle",
        clip="ML_standing_transition",
        gaze="user",
        expression="neutral",
        head_action="none",
        cooldown_seconds=45.0,
        description="Relaxed natural posture reset",
    ),
    ProactiveActionSpec(
        action_id="attentive_acknowledgement",
        clip="ML_gentle_nod",
        gaze="user",
        expression="warm_smile",
        head_action="gentle_nod",
        cooldown_seconds=50.0,
        description="Soft attentive nod showing readiness to engage",
    ),
)


@dataclass
class ProactiveConfig:
    enabled: bool = True
    min_idle_seconds: float = 12.0
    global_cooldown_seconds: float = 16.0
    per_action_cooldown_seconds: float = 35.0
    respect_mic_active: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return {
            "enabled": self.enabled,
            "min_idle_seconds": self.min_idle_seconds,
            "global_cooldown_seconds": self.global_cooldown_seconds,
            "per_action_cooldown_seconds": self.per_action_cooldown_seconds,
            "respect_mic_active": self.respect_mic_active,
        }


class ProactiveBehaviorManager:
    """Deterministic zero-LLM autonomous avatar micro-behaviour coordinator."""

    def __init__(
        self,
        context_engine: Optional[ContextBehaviorEngine] = None,
        state_manager: Optional[AnimationStateManager] = None,
    ) -> None:
        self._lock = threading.RLock()
        self._context_engine = context_engine or context_behavior_engine
        self._state_manager = state_manager or animation_state_manager
        self._config = ProactiveConfig()
        self._last_global_trigger_at: float = 0.0
        self._action_last_used_at: Dict[str, float] = {}
        self._history: List[Dict[str, Any]] = []
        self._suppress_counts: Dict[str, int] = {
            "disabled": 0,
            "busy_context": 0,
            "min_idle_not_met": 0,
            "global_cooldown": 0,
            "all_actions_in_cooldown": 0,
        }
        self._on_proactive_event: Optional[Callable[[str, Dict[str, Any]], None]] = None

    def set_event_handler(self, handler: Optional[Callable[[str, Dict[str, Any]], None]]) -> None:
        with self._lock:
            self._on_proactive_event = handler

    def update_config(
        self,
        enabled: Optional[bool] = None,
        min_idle_seconds: Optional[float] = None,
        global_cooldown_seconds: Optional[float] = None,
        per_action_cooldown_seconds: Optional[float] = None,
        respect_mic_active: Optional[bool] = None,
    ) -> ProactiveConfig:
        with self._lock:
            if enabled is not None:
                self._config.enabled = bool(enabled)
            if min_idle_seconds is not None:
                self._config.min_idle_seconds = max(3.0, float(min_idle_seconds))
            if global_cooldown_seconds is not None:
                self._config.global_cooldown_seconds = max(4.0, float(global_cooldown_seconds))
            if per_action_cooldown_seconds is not None:
                self._config.per_action_cooldown_seconds = max(8.0, float(per_action_cooldown_seconds))
            if respect_mic_active is not None:
                self._config.respect_mic_active = bool(respect_mic_active)
            return self._config

    def get_status(self, conversation_id: str = "default-session") -> Dict[str, Any]:
        with self._lock:
            ctx = self._context_engine.get_context(conversation_id)
            return {
                "config": self._config.to_dict(),
                "last_global_trigger_at": round(self._last_global_trigger_at, 3),
                "history_count": len(self._history),
                "recent_history": list(self._history[-10:]),
                "suppress_counts": dict(self._suppress_counts),
                "context_summary": ctx.to_dict(),
            }

    def can_trigger(
        self,
        conversation_id: str = "default-session",
        now: Optional[float] = None,
    ) -> tuple[bool, str]:
        ts = time.time() if now is None else float(now)
        with self._lock:
            if not self._config.enabled:
                self._suppress_counts["disabled"] += 1
                return False, "proactive_disabled"

            ctx: ConversationContextState = self._context_engine.get_context(conversation_id)
            if ctx.is_busy() or (self._config.respect_mic_active and ctx.user_speaking):
                self._suppress_counts["busy_context"] += 1
                return False, f"busy_context:{ctx.phase.value}"

            last_activity = max(ctx.last_user_activity_at, ctx.last_saki_speech_end_at)
            if (ts - last_activity) < self._config.min_idle_seconds:
                self._suppress_counts["min_idle_not_met"] += 1
                return False, "min_idle_not_met"

            if (ts - self._last_global_trigger_at) < self._config.global_cooldown_seconds:
                self._suppress_counts["global_cooldown"] += 1
                return False, "global_cooldown_active"

            return True, "ready"

    def evaluate_and_trigger(
        self,
        conversation_id: str = "default-session",
        now: Optional[float] = None,
        force: bool = False,
    ) -> Dict[str, Any]:
        ts = time.time() if now is None else float(now)
        with self._lock:
            if not force:
                allowed, reason = self.can_trigger(conversation_id, now=ts)
                if not allowed:
                    return {"triggered": False, "reason": reason, "command": None}
            elif not self._config.enabled:
                return {"triggered": False, "reason": "proactive_disabled", "command": None}

            active_pool = (
                SAKI_PROACTIVE_ACTION_POOL
                if self._context_engine.get_prefer_saki_library()
                else PROACTIVE_ACTION_POOL
            )
            recent_ids = [h["action_id"] for h in self._history[-2:]]
            candidates: List[ProactiveActionSpec] = []
            for spec in active_pool:
                if not force and spec.action_id in recent_ids:
                    continue
                last_used = self._action_last_used_at.get(spec.action_id, 0.0)
                cd = max(spec.cooldown_seconds, self._config.per_action_cooldown_seconds)
                if not force and (ts - last_used) < cd:
                    continue
                candidates.append(spec)

            if not candidates:
                # Relax recent_ids if cooldown allows another one, otherwise suppress
                for spec in active_pool:
                    last_used = self._action_last_used_at.get(spec.action_id, 0.0)
                    cd = max(spec.cooldown_seconds, self._config.per_action_cooldown_seconds)
                    if force or (ts - last_used) >= cd:
                        candidates.append(spec)
                        break

            if not candidates:
                self._suppress_counts["all_actions_in_cooldown"] += 1
                return {"triggered": False, "reason": "all_actions_in_cooldown", "command": None}

            chosen = candidates[0]
            blendshapes = dict(EXPRESSION_PRESETS.get(chosen.expression, EXPRESSION_PRESETS["friendly_smile"]))
            req_id = f"proactive_{chosen.action_id}_{int(ts * 1000)}"

            cmd: Optional[AnimationCommand] = self._state_manager.request_transition(
                target_state=AnimationState.IDLE,
                intent=chosen.action_id,
                emotion="friendly",
                priority=AnimationPriority.LOW,
                request_id=req_id,
                conversation_id=conversation_id,
                blendshape_targets=blendshapes,
                expression=chosen.expression,
                clip=chosen.clip,
                force=True,
            )

            ctx = self._context_engine.get_context(conversation_id)
            ctx.current_animation = cmd.animation_id if cmd else chosen.clip
            ctx.gaze = chosen.gaze
            ctx.head_action = chosen.head_action
            ctx.expression = chosen.expression
            ctx.updated_at = ts

            self._last_global_trigger_at = ts
            self._action_last_used_at[chosen.action_id] = ts
            record = {
                "timestamp": round(ts, 3),
                "conversation_id": conversation_id,
                "action_id": chosen.action_id,
                "clip": ctx.current_animation,
                "gaze": chosen.gaze,
                "expression": chosen.expression,
                "head_action": chosen.head_action,
            }
            self._history.append(record)
            if len(self._history) > 30:
                self._history.pop(0)

            payload = {
                "conversation_id": conversation_id,
                "proactive": True,
                "action_id": chosen.action_id,
                "clip": ctx.current_animation,
                "animation_id": ctx.current_animation,
                "loop": clip_behaviour(ctx.current_animation)[0],
                "blend_time": clip_behaviour(ctx.current_animation)[1],
                "state": AnimationState.IDLE.value,
                "phase": TurnPhase.IDLE.value,
                "expression": chosen.expression,
                "blendshape_targets": blendshapes,
                "gaze": chosen.gaze,
                "head_action": chosen.head_action,
            }
            if self._on_proactive_event:
                try:
                    self._on_proactive_event(conversation_id, payload)
                except Exception:
                    pass

            return {"triggered": True, "reason": "proactive_micro_reaction", "record": record, "payload": payload}


proactive_behavior_manager = ProactiveBehaviorManager()
