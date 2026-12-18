"""
SAKI Phase 5.1 — Animation State Machine
========================================
Pure, deterministic animation state machine with no dependency on a particular
LLM provider, the frontend, or any audio subsystem.

Responsibilities:
  * Define valid animation states.
  * Define allowed state transitions (deterministic transition matrix).
  * Map emotional states and user interaction intents to animation states.
  * Resolve each animation state to a verified canonical GLB clip.
  * Enforce priority-based preemption and prevent conflicting transitions.
  * Avoid re-triggering the same animation unnecessarily.
  * Provide sensible fallback behaviour (always falls back to IDLE).

The state machine is intentionally free of side effects: it never plays an
animation, never touches bones, and never talks to the frontend. It only
computes whether a transition is allowed and which animation clip should
result. The :class:`AnimationStateManager` owns execution and side effects.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, Optional, Set, Tuple

from backend.core.config import settings


def is_saki_candidate_enabled() -> bool:
    """Central runtime check matching backend.core.config.settings."""
    return bool(getattr(settings, "use_saki_animation_library", False))


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class AnimationState(str, Enum):
    """Authoritative animation states for the Saki avatar.

    These are conversation/behaviour states, not raw bone instructions. The
    LLM / behaviour planner never addresses bones directly; it requests one of
    these states and the state machine resolves a verified GLB clip.
    """

    IDLE = "IDLE"
    SPEAKING = "SPEAKING"
    LISTENING = "LISTENING"
    THINKING = "THINKING"
    GREETING = "GREETING"
    CELEBRATING = "CELEBRATING"
    FRUSTRATED = "FRUSTRATED"
    SURPRISED = "SURPRISED"
    EMOTIONAL = "EMOTIONAL"
    SITTING = "SITTING"
    STANDING = "STANDING"
    WALKING = "WALKING"
    TURNING = "TURNING"


class AnimationPriority(str, Enum):
    """Preemption priority. Higher values preempt lower values."""

    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    INTERRUPT = "interrupt"


# Priority ordering used for preemption decisions.
_PRIORITY_RANK: Dict[AnimationPriority, int] = {
    AnimationPriority.LOW: 0,
    AnimationPriority.NORMAL: 1,
    AnimationPriority.HIGH: 2,
    AnimationPriority.INTERRUPT: 3,
}


# ---------------------------------------------------------------------------
# Verified canonical animation clip mapping
# ---------------------------------------------------------------------------
#
# Every clip below was verified present in the production GLB
# (frontend/public/models/saki_avatar.glb and data/assets/saki_avatar.glb).
# See working/phase5/reports/PHASE5_ANIMATION_MAPPING.md for the full audit.
#
# Format: clip_id -> (loop, default_transition_duration_seconds)
#   loop        : whether the clip should loop (True) or play once (False).
#   transition_duration : cross-fade / blend time used when entering the clip.

CLIP_BEHAVIOUR: Dict[str, Tuple[bool, float]] = {
    # Idle / breathing
    "LIB_idle": (True, 0.40),
    "LIB_idle_shift": (False, 0.60),
    # Greetings
    "LIB_greeting_wave": (False, 0.40),
    "LIB_greeting_namaste": (False, 0.40),
    "LIB_namaste_hold": (True, 0.30),
    # Speaking / communication
    "LIB_communication_explain": (True, 0.35),
    "LIB_communication_point": (False, 0.30),
    "LIB_communication_thumbsup": (False, 0.35),
    # Thinking / listening
    "LIB_thinking": (True, 0.35),
    "LIB_listening_nod": (True, 0.35),
    # Locomotion
    "LIB_walk": (True, 0.45),
    "LIB_turning": (False, 0.40),
    "LIB_stop": (False, 0.35),
    # Posture changes
    "LIB_sitting_down": (False, 0.50),
    "LIB_sitting_idle": (True, 0.35),
    "LIB_standing_up": (False, 0.50),
    # Manipulation
    "LIB_reach": (False, 0.35),
    "LIB_pickup_place": (False, 0.40),
}

# Canonical animation id set (18 identifiers from frontend/src/components/avatar/types.ts)
CANONICAL_ANIMATION_IDS: frozenset[str] = frozenset({
    "LIB_idle",
    "LIB_idle_shift",
    "LIB_greeting_namaste",
    "LIB_namaste_hold",
    "LIB_greeting_wave",
    "LIB_communication_explain",
    "LIB_communication_point",
    "LIB_communication_thumbsup",
    "LIB_thinking",
    "LIB_listening_nod",
    "LIB_walk",
    "LIB_turning",
    "LIB_sitting_down",
    "LIB_sitting_idle",
    "LIB_standing_up",
    "LIB_reach",
    "LIB_pickup_place",
    "LIB_stop",
})

# Phase 5B/5C verified human motion-library clips (Part 2 quality register).
# NOTE: ML_turn_around and ML_walk_natural are intentionally excluded (rejected).
PHASE5C_MOTION_LIBRARY_CLIPS: frozenset[str] = frozenset({
    "ML_idle_relaxed",
    "ML_idle_weight_shift",
    "ML_gentle_nod",
    "ML_acknowledgement",
    "ML_explain_hands",
    "ML_open_palm_conversation",
    "ML_chatting_expressive",
    "ML_emphasis_point",
    "ML_thinking_look",
    "ML_head_turn",
    "ML_standing_transition",
    "ML_sit_enter",
    "ML_sit_idle",
    "ML_sit_talking",
    "ML_stand_exit",
    "ML_walk_formal",
})

# Phase 8 candidate SAKI_* animation library (all 25 verified Blender expansion clips).
SAKI_ANIMATION_CLIPS: frozenset[str] = frozenset({
    # Idles (5)
    "SAKI_idle_breathing",
    "SAKI_idle_weight_shift",
    "SAKI_posture_adjust",
    "SAKI_subtle_head_look",
    "SAKI_relaxed_hands",
    # Conversation (7)
    "SAKI_explain_hands",
    "SAKI_open_palm",
    "SAKI_gentle_nod",
    "SAKI_agreement_nod",
    "SAKI_thinking",
    "SAKI_emphasis_subtle",
    "SAKI_listening_posture",
    # Emotional (5)
    "SAKI_concerned",
    "SAKI_reassuring",
    "SAKI_thoughtful",
    "SAKI_surprised",
    "SAKI_calm_attentive",
    # Interaction & Locomotion (8)
    "SAKI_greeting_wave",
    "SAKI_greeting_namaste",
    "SAKI_sit_down",
    "SAKI_sit_idle",
    "SAKI_stand_up",
    "SAKI_turning",
    "SAKI_walk",
    "SAKI_walk_stop",
})

REJECTED_MOTION_CLIPS: frozenset[str] = frozenset({
    "ML_turn_around",
    "ML_walk_natural",
})

ALL_SUPPORTED_ANIMATION_IDS: frozenset[str] = (
    CANONICAL_ANIMATION_IDS | PHASE5C_MOTION_LIBRARY_CLIPS | SAKI_ANIMATION_CLIPS
)

CLIP_BEHAVIOUR.update({
    "ML_idle_relaxed": (True, 0.45),
    "ML_idle_weight_shift": (True, 0.50),
    "ML_gentle_nod": (True, 0.35),
    "ML_acknowledgement": (False, 0.38),
    "ML_explain_hands": (False, 0.38),
    "ML_open_palm_conversation": (False, 0.40),
    "ML_chatting_expressive": (False, 0.45),
    "ML_emphasis_point": (False, 0.35),
    "ML_thinking_look": (False, 0.40),
    "ML_head_turn": (False, 0.42),
    "ML_standing_transition": (False, 0.45),
    "ML_sit_enter": (False, 0.45),
    "ML_sit_idle": (True, 0.40),
    "ML_sit_talking": (True, 0.35),
    "ML_stand_exit": (False, 0.45),
    "ML_walk_formal": (True, 0.32),
    # Phase 8 candidate SAKI_* clip behaviors: (loop, default_transition_duration)
    "SAKI_idle_breathing": (True, 0.45),
    "SAKI_idle_weight_shift": (True, 0.55),
    "SAKI_posture_adjust": (False, 0.50),
    "SAKI_subtle_head_look": (False, 0.45),
    "SAKI_relaxed_hands": (True, 0.45),
    "SAKI_explain_hands": (False, 0.36),
    "SAKI_open_palm": (False, 0.36),
    "SAKI_gentle_nod": (False, 0.28),
    "SAKI_agreement_nod": (False, 0.32),
    "SAKI_thinking": (True, 0.40),
    "SAKI_emphasis_subtle": (False, 0.35),
    "SAKI_listening_posture": (True, 0.35),
    "SAKI_concerned": (False, 0.36),
    "SAKI_reassuring": (False, 0.36),
    "SAKI_thoughtful": (True, 0.42),
    "SAKI_surprised": (False, 0.25),
    "SAKI_calm_attentive": (True, 0.45),
    "SAKI_greeting_wave": (False, 0.35),
    "SAKI_greeting_namaste": (False, 0.38),
    "SAKI_sit_down": (False, 0.40),
    "SAKI_sit_idle": (True, 0.40),
    "SAKI_stand_up": (False, 0.40),
    "SAKI_turning": (False, 0.35),
    "SAKI_walk": (True, 0.28),
    "SAKI_walk_stop": (False, 0.32),
})

ML_TO_CANONICAL_FALLBACK: Dict[str, str] = {
    "ML_idle_relaxed": "LIB_idle",
    "ML_idle_weight_shift": "LIB_idle_shift",
    "ML_gentle_nod": "LIB_listening_nod",
    "ML_acknowledgement": "LIB_communication_thumbsup",
    "ML_explain_hands": "LIB_communication_explain",
    "ML_open_palm_conversation": "LIB_communication_explain",
    "ML_chatting_expressive": "LIB_communication_explain",
    "ML_emphasis_point": "LIB_communication_point",
    "ML_thinking_look": "LIB_thinking",
    "ML_head_turn": "LIB_idle_shift",
    "ML_standing_transition": "LIB_idle_shift",
    "ML_sit_enter": "LIB_sitting_down",
    "ML_sit_idle": "LIB_sitting_idle",
    "ML_sit_talking": "LIB_sitting_idle",
    "ML_stand_exit": "LIB_standing_up",
    "ML_walk_formal": "LIB_walk",
}

CANONICAL_TO_ML_PREFERRED: Dict[str, str] = {
    "LIB_idle": "ML_idle_relaxed",
    "LIB_idle_shift": "ML_idle_weight_shift",
    "LIB_listening_nod": "ML_gentle_nod",
    "LIB_communication_explain": "ML_open_palm_conversation",
    "LIB_communication_point": "ML_emphasis_point",
    "LIB_communication_thumbsup": "ML_acknowledgement",
    "LIB_thinking": "ML_thinking_look",
    "LIB_sitting_down": "ML_sit_enter",
    "LIB_sitting_idle": "ML_sit_idle",
    "LIB_standing_up": "ML_stand_exit",
    "LIB_walk": "ML_walk_formal",
}

STATE_MOTION_LIBRARY_POOL: Dict[AnimationState, Tuple[str, ...]] = {
    AnimationState.IDLE: ("ML_idle_relaxed", "ML_idle_weight_shift", "ML_standing_transition"),
    AnimationState.SPEAKING: (
        "ML_open_palm_conversation",
        "ML_explain_hands",
        "ML_chatting_expressive",
        "ML_emphasis_point",
        "ML_acknowledgement",
    ),
    AnimationState.LISTENING: ("ML_gentle_nod", "ML_idle_relaxed"),
    AnimationState.THINKING: ("ML_thinking_look", "ML_head_turn"),
    AnimationState.GREETING: ("ML_acknowledgement", "ML_open_palm_conversation", "LIB_greeting_wave"),
    AnimationState.CELEBRATING: ("ML_acknowledgement", "ML_chatting_expressive", "LIB_communication_thumbsup"),
    AnimationState.FRUSTRATED: ("ML_thinking_look", "ML_idle_weight_shift"),
    AnimationState.SURPRISED: ("ML_head_turn", "ML_acknowledgement"),
    AnimationState.EMOTIONAL: ("ML_gentle_nod", "ML_idle_relaxed"),
    AnimationState.SITTING: ("ML_sit_enter", "ML_sit_idle", "ML_sit_talking"),
    AnimationState.STANDING: ("ML_stand_exit", "ML_standing_transition", "ML_idle_relaxed"),
    AnimationState.WALKING: ("ML_walk_formal", "LIB_walk"),
}

# Default clip resolved for each animation state when no intent-specific
# override applies. Format: state -> (clip_id, loop, transition_duration).
STATE_DEFAULT_CLIP: Dict[AnimationState, Tuple[str, bool, float]] = {
    AnimationState.IDLE: ("LIB_idle", True, 0.40),
    AnimationState.SPEAKING: ("LIB_communication_explain", True, 0.35),
    AnimationState.LISTENING: ("LIB_listening_nod", True, 0.35),
    AnimationState.THINKING: ("LIB_thinking", True, 0.35),
    AnimationState.GREETING: ("LIB_greeting_wave", False, 0.40),
    AnimationState.CELEBRATING: ("LIB_communication_thumbsup", False, 0.35),
    AnimationState.FRUSTRATED: ("LIB_idle", True, 0.40),
    AnimationState.SURPRISED: ("LIB_idle", True, 0.40),
    AnimationState.EMOTIONAL: ("LIB_idle", True, 0.40),
    AnimationState.SITTING: ("LIB_sitting_idle", True, 0.35),
    AnimationState.STANDING: ("LIB_idle", True, 0.40),
    AnimationState.WALKING: ("LIB_walk", True, 0.45),
    AnimationState.TURNING: ("LIB_turning", False, 0.40),
}

# Intent / gesture -> specific clip override. These mirror the clip names
# resolved by backend/services/behavior_planner.py (ANIMATION_CLIP_REGISTRY)
# so the state manager stays consistent with the existing behavior planner.
# All are verified canonical clips.
INTENT_CLIP_OVERRIDE: Dict[str, str] = {
    # Greetings / reverence
    "greet": "LIB_greeting_wave",
    "namaste": "LIB_namaste_hold",
    "namaste_approach": "LIB_greeting_namaste",
    "brief_wave": "LIB_greeting_wave",
    "wave": "LIB_greeting_wave",
    # Explaining & communication
    "explain": "LIB_communication_explain",
    "open_palm_explain": "LIB_communication_explain",
    "point": "LIB_communication_point",
    "point_forward": "LIB_communication_point",
    "thumbs_up": "LIB_communication_thumbsup",
    # Thinking / listening
    "thinking": "LIB_thinking",
    "thinking_pose": "LIB_thinking",
    "listen": "LIB_listening_nod",
    "attentive_listening": "LIB_listening_nod",
    # Idle / posture
    "idle": "LIB_idle",
    "neutral_standing": "LIB_idle",
    "weight_shift_left": "LIB_idle_shift",
    "weight_shift_right": "LIB_idle_shift",
    # Seated postures & transitions
    "sit_down": "LIB_sitting_down",
    "sitting_down": "LIB_sitting_down",
    "sitting_idle": "LIB_sitting_idle",
    "seated_rest": "LIB_sitting_idle",
    "stand_up": "LIB_standing_up",
    "standing_up": "LIB_standing_up",
    # Manipulation & object interaction
    "reach": "LIB_reach",
    "pickup_place": "LIB_pickup_place",
    # Locomotion & deceleration
    "walk": "LIB_walk",
    "locomotion": "LIB_walk",
    "turn": "LIB_turning",
    "turning": "LIB_turning",
    "stop": "LIB_stop",
    "walk_to_stop": "LIB_stop",
}

# Clips that play once (non-looping). Used to derive loop behaviour when a
# clip is not explicitly listed in CLIP_BEHAVIOUR.
_NON_LOOPING_CLIPS = {
    "LIB_idle_shift", "LIB_greeting_wave", "LIB_greeting_namaste",
    "LIB_communication_point", "LIB_communication_thumbsup",
    "LIB_turning", "LIB_stop", "LIB_sitting_down", "LIB_standing_up",
    "LIB_reach", "LIB_pickup_place",
    "SAKI_posture_adjust", "SAKI_subtle_head_look", "SAKI_explain_hands",
    "SAKI_open_palm", "SAKI_gentle_nod", "SAKI_agreement_nod",
    "SAKI_emphasis_subtle", "SAKI_concerned", "SAKI_reassuring",
    "SAKI_surprised", "SAKI_greeting_wave", "SAKI_greeting_namaste",
    "SAKI_sit_down", "SAKI_stand_up", "SAKI_turning", "SAKI_walk_stop",
}

SAKI_TO_CANONICAL_FALLBACK: Dict[str, str] = {
    "SAKI_idle_breathing": "LIB_idle",
    "SAKI_idle_weight_shift": "LIB_idle_shift",
    "SAKI_posture_adjust": "LIB_idle_shift",
    "SAKI_subtle_head_look": "LIB_idle_shift",
    "SAKI_relaxed_hands": "LIB_idle",
    "SAKI_explain_hands": "LIB_communication_explain",
    "SAKI_open_palm": "LIB_communication_explain",
    "SAKI_gentle_nod": "LIB_listening_nod",
    "SAKI_agreement_nod": "LIB_communication_thumbsup",
    "SAKI_thinking": "LIB_thinking",
    "SAKI_emphasis_subtle": "LIB_communication_point",
    "SAKI_listening_posture": "LIB_listening_nod",
    "SAKI_concerned": "LIB_idle",
    "SAKI_reassuring": "LIB_communication_explain",
    "SAKI_thoughtful": "LIB_thinking",
    "SAKI_surprised": "LIB_idle_shift",
    "SAKI_calm_attentive": "LIB_idle",
    "SAKI_greeting_wave": "LIB_greeting_wave",
    "SAKI_greeting_namaste": "LIB_greeting_namaste",
    "SAKI_sit_down": "LIB_sitting_down",
    "SAKI_sit_idle": "LIB_sitting_idle",
    "SAKI_stand_up": "LIB_standing_up",
    "SAKI_turning": "LIB_turning",
    "SAKI_walk": "LIB_walk",
    "SAKI_walk_stop": "LIB_stop",
}

CANONICAL_TO_SAKI_PREFERRED: Dict[str, str] = {
    "LIB_idle": "SAKI_idle_breathing",
    "LIB_idle_shift": "SAKI_idle_weight_shift",
    "LIB_listening_nod": "SAKI_listening_posture",
    "LIB_communication_explain": "SAKI_open_palm",
    "LIB_communication_point": "SAKI_emphasis_subtle",
    "LIB_communication_thumbsup": "SAKI_agreement_nod",
    "LIB_thinking": "SAKI_thinking",
    "LIB_greeting_wave": "SAKI_greeting_wave",
    "LIB_greeting_namaste": "SAKI_greeting_namaste",
    "LIB_namaste_hold": "SAKI_greeting_namaste",
    "LIB_sitting_down": "SAKI_sit_down",
    "LIB_sitting_idle": "SAKI_sit_idle",
    "LIB_standing_up": "SAKI_stand_up",
    "LIB_turning": "SAKI_turning",
    "LIB_walk": "SAKI_walk",
    "LIB_stop": "SAKI_walk_stop",
    "ML_idle_relaxed": "SAKI_idle_breathing",
    "ML_idle_weight_shift": "SAKI_idle_weight_shift",
    "ML_gentle_nod": "SAKI_gentle_nod",
    "ML_acknowledgement": "SAKI_agreement_nod",
    "ML_explain_hands": "SAKI_explain_hands",
    "ML_open_palm_conversation": "SAKI_open_palm",
    "ML_chatting_expressive": "SAKI_explain_hands",
    "ML_emphasis_point": "SAKI_emphasis_subtle",
    "ML_thinking_look": "SAKI_thinking",
    "ML_head_turn": "SAKI_subtle_head_look",
    "ML_standing_transition": "SAKI_posture_adjust",
    "ML_sit_enter": "SAKI_sit_down",
    "ML_sit_idle": "SAKI_sit_idle",
    "ML_sit_talking": "SAKI_sit_idle",
    "ML_stand_exit": "SAKI_stand_up",
    "ML_walk_formal": "SAKI_walk",
}

STATE_SAKI_DEFAULT_CLIP: Dict[AnimationState, str] = {
    AnimationState.IDLE: "SAKI_idle_breathing",
    AnimationState.LISTENING: "SAKI_listening_posture",
    AnimationState.THINKING: "SAKI_thinking",
    AnimationState.SPEAKING: "SAKI_open_palm",
    AnimationState.GREETING: "SAKI_greeting_wave",
    AnimationState.CELEBRATING: "SAKI_agreement_nod",
    AnimationState.EMOTIONAL: "SAKI_reassuring",
    AnimationState.FRUSTRATED: "SAKI_concerned",
    AnimationState.SURPRISED: "SAKI_surprised",
    AnimationState.SITTING: "SAKI_sit_idle",
    AnimationState.STANDING: "SAKI_idle_breathing",
    AnimationState.WALKING: "SAKI_walk",
    AnimationState.TURNING: "SAKI_turning",
}

STATE_SAKI_LIBRARY_POOL: Dict[AnimationState, Tuple[str, ...]] = {
    AnimationState.IDLE: (
        "SAKI_idle_breathing",
        "SAKI_idle_weight_shift",
        "SAKI_relaxed_hands",
        "SAKI_posture_adjust",
        "SAKI_calm_attentive",
    ),
    AnimationState.LISTENING: ("SAKI_listening_posture", "SAKI_gentle_nod", "SAKI_calm_attentive"),
    AnimationState.THINKING: ("SAKI_thinking", "SAKI_thoughtful", "SAKI_subtle_head_look"),
    AnimationState.SPEAKING: ("SAKI_open_palm", "SAKI_explain_hands", "SAKI_agreement_nod", "SAKI_emphasis_subtle"),
    AnimationState.GREETING: ("SAKI_greeting_wave", "SAKI_greeting_namaste"),
    AnimationState.CELEBRATING: ("SAKI_agreement_nod", "SAKI_reassuring"),
    AnimationState.EMOTIONAL: ("SAKI_reassuring", "SAKI_concerned", "SAKI_thoughtful", "SAKI_calm_attentive"),
    AnimationState.FRUSTRATED: ("SAKI_concerned", "SAKI_calm_attentive"),
    AnimationState.SURPRISED: ("SAKI_surprised",),
    AnimationState.SITTING: ("SAKI_sit_idle", "SAKI_sit_down"),
    AnimationState.STANDING: ("SAKI_idle_breathing", "SAKI_stand_up"),
    AnimationState.WALKING: ("SAKI_walk", "SAKI_walk_stop"),
    AnimationState.TURNING: ("SAKI_turning",),
}

INTENT_SAKI_CLIP_OVERRIDE: Dict[str, str] = {
    "greet": "SAKI_greeting_wave",
    "wave": "SAKI_greeting_wave",
    "brief_wave": "SAKI_greeting_wave",
    "namaste": "SAKI_greeting_namaste",
    "namaste_approach": "SAKI_greeting_namaste",
    "explain": "SAKI_explain_hands",
    "open_palm_explain": "SAKI_open_palm",
    "point": "SAKI_emphasis_subtle",
    "point_forward": "SAKI_emphasis_subtle",
    "emphasize": "SAKI_emphasis_subtle",
    "agree": "SAKI_agreement_nod",
    "acknowledge": "SAKI_agreement_nod",
    "thumbs_up": "SAKI_agreement_nod",
    "listen": "SAKI_listening_posture",
    "listening_posture": "SAKI_listening_posture",
    "attentive_listening": "SAKI_listening_posture",
    "gentle_nod": "SAKI_gentle_nod",
    "think": "SAKI_thinking",
    "thinking": "SAKI_thinking",
    "thinking_pose": "SAKI_thinking",
    "reassure": "SAKI_reassuring",
    "reassuring": "SAKI_reassuring",
    "concerned": "SAKI_concerned",
    "surprised": "SAKI_surprised",
    "calm": "SAKI_calm_attentive",
    "calm_attentive": "SAKI_calm_attentive",
    "thoughtful": "SAKI_thoughtful",
    "idle": "SAKI_idle_breathing",
    "neutral_standing": "SAKI_idle_breathing",
    "weight_shift_left": "SAKI_idle_weight_shift",
    "weight_shift_right": "SAKI_idle_weight_shift",
    "posture_adjust": "SAKI_posture_adjust",
    "subtle_head_look": "SAKI_subtle_head_look",
    "relaxed_hands": "SAKI_relaxed_hands",
    "sit_down": "SAKI_sit_down",
    "sitting_down": "SAKI_sit_down",
    "sitting_idle": "SAKI_sit_idle",
    "seated_rest": "SAKI_sit_idle",
    "stand_up": "SAKI_stand_up",
    "standing_up": "SAKI_stand_up",
    "walk": "SAKI_walk",
    "locomotion": "SAKI_walk",
    "turn": "SAKI_turning",
    "turning": "SAKI_turning",
    "stop": "SAKI_walk_stop",
    "walk_to_stop": "SAKI_walk_stop",
}

EMOTION_SAKI_CLIP_OVERRIDE: Dict[str, str] = {
    "concerned": "SAKI_concerned",
    "empathetic": "SAKI_reassuring",
    "sad": "SAKI_concerned",
    "overwhelmed": "SAKI_reassuring",
    "reassuring": "SAKI_reassuring",
    "thoughtful": "SAKI_thoughtful",
    "calm": "SAKI_calm_attentive",
    "surprised": "SAKI_surprised",
    "frustrated": "SAKI_concerned",
}


def clip_is_canonical(clip_id: str) -> bool:
    """Return True if clip_id is one of the 18 verified canonical animations."""
    return clip_id in CANONICAL_ANIMATION_IDS


def clip_is_motion_library(clip_id: str) -> bool:
    """Return True if clip_id is an approved Phase 5C ML_* motion-library clip."""
    return clip_id in PHASE5C_MOTION_LIBRARY_CLIPS


def clip_is_saki_library(clip_id: str) -> bool:
    """Return True if clip_id is one of the 25 verified SAKI_* candidate clips."""
    return clip_id in SAKI_ANIMATION_CLIPS


def clip_is_supported(clip_id: str) -> bool:
    """Return True if clip_id is canonical LIB_*, approved ML_*, or verified SAKI_*."""
    return clip_id in ALL_SUPPORTED_ANIMATION_IDS


def fallback_clip_for(clip_id: str) -> str:
    """Return a safe canonical LIB_* fallback clip for any SAKI_*, ML_*, or LIB_* clip."""
    if clip_id in SAKI_TO_CANONICAL_FALLBACK:
        return SAKI_TO_CANONICAL_FALLBACK[clip_id]
    if clip_id in ML_TO_CANONICAL_FALLBACK:
        return ML_TO_CANONICAL_FALLBACK[clip_id]
    if clip_id in CANONICAL_ANIMATION_IDS:
        return clip_id
    return "LIB_idle"


def preferred_ml_clip_for(clip_id: str) -> str:
    """Return the approved ML_* upgrade for a legacy clip when available."""
    if clip_id in PHASE5C_MOTION_LIBRARY_CLIPS:
        return clip_id
    return CANONICAL_TO_ML_PREFERRED.get(clip_id, clip_id if clip_is_canonical(clip_id) else "ML_idle_relaxed")


def preferred_saki_clip_for(clip_id: str) -> str:
    """Return the verified Phase 8 SAKI_* clip corresponding to a legacy LIB_* / ML_* / SAKI_* id."""
    if clip_id in SAKI_ANIMATION_CLIPS:
        return clip_id
    return CANONICAL_TO_SAKI_PREFERRED.get(clip_id, "SAKI_idle_breathing")


def clip_behaviour(clip_id: str) -> Tuple[bool, float]:
    """Return (loop, transition_duration) for a clip, with safe defaults."""
    if clip_id in CLIP_BEHAVIOUR:
        return CLIP_BEHAVIOUR[clip_id]
    loop = clip_id not in _NON_LOOPING_CLIPS
    return loop, 0.35


# ---------------------------------------------------------------------------
# Deterministic transition matrix
# ---------------------------------------------------------------------------
#
# Each state maps to the set of states it may transition to. IDLE is always a
# valid target (safety / conversation-end fallback) and is included in every
# row explicitly. Any state -> IDLE is always permitted.

_ALLOWED_TRANSITIONS: Dict[AnimationState, Set[AnimationState]] = {
    AnimationState.IDLE: {
        AnimationState.IDLE,
        AnimationState.SPEAKING,
        AnimationState.LISTENING,
        AnimationState.THINKING,
        AnimationState.GREETING,
        AnimationState.CELEBRATING,
        AnimationState.FRUSTRATED,
        AnimationState.SURPRISED,
        AnimationState.EMOTIONAL,
        AnimationState.SITTING,
        AnimationState.STANDING,
        AnimationState.WALKING,
        AnimationState.TURNING,
    },
    AnimationState.SPEAKING: {
        AnimationState.IDLE,
        AnimationState.LISTENING,
        AnimationState.THINKING,
        AnimationState.GREETING,
        AnimationState.CELEBRATING,
        AnimationState.FRUSTRATED,
        AnimationState.SURPRISED,
        AnimationState.WALKING,
        AnimationState.TURNING,
    },
    AnimationState.LISTENING: {
        AnimationState.IDLE,
        AnimationState.SPEAKING,
        AnimationState.THINKING,
        AnimationState.GREETING,
        AnimationState.SITTING,
        AnimationState.STANDING,
    },
    AnimationState.THINKING: {
        AnimationState.IDLE,
        AnimationState.SPEAKING,
        AnimationState.LISTENING,
        AnimationState.GREETING,
        AnimationState.CELEBRATING,
        AnimationState.EMOTIONAL,
        AnimationState.SURPRISED,
        AnimationState.FRUSTRATED,
        AnimationState.SITTING,
        AnimationState.STANDING,
    },
    AnimationState.GREETING: {
        AnimationState.IDLE,
        AnimationState.SPEAKING,
        AnimationState.LISTENING,
        AnimationState.THINKING,
        AnimationState.SITTING,
        AnimationState.STANDING,
    },
    AnimationState.CELEBRATING: {
        AnimationState.IDLE,
        AnimationState.SPEAKING,
        AnimationState.LISTENING,
        AnimationState.THINKING,
        AnimationState.SITTING,
        AnimationState.STANDING,
    },
    AnimationState.FRUSTRATED: {
        AnimationState.IDLE,
        AnimationState.SPEAKING,
        AnimationState.LISTENING,
        AnimationState.THINKING,
    },
    AnimationState.SURPRISED: {
        AnimationState.IDLE,
        AnimationState.SPEAKING,
        AnimationState.LISTENING,
        AnimationState.THINKING,
    },
    AnimationState.EMOTIONAL: {
        AnimationState.IDLE,
        AnimationState.SPEAKING,
        AnimationState.LISTENING,
        AnimationState.THINKING,
    },
    AnimationState.SITTING: {
        AnimationState.IDLE,
        AnimationState.STANDING,
        AnimationState.SPEAKING,
        AnimationState.LISTENING,
        AnimationState.THINKING,
        AnimationState.GREETING,
        AnimationState.CELEBRATING,
    },
    AnimationState.STANDING: {
        AnimationState.IDLE,
        AnimationState.SITTING,
        AnimationState.SPEAKING,
        AnimationState.LISTENING,
        AnimationState.THINKING,
        AnimationState.WALKING,
    },
    AnimationState.WALKING: {
        AnimationState.IDLE,
        AnimationState.TURNING,
        AnimationState.STANDING,
        AnimationState.SITTING,
    },
    AnimationState.TURNING: {
        AnimationState.WALKING,
        AnimationState.IDLE,
        AnimationState.STANDING,
    },
}


def is_transition_valid(from_state: AnimationState, to_state: AnimationState) -> bool:
    """Pure validity check for a state transition (ignores priority).

    A state may always "transition" to itself; this is used by the no-re-trigger
    guard so the same animation is not launched repeatedly. IDLE is always a
    valid target (safety / conversation-end fallback).
    """
    to_state = _coerce_state(to_state)
    from_state = _coerce_state(from_state)
    if to_state == from_state:
        return True
    if to_state == AnimationState.IDLE:
        return True
    allowed = _ALLOWED_TRANSITIONS.get(from_state, set())
    return to_state in allowed


# ---------------------------------------------------------------------------
# Emotion / Intent -> state mapping
# ---------------------------------------------------------------------------

EMOTION_TO_STATE: Dict[str, AnimationState] = {
    "neutral": AnimationState.IDLE,
    "friendly": AnimationState.IDLE,
    "empathetic": AnimationState.IDLE,
    "focused": AnimationState.IDLE,
    "thoughtful": AnimationState.THINKING,
    "playful": AnimationState.CELEBRATING,
    "celebrating": AnimationState.CELEBRATING,
    "frustrated": AnimationState.FRUSTRATED,
    "sad": AnimationState.IDLE,
    "overwhelmed": AnimationState.IDLE,
    "tired": AnimationState.IDLE,
    "curious": AnimationState.THINKING,
    "surprised": AnimationState.SURPRISED,
}

INTENT_TO_STATE: Dict[str, AnimationState] = {
    "greet": AnimationState.GREETING,
    "explain": AnimationState.SPEAKING,
    "think": AnimationState.THINKING,
    "listen": AnimationState.LISTENING,
    "acknowledge": AnimationState.IDLE,
    "posture_change": AnimationState.IDLE,  # resolved via intent clip override
    "manipulate": AnimationState.IDLE,      # resolved via intent clip override
    "locomotion": AnimationState.WALKING,   # resolved via intent clip override
    "chat": AnimationState.IDLE,
    "default": AnimationState.IDLE,
}


def map_emotion_to_state(emotion: Optional[str]) -> AnimationState:
    """Deterministically map an emotional state to an animation state."""
    if not emotion:
        return AnimationState.IDLE
    return EMOTION_TO_STATE.get(emotion.lower(), AnimationState.IDLE)


def map_intent_to_state(intent: Optional[str]) -> AnimationState:
    """Deterministically map a conversational intent to an animation state."""
    if not intent:
        return AnimationState.IDLE
    return INTENT_TO_STATE.get(intent.lower(), AnimationState.IDLE)


def resolve_clip_for_state(
    state: AnimationState,
    intent: Optional[str] = None,
    emotion: Optional[str] = None,
    prefer_motion_library: bool = False,
    prefer_saki_library: bool = False,
) -> str:
    """Resolve the verified clip id for a state, honouring intent and emotion overrides.

    Order of precedence when ``prefer_saki_library`` is True:
      1. Explicit SAKI_* clip or INTENT_SAKI_CLIP_OVERRIDE match
      2. EMOTION_SAKI_CLIP_OVERRIDE ONLY when not speaking/greeting (never force an
         emotional animation when a conversational gesture is more appropriate)
      3. STATE_SAKI_DEFAULT_CLIP / CANONICAL_TO_SAKI_PREFERRED
    """
    state = _coerce_state(state)

    if prefer_saki_library:
        intent_l = intent.lower() if intent else ""
        emotion_l = emotion.lower() if emotion else ""

        if intent_l:
            saki_override = INTENT_SAKI_CLIP_OVERRIDE.get(intent_l)
            if not saki_override and clip_is_saki_library(intent):
                saki_override = intent
            if saki_override and clip_is_supported(saki_override):
                return saki_override

        # Conversational speaking / greeting intents keep conversational clips;
        # emotional states / non-speaking calm contexts may select dedicated emotional clips.
        if (
            emotion_l
            and state in (AnimationState.EMOTIONAL, AnimationState.FRUSTRATED, AnimationState.SURPRISED, AnimationState.THINKING)
        ):
            emo_saki = EMOTION_SAKI_CLIP_OVERRIDE.get(emotion_l)
            if emo_saki and clip_is_supported(emo_saki):
                return emo_saki

        if state in STATE_SAKI_DEFAULT_CLIP:
            return STATE_SAKI_DEFAULT_CLIP[state]

    override = None
    if intent:
        override = INTENT_CLIP_OVERRIDE.get(intent.lower())
        if not override and clip_is_supported(intent):
            override = intent
    if override and clip_is_supported(override):
        return preferred_ml_clip_for(override) if prefer_motion_library else override

    default_clip = STATE_DEFAULT_CLIP[state][0]
    return preferred_ml_clip_for(default_clip) if prefer_motion_library else default_clip


def loop_for_clip(clip_id: str) -> bool:
    """Return whether a clip should loop."""
    return clip_behaviour(clip_id)[0]


def transition_duration_for(clip_id: str) -> float:
    """Return the default cross-fade duration for a clip."""
    return clip_behaviour(clip_id)[1]


# ---------------------------------------------------------------------------
# State machine
# ---------------------------------------------------------------------------

@dataclass
class TransitionResult:
    """Outcome of a requested transition."""

    allowed: bool
    from_state: AnimationState
    to_state: AnimationState
    animation_id: str
    loop: bool
    priority: AnimationPriority
    transition_duration: float
    reason: str
    request_id: str
    no_action: bool = False  # True when transition is valid but target == current
    should_cancel_current: bool = False

    def to_dict(self) -> Dict[str, object]:
        return {
            "allowed": self.allowed,
            "from_state": self.from_state.value,
            "to_state": self.to_state.value,
            "animation_id": self.animation_id,
            "loop": self.loop,
            "priority": self.priority.value,
            "transition_duration": self.transition_duration,
            "reason": self.reason,
            "request_id": self.request_id,
            "no_action": self.no_action,
            "should_cancel_current": self.should_cancel_current,
        }


def _coerce_state(value: object) -> AnimationState:
    if isinstance(value, AnimationState):
        return value
    if isinstance(value, str):
        try:
            return AnimationState(value.upper())
        except ValueError:
            return AnimationState.IDLE
    return AnimationState.IDLE


def _coerce_priority(value: object) -> AnimationPriority:
    if isinstance(value, AnimationPriority):
        return value
    if isinstance(value, str):
        try:
            return AnimationPriority(value.lower())
        except ValueError:
            return AnimationPriority.NORMAL
    return AnimationPriority.NORMAL


class AnimationStateMachine:
    """Deterministic animation state machine.

    Thread-safe. All transition decisions are pure functions of current state,
    requested target, priority, and the static transition matrix. No I/O is
    performed here.
    """

    def __init__(
        self,
        start_state: AnimationState = AnimationState.IDLE,
        prefer_motion_library: bool = False,
        prefer_saki_library: bool = False,
    ) -> None:
        self._lock = threading.RLock()
        self._prefer_motion_library = prefer_motion_library
        self._prefer_saki_library = prefer_saki_library
        self._current_state = _coerce_state(start_state)
        if prefer_saki_library:
            default_clip = STATE_SAKI_DEFAULT_CLIP[self._current_state]
            default_loop, default_duration = clip_behaviour(default_clip)
        elif prefer_motion_library:
            default_clip, default_loop, default_duration = STATE_DEFAULT_CLIP[self._current_state]
            default_clip = preferred_ml_clip_for(default_clip)
            default_loop, default_duration = clip_behaviour(default_clip)
        else:
            default_clip, default_loop, default_duration = STATE_DEFAULT_CLIP[self._current_state]
        self._current_animation = default_clip
        self._current_loop = default_loop
        self._current_duration = default_duration
        self._current_priority = AnimationPriority.NORMAL
        self._current_request_id: Optional[str] = None
        self._transition_count = 0
        self._rejected_count = 0
        self._no_action_count = 0
        self._recent_clips: list[str] = []

    # -- query -----------------------------------------------------------

    def set_prefer_motion_library(self, enabled: bool) -> None:
        with self._lock:
            self._prefer_motion_library = bool(enabled)

    def get_prefer_motion_library(self) -> bool:
        with self._lock:
            return self._prefer_motion_library

    def set_prefer_saki_library(self, enabled: bool) -> None:
        with self._lock:
            self._prefer_saki_library = bool(enabled)

    def get_prefer_saki_library(self) -> bool:
        with self._lock:
            return self._prefer_saki_library

    def get_recent_clips(self) -> list[str]:
        with self._lock:
            return list(self._recent_clips)

    def get_current_state(self) -> AnimationState:
        with self._lock:
            return self._current_state

    def get_current_animation(self) -> Tuple[str, bool, float]:
        with self._lock:
            return self._current_animation, self._current_loop, self._current_duration

    def get_current_priority(self) -> AnimationPriority:
        with self._lock:
            return self._current_priority

    def get_current_request_id(self) -> Optional[str]:
        with self._lock:
            return self._current_request_id

    def is_transition_valid(self, from_state: AnimationState, to_state: AnimationState) -> bool:
        return is_transition_valid(from_state, to_state)

    def stats(self) -> Dict[str, int]:
        with self._lock:
            return {
                "transition_count": self._transition_count,
                "rejected_count": self._rejected_count,
                "no_action_count": self._no_action_count,
            }

    # -- core transition --------------------------------------------------

    def transition_to(
        self,
        target_state: AnimationState,
        intent: Optional[str] = None,
        emotion: Optional[str] = None,
        priority: object = AnimationPriority.NORMAL,
        request_id: Optional[str] = None,
        force: bool = False,
    ) -> TransitionResult:
        """Request a transition to ``target_state``.

        Returns a :class:`TransitionResult`. When ``allowed`` is False the
        machine state is unchanged and the caller should keep the current
        animation (or fall back to IDLE on error).
        """
        priority = _coerce_priority(priority)
        target_state = _coerce_state(target_state)
        request_id = request_id or self._next_request_id()

        with self._lock:
            from_state = self._current_state
            current_priority = self._current_priority

            # Safety fallback: any state -> IDLE is always permitted.
            if target_state == AnimationState.IDLE and from_state != AnimationState.IDLE:
                pass  # handled by matrix / explicit allow below

            # 1. Structural validity.
            structurally_valid = is_transition_valid(from_state, target_state)

            # 2. Priority preemption.
            priority_allows = force or priority == AnimationPriority.INTERRUPT or (
                _PRIORITY_RANK[priority] >= _PRIORITY_RANK[current_priority]
            )

            if not structurally_valid or not priority_allows:
                self._rejected_count += 1
                reason = []
                if not structurally_valid:
                    reason.append(
                        f"transition {from_state.value} -> {target_state.value} not permitted"
                    )
                if not priority_allows:
                    reason.append(
                        f"priority {priority.value} insufficient to preempt {current_priority.value}"
                    )
                return TransitionResult(
                    allowed=False,
                    from_state=from_state,
                    to_state=from_state,
                    animation_id=self._current_animation,
                    loop=self._current_loop,
                    priority=current_priority,
                    transition_duration=self._current_duration,
                    reason="; ".join(reason) or "blocked",
                    request_id=request_id,
                    should_cancel_current=False,
                )

            # 3. Resolve clip and loop behaviour.
            clip_id = resolve_clip_for_state(
                target_state,
                intent=intent,
                emotion=emotion,
                prefer_motion_library=self._prefer_motion_library,
                prefer_saki_library=self._prefer_saki_library,
            )
            if not clip_is_supported(clip_id):
                clip_id = (
                    "SAKI_idle_breathing"
                    if self._prefer_saki_library
                    else ("ML_idle_relaxed" if self._prefer_motion_library else "LIB_idle")
                )
            loop, duration = clip_behaviour(clip_id)

            # 4. Avoid re-triggering the same animation unnecessarily.
            if (
                target_state == from_state
                and clip_id == self._current_animation
                and self._current_request_id == request_id
            ):
                self._no_action_count += 1
                return TransitionResult(
                    allowed=True,
                    from_state=from_state,
                    to_state=target_state,
                    animation_id=clip_id,
                    loop=loop,
                    priority=priority,
                    transition_duration=duration,
                    reason="no change: same animation already active",
                    request_id=request_id,
                    no_action=True,
                    should_cancel_current=False,
                )

            # 5. Commit the transition.
            # Returning to IDLE always resets to baseline priority so the next
            # conversational turn is not blocked by a leftover HIGH/INTERRUPT.
            effective_priority = (
                AnimationPriority.NORMAL if target_state == AnimationState.IDLE else priority
            )
            should_cancel = target_state != from_state or clip_id != self._current_animation
            self._current_state = target_state
            self._current_animation = clip_id
            self._current_loop = loop
            self._current_duration = duration
            self._current_priority = effective_priority
            self._current_request_id = request_id
            self._transition_count += 1
            self._recent_clips.append(clip_id)
            if len(self._recent_clips) > 8:
                self._recent_clips.pop(0)

            return TransitionResult(
                allowed=True,
                from_state=from_state,
                to_state=target_state,
                animation_id=clip_id,
                loop=loop,
                priority=effective_priority,
                transition_duration=duration,
                reason="transition approved",
                request_id=request_id,
                should_cancel_current=should_cancel,
            )

    def reset_to_idle(self, request_id: Optional[str] = None) -> TransitionResult:
        """Force a return to the IDLE state (conversation end / safety).

        Uses NORMAL priority so that returning to idle does not block the next
        conversational animation; force=True bypasses the transition matrix so
        any state can return to idle.
        """
        return self.transition_to(
            AnimationState.IDLE,
            priority=AnimationPriority.NORMAL,
            request_id=request_id,
            force=True,
        )

    def _next_request_id(self) -> str:
        import uuid

        return f"req_{uuid.uuid4().hex[:12]}"
