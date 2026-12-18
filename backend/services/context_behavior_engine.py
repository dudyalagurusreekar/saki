"""
SAKI Phase 5C — Unified Context & Behaviour Engine
==================================================
Cleanly separates:
  1. LLM intent & response text generation (owned by orchestrator/pipeline)
  2. Conversation Context Tracking (ConversationContextState)
  3. Deterministic Behaviour Planning (no LLM calls per-frame/idle/gaze)
  4. Multimodal Coordination (Animation + Expression + Gaze + Speech alignment)
  5. Deterministic Animation Execution (via AnimationStateManager & GestureCoordinator)
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional

from backend.core.config import settings
from backend.services.animation_state_machine import (
    AnimationPriority,
    AnimationState,
    clip_behaviour,
    clip_is_supported,
    fallback_clip_for,
)
from backend.services.animation_state_manager import (
    AnimationCommand,
    AnimationStateManager,
    animation_state_manager,
)
from backend.services.gesture_coordinator import (
    GestureCommand,
    GestureCoordinator,
    gesture_coordinator,
)


class TurnPhase(str, Enum):
    IDLE = "IDLE"
    LISTENING = "LISTENING"
    THINKING = "THINKING"
    PREPARING = "PREPARING"
    SPEAKING = "SPEAKING"
    INTERRUPTED = "INTERRUPTED"


class InteractionMode(str, Enum):
    IDLE = "idle"
    TEXT = "text"
    VOICE = "voice"


class MicPermissionState(str, Enum):
    UNKNOWN = "unknown"
    GRANTED = "granted"
    DENIED = "denied"
    MUTED = "muted"


EXPRESSION_PRESETS: Dict[str, Dict[str, float]] = {
    "neutral": {"Smile": 0.14, "Happy": 0.0, "Laughing": 0.0, "Thinking": 0.0, "BrowUp": 0.0, "BrowDown": 0.0, "Surprise": 0.0, "Sad": 0.0, "Frown": 0.0},
    "friendly_smile": {"Smile": 0.28, "Happy": 0.10, "BrowUp": 0.06, "Thinking": 0.0, "BrowDown": 0.0, "Surprise": 0.0},
    "warm_smile": {"Smile": 0.42, "Happy": 0.22, "BrowUp": 0.08, "Thinking": 0.0, "BrowDown": 0.0, "Surprise": 0.0},
    "celebrating": {"Smile": 0.48, "Happy": 0.40, "Laughing": 0.22, "BrowUp": 0.14, "Thinking": 0.0, "BrowDown": 0.0},
    "attentive_listening": {"Smile": 0.20, "BrowUp": 0.16, "Happy": 0.05, "Thinking": 0.0, "BrowDown": 0.0, "Surprise": 0.0},
    "thinking_brow": {"Smile": 0.0, "Happy": 0.0, "Thinking": 0.34, "BrowDown": 0.20, "BrowUp": 0.0, "Surprise": 0.0},
    "curious": {"Smile": 0.12, "BrowUp": 0.24, "Thinking": 0.18, "BrowDown": 0.0, "Surprise": 0.08},
    "surprised": {"Smile": 0.06, "Surprise": 0.34, "BrowUp": 0.32, "Thinking": 0.0, "BrowDown": 0.0},
    "concerned": {"Smile": 0.0, "Sad": 0.20, "BrowDown": 0.24, "Frown": 0.12, "Happy": 0.0},
    "reassuring_expression": {"Smile": 0.30, "Happy": 0.14, "BrowUp": 0.08, "Thinking": 0.0, "BrowDown": 0.0},
    "calm_attentive": {"Smile": 0.18, "BrowUp": 0.06, "Happy": 0.04, "Thinking": 0.0, "BrowDown": 0.0},
}


@dataclass
class ConversationContextState:
    conversation_id: str
    phase: TurnPhase = TurnPhase.IDLE
    user_speaking: bool = False
    user_finished_speaking: bool = True
    saki_listening: bool = False
    saki_thinking: bool = False
    saki_preparing_response: bool = False
    saki_speaking: bool = False
    user_interrupted: bool = False
    intent: str = "idle"
    emotion: str = "friendly"
    expression: str = "friendly_smile"
    gaze: str = "user"
    head_action: str = "none"
    camera_hint: str = "conversational"
    posture: str = "standing"
    interaction_target: Optional[str] = None
    interaction_mode: InteractionMode = InteractionMode.IDLE
    mic_permission_state: MicPermissionState = MicPermissionState.UNKNOWN
    current_animation: str = "ML_idle_relaxed"
    current_turn_id: Optional[str] = None
    turn_count: int = 0
    last_user_activity_at: float = field(default_factory=time.time)
    last_saki_speech_end_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)

    def is_busy(self) -> bool:
        return (
            self.user_speaking
            or self.saki_listening
            or self.saki_thinking
            or self.saki_preparing_response
            or self.saki_speaking
            or self.phase in (TurnPhase.LISTENING, TurnPhase.THINKING, TurnPhase.PREPARING, TurnPhase.SPEAKING)
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "conversation_id": self.conversation_id,
            "phase": self.phase.value,
            "user_speaking": self.user_speaking,
            "user_finished_speaking": self.user_finished_speaking,
            "saki_listening": self.saki_listening,
            "saki_thinking": self.saki_thinking,
            "saki_preparing_response": self.saki_preparing_response,
            "saki_speaking": self.saki_speaking,
            "user_interrupted": self.user_interrupted,
            "intent": self.intent,
            "emotion": self.emotion,
            "expression": self.expression,
            "gaze": self.gaze,
            "head_action": self.head_action,
            "camera_hint": self.camera_hint,
            "posture": self.posture,
            "interaction_target": self.interaction_target,
            "interaction_mode": self.interaction_mode.value,
            "mic_permission_state": self.mic_permission_state.value,
            "current_animation": self.current_animation,
            "current_turn_id": self.current_turn_id,
            "turn_count": self.turn_count,
            "last_user_activity_at": round(self.last_user_activity_at, 3),
            "last_saki_speech_end_at": round(self.last_saki_speech_end_at, 3),
            "updated_at": round(self.updated_at, 3),
        }


class ContextBehaviorEngine:
    """Authoritative deterministic planner separating cognition from 3D animation execution."""

    def __init__(
        self,
        state_manager: Optional[AnimationStateManager] = None,
        coordinator: Optional[GestureCoordinator] = None,
        prefer_motion_library: bool = True,
        prefer_saki_library: Optional[bool] = None,
    ) -> None:
        self._lock = threading.RLock()
        self._state_manager = state_manager or animation_state_manager
        self._coordinator = coordinator or gesture_coordinator
        self._prefer_motion_library = prefer_motion_library
        self._prefer_saki_library = (
            bool(getattr(settings, "use_saki_animation_library", False))
            if prefer_saki_library is None
            else bool(prefer_saki_library)
        )
        self._contexts: Dict[str, ConversationContextState] = {}
        self._on_behavior_broadcast: Optional[Callable[[str, Dict[str, Any]], None]] = None

        if self._state_manager is not None:
            sm = self._state_manager.get_state_machine()
            sm.set_prefer_motion_library(prefer_motion_library)
            sm.set_prefer_saki_library(self._prefer_saki_library)

    def get_prefer_saki_library(self) -> bool:
        with self._lock:
            return self._prefer_saki_library

    def set_prefer_saki_library(self, enabled: bool) -> None:
        with self._lock:
            self._prefer_saki_library = bool(enabled)
            if self._state_manager is not None:
                self._state_manager.get_state_machine().set_prefer_saki_library(self._prefer_saki_library)

    def set_broadcast_handler(self, handler: Optional[Callable[[str, Dict[str, Any]], None]]) -> None:
        with self._lock:
            self._on_behavior_broadcast = handler

    def get_context(self, conversation_id: str = "default-session") -> ConversationContextState:
        conv_id = conversation_id or "default-session"
        with self._lock:
            if conv_id not in self._contexts:
                default_idle = (
                    "SAKI_idle_breathing"
                    if self._prefer_saki_library
                    else ("ML_idle_relaxed" if self._prefer_motion_library else "LIB_idle")
                )
                self._contexts[conv_id] = ConversationContextState(
                    conversation_id=conv_id,
                    current_animation=default_idle,
                )
            return self._contexts[conv_id]

    def set_mic_permission(
        self,
        mic_state: str,
        conversation_id: str = "default-session",
    ) -> ConversationContextState:
        with self._lock:
            ctx = self.get_context(conversation_id)
            try:
                ctx.mic_permission_state = MicPermissionState(mic_state.lower())
            except ValueError:
                ctx.mic_permission_state = MicPermissionState.UNKNOWN
            ctx.updated_at = time.time()
            return ctx

    def _pick_lib_clip(self, saki_clip: str, ml_clip: str, lib_clip: str) -> str:
        if self._prefer_saki_library:
            return saki_clip
        return ml_clip if self._prefer_motion_library else lib_clip

    def resolve_expression(self, emotion: Optional[str], intent: Optional[str], query: str = "") -> tuple[str, Dict[str, float]]:
        emo = (emotion or "friendly").lower()
        it = (intent or "explain").lower()
        ql = (query or "").lower()

        if it in ("think", "complex_reasoning", "coding", "debugging") or emo in ("thoughtful", "focused"):
            key = "thinking_brow"
        elif emo == "celebrating" or any(w in ql for w in ("congrats", "awesome", "yay", "amazing")):
            key = "celebrating"
        elif emo == "surprised":
            key = "surprised"
        elif emo in ("reassuring", "overwhelmed"):
            key = "reassuring_expression"
        elif emo in ("frustrated", "sad", "empathetic", "concerned"):
            key = "concerned"
        elif emo == "curious":
            key = "curious"
        elif emo == "calm":
            key = "calm_attentive"
        elif it in ("listen", "encourage"):
            key = "attentive_listening"
        elif it in ("greet", "acknowledge"):
            key = "warm_smile"
        else:
            key = "friendly_smile"
        return key, dict(EXPRESSION_PRESETS.get(key, EXPRESSION_PRESETS["friendly_smile"]))

    def resolve_gaze(self, phase: TurnPhase, intent: Optional[str], emotion: Optional[str]) -> str:
        emo = (emotion or "").lower()
        if phase in (TurnPhase.THINKING, TurnPhase.PREPARING):
            return "thinking_away"
        if emo in ("sad", "overwhelmed"):
            return "downward_reflective"
        if emo == "curious" and phase == TurnPhase.IDLE:
            return "glance_left"
        return "user"

    def _emit_behavior(self, conv_id: str, extra: Dict[str, Any]) -> None:
        handler = self._on_behavior_broadcast
        if handler:
            try:
                handler(conv_id, extra)
            except Exception:
                pass

    def _dispatch_command(
        self,
        ctx: ConversationContextState,
        target_state: AnimationState,
        clip: str,
        priority: AnimationPriority,
        request_id: str,
        turn_id: Optional[str],
        intent: str,
        emotion: str,
        expr_name: str,
        blendshapes: Dict[str, float],
        gaze: str,
        head_action: str,
        force: bool = False,
    ) -> Optional[AnimationCommand]:
        if not clip_is_supported(clip):
            clip = "ML_idle_relaxed" if self._prefer_motion_library else "LIB_idle"

        cmd = self._state_manager.request_transition(
            target_state=target_state,
            intent=intent,
            emotion=emotion,
            priority=priority,
            request_id=request_id,
            conversation_id=ctx.conversation_id,
            turn_id=turn_id,
            blendshape_targets=blendshapes,
            expression=expr_name,
            clip=clip,
            force=force,
            gaze=gaze,
            head_action=head_action,
            camera_hint=ctx.camera_hint,
            phase=ctx.phase.value,
        )
        ctx.current_animation = cmd.animation_id if cmd else clip
        ctx.expression = expr_name
        ctx.gaze = gaze
        ctx.head_action = head_action
        ctx.updated_at = time.time()

        self._emit_behavior(
            ctx.conversation_id,
            {
                "conversation_id": ctx.conversation_id,
                "turn_id": turn_id,
                "state": target_state.value,
                "phase": ctx.phase.value,
                "clip": ctx.current_animation,
                "animation_id": ctx.current_animation,
                "fallback_clip": fallback_clip_for(ctx.current_animation),
                "loop": clip_behaviour(ctx.current_animation)[0],
                "blend_time": clip_behaviour(ctx.current_animation)[1],
                "blendshape_targets": blendshapes,
                "expression": expr_name,
                "gaze": gaze,
                "head_action": head_action,
                "camera_hint": ctx.camera_hint,
                "posture": ctx.posture,
                "interaction_target": ctx.interaction_target,
                "priority": priority.value,
            },
        )
        return cmd

    def resolve_environment_interaction(self, query: str) -> Optional[str]:
        q = (query or "").lower().strip()
        if not q:
            return None
        if any(
            w in q
            for w in (
                "sit down",
                "take a seat",
                "sit in chair",
                "sit in the chair",
                "sit on the chair",
                "go sit",
                "go and sit",
                "be seated",
                "have a seat",
                "కూర్చో",
                "కుర్చీలో కూర్చో",
                "ಕುಳಿತುಕೊ",
                "ಕುರ್ಚಿಯಲ್ಲಿ ಕುಳಿತುಕೊ",
            )
        ):
            return "sit_chair"
        if any(
            w in q
            for w in (
                "stand up",
                "get up",
                "please stand",
                "on your feet",
                "leave the chair",
                "నిలబడు",
                "లే",
                "ಎದ್ದೇಳು",
                "ನಿಂತುಕೊ",
            )
        ):
            return "stand_up"
        return None

    def trigger_environment_interaction(
        self,
        interaction: str,
        conversation_id: str = "default-session",
        query: str = "",
        turn_id: Optional[str] = None,
    ) -> Optional[AnimationCommand]:
        kind = (interaction or "").lower().strip()
        req_id = f"env_{kind}_{int(time.time() * 1000)}"
        with self._lock:
            ctx = self.get_context(conversation_id)
            if kind in ("sit", "sit_chair", "sit_down", "chair"):
                ctx.posture = "seated"
                ctx.interaction_target = "chair"
                ctx.intent = "sit_down"
                ctx.camera_hint = "full_body"
                clip = self._pick_lib_clip("SAKI_sit_down", "ML_sit_enter", "LIB_sitting_down")
                expr_name, blendshapes = self.resolve_expression("friendly", "explain", query)
                return self._dispatch_command(
                    ctx=ctx,
                    target_state=AnimationState.SITTING,
                    clip=clip,
                    priority=AnimationPriority.HIGH,
                    request_id=req_id,
                    turn_id=turn_id,
                    intent="sit_down",
                    emotion="friendly",
                    expr_name=expr_name,
                    blendshapes=blendshapes,
                    gaze="user",
                    head_action="gentle_nod",
                    force=True,
                )
            else:
                ctx.posture = "standing"
                ctx.interaction_target = None
                ctx.intent = "stand_up"
                ctx.camera_hint = "conversational"
                clip = self._pick_lib_clip("SAKI_stand_up", "ML_stand_exit", "LIB_standing_up")
                expr_name, blendshapes = self.resolve_expression("friendly", "explain", query)
                return self._dispatch_command(
                    ctx=ctx,
                    target_state=AnimationState.STANDING,
                    clip=clip,
                    priority=AnimationPriority.HIGH,
                    request_id=req_id,
                    turn_id=turn_id,
                    intent="stand_up",
                    emotion="friendly",
                    expr_name=expr_name,
                    blendshapes=blendshapes,
                    gaze="user",
                    head_action="gentle_nod",
                    force=True,
                )

    def on_user_listening(
        self,
        conversation_id: str = "default-session",
        interaction_mode: str = "voice",
        mic_state: str = "granted",
        request_id: Optional[str] = None,
    ) -> Optional[AnimationCommand]:
        req_id = request_id or f"listen_{int(time.time() * 1000)}"
        with self._lock:
            ctx = self.get_context(conversation_id)
            now = time.time()
            ctx.phase = TurnPhase.LISTENING
            ctx.user_speaking = True
            ctx.user_finished_speaking = False
            ctx.saki_listening = True
            ctx.saki_thinking = False
            ctx.saki_preparing_response = False
            ctx.saki_speaking = False
            ctx.user_interrupted = False
            ctx.interaction_mode = InteractionMode(interaction_mode.lower()) if interaction_mode.lower() in ("text", "voice", "idle") else InteractionMode.VOICE
            self.set_mic_permission(mic_state, conversation_id)
            ctx.intent = "listen"
            ctx.last_user_activity_at = now
            ctx.camera_hint = "conversational"

            expr_name, blendshapes = self.resolve_expression("friendly", "listen")
            if ctx.posture == "seated":
                clip = self._pick_lib_clip("SAKI_sit_idle", "ML_sit_idle", "LIB_sitting_idle")
            else:
                clip = self._pick_lib_clip("SAKI_listening_posture", "ML_gentle_nod", "LIB_listening_nod")
            return self._dispatch_command(
                ctx=ctx,
                target_state=AnimationState.LISTENING,
                clip=clip,
                priority=AnimationPriority.HIGH,
                request_id=req_id,
                turn_id=ctx.current_turn_id,
                intent="listen",
                emotion="friendly",
                expr_name=expr_name,
                blendshapes=blendshapes,
                gaze="user",
                head_action="gentle_nod",
                force=True,
            )

    def on_thinking_started(
        self,
        conversation_id: str = "default-session",
        turn_id: Optional[str] = None,
        query: str = "",
        intent: str = "think",
        emotion: str = "thoughtful",
        interaction_mode: str = "text",
    ) -> Optional[AnimationCommand]:
        req_id = turn_id or f"think_{int(time.time() * 1000)}"
        with self._lock:
            ctx = self.get_context(conversation_id)
            now = time.time()
            ctx.phase = TurnPhase.THINKING
            ctx.user_speaking = False
            ctx.user_finished_speaking = True
            ctx.saki_listening = False
            ctx.saki_thinking = True
            ctx.saki_preparing_response = True
            ctx.saki_speaking = False
            ctx.user_interrupted = False
            ctx.current_turn_id = turn_id
            ctx.turn_count += 1
            ctx.last_user_activity_at = now
            ctx.interaction_mode = InteractionMode(interaction_mode.lower()) if interaction_mode.lower() in ("text", "voice", "idle") else InteractionMode.TEXT
            ctx.intent = intent
            ctx.emotion = emotion

            expr_name, blendshapes = self.resolve_expression(emotion, "think", query)
            gaze = self.resolve_gaze(TurnPhase.THINKING, intent, emotion)
            if ctx.posture == "seated":
                selected_clip = self._pick_lib_clip("SAKI_sit_idle", "ML_sit_idle", "LIB_sitting_idle")
            else:
                if self._prefer_saki_library:
                    gesture = self._coordinator.select_saki_gesture(
                        intent="think",
                        emotion=emotion,
                        query=query,
                        priority=AnimationPriority.NORMAL,
                        request_id=req_id,
                        conversation_id=conversation_id,
                        turn_id=turn_id,
                    )
                elif self._prefer_motion_library:
                    gesture = self._coordinator.select_motion_gesture(
                        intent="think",
                        emotion=emotion,
                        query=query,
                        priority=AnimationPriority.NORMAL,
                        request_id=req_id,
                        conversation_id=conversation_id,
                        turn_id=turn_id,
                    )
                else:
                    gesture = self._coordinator.select_gesture(
                        intent="think",
                        emotion=emotion,
                        query=query,
                        priority=AnimationPriority.NORMAL,
                        request_id=req_id,
                        conversation_id=conversation_id,
                        turn_id=turn_id,
                    )
                selected_clip = gesture.clip
            return self._dispatch_command(
                ctx=ctx,
                target_state=AnimationState.THINKING,
                clip=selected_clip,
                priority=AnimationPriority.NORMAL,
                request_id=req_id,
                turn_id=turn_id,
                intent="think",
                emotion=emotion,
                expr_name=expr_name,
                blendshapes=blendshapes,
                gaze=gaze,
                head_action="curious_tilt",
                force=True,
            )

    def on_speech_started(
        self,
        conversation_id: str = "default-session",
        turn_id: Optional[str] = None,
        query: str = "",
        intent: str = "explain",
        emotion: str = "friendly",
        request_id: Optional[str] = None,
        clip_override: Optional[str] = None,
    ) -> Optional[AnimationCommand]:
        req_id = request_id or f"speak_{turn_id or int(time.time() * 1000)}"
        with self._lock:
            ctx = self.get_context(conversation_id)
            ctx.phase = TurnPhase.SPEAKING
            ctx.user_speaking = False
            ctx.user_finished_speaking = True
            ctx.saki_listening = False
            ctx.saki_thinking = False
            ctx.saki_preparing_response = False
            ctx.saki_speaking = True
            ctx.user_interrupted = False
            ctx.current_turn_id = turn_id
            ctx.intent = intent
            ctx.emotion = emotion

            expr_name, blendshapes = self.resolve_expression(emotion, intent, query)
            gaze = self.resolve_gaze(TurnPhase.SPEAKING, intent, emotion)
            interaction = self.resolve_environment_interaction(query)
            if interaction:
                return self.trigger_environment_interaction(
                    interaction=interaction,
                    conversation_id=conversation_id,
                    query=query,
                    turn_id=turn_id,
                )

            if ctx.posture == "seated":
                speak_clip = self._pick_lib_clip("SAKI_sit_idle", "ML_sit_talking", "LIB_sitting_idle")
            elif clip_override and clip_is_supported(clip_override):
                speak_clip = clip_override
            else:
                if self._prefer_saki_library:
                    gesture = self._coordinator.select_saki_gesture(
                        intent=intent,
                        emotion=emotion,
                        query=query,
                        priority=AnimationPriority.NORMAL,
                        request_id=req_id,
                        conversation_id=conversation_id,
                        turn_id=turn_id,
                    )
                elif self._prefer_motion_library:
                    gesture = self._coordinator.select_motion_gesture(
                        intent=intent,
                        emotion=emotion,
                        query=query,
                        priority=AnimationPriority.NORMAL,
                        request_id=req_id,
                        conversation_id=conversation_id,
                        turn_id=turn_id,
                    )
                else:
                    gesture = self._coordinator.select_gesture(
                        intent=intent,
                        emotion=emotion,
                        query=query,
                        priority=AnimationPriority.NORMAL,
                        request_id=req_id,
                        conversation_id=conversation_id,
                        turn_id=turn_id,
                    )
                speak_clip = gesture.clip
            target_state = (
                AnimationState.GREETING
                if intent in ("greet", "namaste")
                else AnimationState.CELEBRATING
                if emotion == "celebrating"
                else AnimationState.SPEAKING
            )
            return self._dispatch_command(
                ctx=ctx,
                target_state=target_state,
                clip=speak_clip,
                priority=AnimationPriority.HIGH if intent in ("greet", "namaste") else AnimationPriority.NORMAL,
                request_id=req_id,
                turn_id=turn_id,
                intent=intent,
                emotion=emotion,
                expr_name=expr_name,
                blendshapes=blendshapes,
                gaze=gaze,
                head_action="gentle_nod",
                force=True,
            )

    def on_turn_completed(
        self,
        conversation_id: str = "default-session",
        turn_id: Optional[str] = None,
    ) -> Optional[AnimationCommand]:
        req_id = f"idle_{turn_id or int(time.time() * 1000)}"
        with self._lock:
            ctx = self.get_context(conversation_id)
            now = time.time()
            ctx.phase = TurnPhase.IDLE
            ctx.user_speaking = False
            ctx.user_finished_speaking = True
            ctx.saki_listening = False
            ctx.saki_thinking = False
            ctx.saki_preparing_response = False
            ctx.saki_speaking = False
            ctx.intent = "idle"
            ctx.last_saki_speech_end_at = now

            expr_name, blendshapes = self.resolve_expression("friendly", "idle")
            clip = (
                self._pick_lib_clip("SAKI_sit_idle", "ML_sit_idle", "LIB_sitting_idle")
                if ctx.posture == "seated"
                else self._pick_lib_clip("SAKI_idle_breathing", "ML_idle_relaxed", "LIB_idle")
            )
            return self._dispatch_command(
                ctx=ctx,
                target_state=AnimationState.IDLE,
                clip=clip,
                priority=AnimationPriority.NORMAL,
                request_id=req_id,
                turn_id=turn_id,
                intent="idle",
                emotion="friendly",
                expr_name=expr_name,
                blendshapes=blendshapes,
                gaze="user",
                head_action="none",
                force=True,
            )

    def on_interrupted(
        self,
        conversation_id: str = "default-session",
        turn_id: Optional[str] = None,
        reason: str = "user_barge_in",
    ) -> Optional[AnimationCommand]:
        req_id = f"intr_{int(time.time() * 1000)}"
        with self._lock:
            ctx = self.get_context(conversation_id)
            now = time.time()
            ctx.phase = TurnPhase.INTERRUPTED
            ctx.user_interrupted = True
            ctx.user_speaking = True
            ctx.saki_speaking = False
            ctx.saki_thinking = False
            ctx.saki_preparing_response = False
            ctx.saki_listening = True
            ctx.last_user_activity_at = now
            ctx.last_saki_speech_end_at = now

            expr_name, blendshapes = self.resolve_expression("surprised", "listen")
            if ctx.posture == "seated":
                clip = self._pick_lib_clip("SAKI_sit_idle", "ML_sit_idle", "LIB_sitting_idle")
            else:
                clip = self._pick_lib_clip("SAKI_gentle_nod", "ML_gentle_nod", "LIB_listening_nod")
            return self._dispatch_command(
                ctx=ctx,
                target_state=AnimationState.LISTENING,
                clip=clip,
                priority=AnimationPriority.INTERRUPT,
                request_id=req_id,
                turn_id=turn_id,
                intent="listen",
                emotion="surprised",
                expr_name=expr_name,
                blendshapes=blendshapes,
                gaze="user",
                head_action="gentle_nod",
                force=True,
            )


context_behavior_engine = ContextBehaviorEngine()
