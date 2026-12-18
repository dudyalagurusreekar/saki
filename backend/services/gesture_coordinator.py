"""
SAKI Phase 5.3 — Intelligent Gesture Coordination and Hand Articulation
=======================================================================

Backend gesture coordination service. Selects contextually appropriate,
reusable conversational gestures based on user intent and emotional state,
and resolves them into validated animation commands consumable by the
frontend avatar renderer.

Design principles:
  * Deterministic rule-based selection (no LLM involvement in gesture choice).
  * Gestures are expressed as verified canonical GLB clip ids only — the
    LLM / behaviour planner never addresses bones or meshes directly.
  * Every gesture resolves to a clip verified present in the production GLB
    (all 18 canonical `LIB_*` clips; every clip animates the full 136-bone
    rig including finger, hand, arm, shoulder, spine, head and neck bones).
  * Priority-based preemption, interruption/cancellation support, no-repeat
    guard, and neutral-pose return.
  * Pure side-effect-free selection logic; delivery/delegation to the
    AnimationStateManager is handled by the caller (pipeline / route).

The gesture coordinator sits *above* the animation state machine: it decides
WHICH gesture (clip) is appropriate for a given intent/state, and the state
manager owns playback, blending, priority and return-to-idle.
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Set, Tuple

from backend.services.animation_state_machine import (
    AnimationPriority,
    AnimationState,
    _coerce_priority,
    clip_is_canonical,
    clip_is_supported,
    clip_behaviour,
    fallback_clip_for,
    resolve_clip_for_state,
)


# ---------------------------------------------------------------------------
# Gesture categories
# ---------------------------------------------------------------------------

class GestureCategory(str, Enum):
    """Reusable conversational gesture categories."""

    GREETING = "greeting"            # Open-palm wave / namaste approach
    EXPLAINING = "explaining"        # One- or two-hand conversational gesture
    EMPHASIZING = "emphasizing"      # Emphasis beat during speech
    POINTING = "pointing"            # Point / reference gesture
    ACKNOWLEDGING = "acknowledging"  # Thumbs-up / nod acknowledgement
    THINKING = "thinking"            # Thinking pose (hand on chin)
    CONVERSATIONAL_IDLE = "conversational_idle"  # Subtle idle weight shift
    NEUTRAL = "neutral"              # Return to neutral idle pose


# ---------------------------------------------------------------------------
# Gesture profiles
# ---------------------------------------------------------------------------
#
# Each profile documents a reusable gesture. The ``clip`` must be one of the
# 18 verified canonical GLB clips. ``loop`` indicates whether the clip loops
# (True) or plays once (False). ``priority`` is the AnimationPriority used
# when requesting playback. ``hand`` indicates which hand leads (informative;
# the actual bone animation is baked into the clip). ``duration`` is the
# suggested hold/play duration in seconds. ``transition_behaviour`` describes
# how the gesture enters/exits. ``fallback`` is the clip used if the primary
# clip is unavailable (always a verified canonical clip).
#
# Triggering intents are matched against behaviour-planner intents and
# conversation keywords deterministically.


@dataclass(frozen=True)
class GestureProfile:
    gesture_id: str
    category: GestureCategory
    clip: str
    loop: bool
    priority: AnimationPriority
    duration: float
    hand: str  # "left" | "right" | "both" | "none" | "head"
    transition_behaviour: str
    fallback: str
    trigger_intents: Tuple[str, ...] = ()
    trigger_keywords: Tuple[str, ...] = ()
    blendshape_targets: Dict[str, float] = field(default_factory=dict)
    description: str = ""

    def is_valid(self) -> bool:
        return clip_is_supported(self.clip) and clip_is_supported(self.fallback)


# Reusable gesture library backed by verified canonical GLB clips.
GESTURE_LIBRARY: Dict[str, GestureProfile] = {
    "open_palm_greeting": GestureProfile(
        gesture_id="open_palm_greeting",
        category=GestureCategory.GREETING,
        clip="LIB_greeting_wave",
        loop=False,
        priority=AnimationPriority.NORMAL,
        duration=2.8,
        hand="right",
        transition_behaviour="cross-fade in from idle, cross-fade out to idle on completion",
        fallback="LIB_idle",
        trigger_intents=("greet",),
        trigger_keywords=("hello", "hi", "hey", "good morning", "good afternoon", "good evening"),
        blendshape_targets={"Smile": 0.32, "BrowUp": 0.05},
        description="Open-palm right-hand greeting wave.",
    ),
    "namaste_greeting": GestureProfile(
        gesture_id="namaste_greeting",
        category=GestureCategory.GREETING,
        clip="LIB_namaste_hold",
        loop=True,
        priority=AnimationPriority.HIGH,
        duration=3.5,
        hand="both",
        transition_behaviour="namaste hold pose, loops until interrupted",
        fallback="LIB_greeting_wave",
        trigger_intents=("greet", "namaste"),
        trigger_keywords=("namaste", "vanakkam", "namaskar", "pranam"),
        blendshape_targets={"Smile": 0.45, "BrowUp": 0.10},
        description="Namaste greeting hold (palms together).",
    ),
    "one_hand_conversational": GestureProfile(
        gesture_id="one_hand_conversational",
        category=GestureCategory.EXPLAINING,
        clip="LIB_communication_explain",
        loop=True,
        priority=AnimationPriority.NORMAL,
        duration=3.2,
        hand="right",
        transition_behaviour="loops for the duration of speaking, returns to idle when speech ends",
        fallback="LIB_idle",
        trigger_intents=("explain", "chat", "default"),
        trigger_keywords=("explain", "tell me", "show me", "what is", "walk me through"),
        blendshape_targets={"Smile": 0.28, "BrowUp": 0.08},
        description="One-hand right-hand conversational explain gesture.",
    ),
    "two_hand_explanatory": GestureProfile(
        gesture_id="two_hand_explanatory",
        category=GestureCategory.EXPLAINING,
        clip="LIB_communication_explain",
        loop=True,
        priority=AnimationPriority.NORMAL,
        duration=3.6,
        hand="both",
        transition_behaviour="loops while explaining; two-hand emphasis variant of the explain clip",
        fallback="LIB_communication_explain",
        trigger_intents=("explain",),
        trigger_keywords=("both hands", "detailed", "in depth"),
        blendshape_targets={"Smile": 0.28, "BrowUp": 0.08},
        description="Two-hand explanatory gesture (uses the same explain clip; hand lead is logical).",
    ),
    "pointing": GestureProfile(
        gesture_id="pointing",
        category=GestureCategory.POINTING,
        clip="LIB_communication_point",
        loop=False,
        priority=AnimationPriority.NORMAL,
        duration=2.2,
        hand="right",
        transition_behaviour="single point gesture then return to idle",
        fallback="LIB_idle",
        trigger_intents=("point", "point_forward", "reference"),
        trigger_keywords=("point", "over there", "this one", "that"),
        blendshape_targets={"Smile": 0.20, "BrowUp": 0.05},
        description="Right-hand index-point reference gesture.",
    ),
    "emphasis": GestureProfile(
        gesture_id="emphasis",
        category=GestureCategory.EMPHASIZING,
        clip="LIB_communication_explain",
        loop=False,
        priority=AnimationPriority.NORMAL,
        duration=1.8,
        hand="right",
        transition_behaviour="emphasis beat during speech then return to idle",
        fallback="LIB_idle",
        trigger_intents=("explain", "emphasize"),
        trigger_keywords=("important", "key point", "crucial", "notably"),
        blendshape_targets={"Smile": 0.28, "BrowUp": 0.10},
        description="Emphasis beat gesture during speech.",
    ),
    "acknowledgement": GestureProfile(
        gesture_id="acknowledgement",
        category=GestureCategory.ACKNOWLEDGING,
        clip="LIB_communication_thumbsup",
        loop=False,
        priority=AnimationPriority.NORMAL,
        duration=2.2,
        hand="right",
        transition_behaviour="thumbs-up acknowledgement then return to idle",
        fallback="LIB_listening_nod",
        trigger_intents=("acknowledge",),
        trigger_keywords=("got it", "understand", "great", "awesome", "perfect", "good job", "thanks", "thank you"),
        blendshape_targets={"Smile": 0.45, "BrowUp": 0.10},
        description="Right-hand thumbs-up acknowledgement.",
    ),
    "thinking_pose": GestureProfile(
        gesture_id="thinking_pose",
        category=GestureCategory.THINKING,
        clip="LIB_thinking",
        loop=True,
        priority=AnimationPriority.NORMAL,
        duration=3.0,
        hand="right",
        transition_behaviour="hand-on-chin thinking pose, loops while reasoning",
        fallback="LIB_idle",
        trigger_intents=("think", "complex_reasoning", "coding", "debugging"),
        trigger_keywords=("why", "how does", "analyze", "think about", "compare", "debug"),
        blendshape_targets={"Smile": 0.0, "BrowDown": 0.25, "Thinking": 0.35},
        description="Thinking pose (hand on chin).",
    ),
    "listening_nod": GestureProfile(
        gesture_id="listening_nod",
        category=GestureCategory.CONVERSATIONAL_IDLE,
        clip="LIB_listening_nod",
        loop=True,
        priority=AnimationPriority.NORMAL,
        duration=2.5,
        hand="head",
        transition_behaviour="attentive head nod, loops while listening",
        fallback="LIB_idle",
        trigger_intents=("listen", "encourage"),
        trigger_keywords=("listen", "hear me out", "are you listening"),
        blendshape_targets={"Smile": 0.20, "BrowUp": 0.18},
        description="Attentive listening nod (head-led).",
    ),
    "neutral_idle": GestureProfile(
        gesture_id="neutral_idle",
        category=GestureCategory.NEUTRAL,
        clip="LIB_idle",
        loop=True,
        priority=AnimationPriority.NORMAL,
        duration=0.0,
        hand="none",
        transition_behaviour="default idle breathing pose; conversation-end fallback",
        fallback="LIB_idle",
        trigger_intents=(),
        trigger_keywords=(),
        blendshape_targets={"Smile": 0.15},
        description="Neutral conversational idle pose.",
    ),
    "idle_shift": GestureProfile(
        gesture_id="idle_shift",
        category=GestureCategory.CONVERSATIONAL_IDLE,
        clip="LIB_idle_shift",
        loop=False,
        priority=AnimationPriority.LOW,
        duration=4.0,
        hand="none",
        transition_behaviour="natural idle weight shift, returns to LIB_idle on completion",
        fallback="LIB_idle",
        trigger_intents=(),
        trigger_keywords=(),
        blendshape_targets={"Smile": 0.15},
        description="Subtle idle weight-shift (plays after extended idle).",
    ),
}

# Inverse lookup: gesture_id -> profile
GESTURE_BY_ID: Dict[str, GestureProfile] = {g.gesture_id: g for g in GESTURE_LIBRARY.values()}

# Default gesture per category when no specific intent matches.
CATEGORY_DEFAULT_GESTURE: Dict[GestureCategory, str] = {
    GestureCategory.GREETING: "open_palm_greeting",
    GestureCategory.EXPLAINING: "one_hand_conversational",
    GestureCategory.EMPHASIZING: "emphasis",
    GestureCategory.POINTING: "pointing",
    GestureCategory.ACKNOWLEDGING: "acknowledgement",
    GestureCategory.THINKING: "thinking_pose",
    GestureCategory.CONVERSATIONAL_IDLE: "neutral_idle",
    GestureCategory.NEUTRAL: "neutral_idle",
}


# ---------------------------------------------------------------------------
# Gesture command
# ---------------------------------------------------------------------------


class GestureCommandStatus(str, Enum):
    PENDING = "pending"
    PLAYING = "playing"
    COMPLETED = "completed"
    INTERRUPTED = "interrupted"
    CANCELLED = "cancelled"
    REJECTED = "rejected"
    FALLBACK = "fallback"
    NO_ACTION = "no_action"


@dataclass
class GestureCommand:
    """A resolved, validated gesture command ready for animation playback."""

    gesture_id: str
    category: str
    clip: str
    loop: bool
    priority: str
    duration: float
    hand: str
    transition_behaviour: str
    request_id: str
    conversation_id: Optional[str] = None
    turn_id: Optional[str] = None
    blendshape_targets: Dict[str, float] = field(default_factory=dict)
    expression: str = "neutral"
    status: str = GestureCommandStatus.PENDING.value
    reason: str = ""
    fallback_used: bool = False
    timestamp: float = field(default_factory=lambda: __import__("time").time())

    def to_dict(self) -> Dict[str, object]:
        return {
            "gesture_id": self.gesture_id,
            "category": self.category,
            "clip": self.clip,
            "animation_id": self.clip,
            "loop": self.loop,
            "priority": self.priority,
            "duration": self.duration,
            "hand": self.hand,
            "transition_behaviour": self.transition_behaviour,
            "request_id": self.request_id,
            "conversation_id": self.conversation_id,
            "turn_id": self.turn_id,
            "blendshape_targets": self.blendshape_targets,
            "expression": self.expression,
            "status": self.status,
            "reason": self.reason,
            "fallback_used": self.fallback_used,
            "timestamp": self.timestamp,
        }


def new_gesture_request_id() -> str:
    return f"req_{uuid.uuid4().hex[:12]}"


# ---------------------------------------------------------------------------
# Gesture coordinator
# ---------------------------------------------------------------------------


class GestureCoordinator:
    """
    Deterministic gesture coordination service.

    Selects a gesture profile based on conversational intent/emotion, guards
    against repeating the same gesture unnecessarily, enforces priority, and
    resolves to a validated GestureCommand. The coordinator never addresses
    bones or meshes; it only selects verified canonical clips.

    Thread-safe. All selection logic is pure given current state, requested
    intent/emotion, priority and the static gesture library.
    """

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._last_gesture: Optional[str] = None
        self._last_category: Optional[GestureCategory] = None
        self._last_request_id: Optional[str] = None
        self._recent_motion_gestures: List[str] = []
        self._gesture_last_used_at: Dict[str, float] = {}
        self._conv_motion_history: Dict[str, Tuple[List[str], Dict[str, float]]] = {}
        self._gesture_count = 0
        self._rejected_count = 0
        self._no_action_count = 0
        self._fallback_count = 0

    # -- queries -----------------------------------------------------------

    def get_last_gesture(self) -> Optional[str]:
        with self._lock:
            return self._last_gesture

    def get_last_category(self) -> Optional[GestureCategory]:
        with self._lock:
            return self._last_category

    def get_gesture_library(self) -> Dict[str, GestureProfile]:
        with self._lock:
            return dict(GESTURE_LIBRARY)

    def get_profile(self, gesture_id: str) -> Optional[GestureProfile]:
        with self._lock:
            return GESTURE_BY_ID.get(gesture_id)

    def stats(self) -> Dict[str, int]:
        with self._lock:
            return {
                "gesture_count": self._gesture_count,
                "rejected_count": self._rejected_count,
                "no_action_count": self._no_action_count,
                "fallback_count": self._fallback_count,
            }

    # -- intent -> category mapping ---------------------------------------

    @staticmethod
    def categorize_intent(intent: Optional[str], emotion: Optional[str] = None) -> GestureCategory:
        """Deterministically map a conversational intent or orchestrator task_type to a gesture category."""
        if not intent:
            return GestureCategory.CONVERSATIONAL_IDLE
        key = intent.lower()
        if key in ("greet", "namaste"):
            return GestureCategory.GREETING
        if key in (
            "explain",
            "general_reasoning",
            "coding_task",
            "visual_coding_task",
            "visual_reasoning",
            "information_request",
            "rag_retrieval",
            "web_research",
            "mixed_support_practical",
            "clarification",
        ):
            return GestureCategory.EXPLAINING
        if key in ("emphasize",):
            return GestureCategory.EMPHASIZING
        if key in ("point", "point_forward", "reference"):
            return GestureCategory.POINTING
        if key in ("acknowledge", "agree"):
            return GestureCategory.ACKNOWLEDGING
        if key in ("think", "complex_reasoning", "coding", "debugging"):
            return GestureCategory.THINKING
        if key in ("calm", "simple_chat", "casual_chat", "chat", "default", "listen", "encourage"):
            return GestureCategory.CONVERSATIONAL_IDLE
        if key in ("reassure", "empathize", "emotional_support", "concern", "posture_change", "manipulate", "locomotion"):
            return GestureCategory.NEUTRAL
        return GestureCategory.CONVERSATIONAL_IDLE

    @staticmethod
    def emotion_category_override(emotion: Optional[str]) -> Optional[GestureCategory]:
        """Emotion-driven category refinement (celebrating -> acknowledging,
        frustrated/sad -> neutral thinking/idle)."""
        if not emotion:
            return None
        key = emotion.lower()
        if key in ("celebrating", "playful"):
            return GestureCategory.ACKNOWLEDGING
        if key in ("frustrated", "sad", "overwhelmed", "tired"):
            return GestureCategory.NEUTRAL
        if key in ("curious", "thoughtful"):
            return GestureCategory.THINKING
        if key == "surprised":
            return GestureCategory.GREETING  # open-palm surprise gesture
        return None

    # -- keyword matching --------------------------------------------------

    @staticmethod
    def _matches_keywords(query: str, keywords: Tuple[str, ...]) -> bool:
        q = query.lower()
        return any(k in q for k in keywords)

    # -- core selection ----------------------------------------------------

    def select_gesture(
        self,
        intent: Optional[str] = None,
        emotion: Optional[str] = None,
        query: Optional[str] = None,
        priority: object = AnimationPriority.NORMAL,
        request_id: Optional[str] = None,
        conversation_id: Optional[str] = None,
        turn_id: Optional[str] = None,
        force: bool = False,
        current_state: Optional[AnimationState] = None,
    ) -> GestureCommand:
        """Select and resolve a gesture for the given conversational context.

        Returns a :class:`GestureCommand`. The caller (typically the
        conversation pipeline or a route) forwards the resolved clip to
        ``AnimationStateManager.request_transition`` for playback.
        """
        priority = _coerce_priority(priority)
        request_id = request_id or new_gesture_request_id()
        query = query or ""

        with self._lock:
            category = self.categorize_intent(intent, emotion)

            # Emotion-driven refinement.
            emo_cat = self.emotion_category_override(emotion)
            if emo_cat is not None:
                category = emo_cat

            # Candidate profiles for this category (in definition order).
            candidates = [
                p
                for p in GESTURE_LIBRARY.values()
                if p.category == category
            ]

            # Prefer a profile whose trigger keywords match the query.
            selected: Optional[GestureProfile] = None
            if query:
                for p in candidates:
                    if p.trigger_keywords and self._matches_keywords(query, p.trigger_keywords):
                        selected = p
                        break
            # Fall back to trigger-intent match.
            if selected is None and intent:
                for p in candidates:
                    if p.trigger_intents and intent.lower() in p.trigger_intents:
                        selected = p
                        break
            # Category default.
            if selected is None:
                default_id = CATEGORY_DEFAULT_GESTURE.get(category)
                if default_id:
                    selected = GESTURE_BY_ID.get(default_id)
            # Ultimate safety fallback: neutral idle.
            if selected is None:
                selected = GESTURE_BY_ID["neutral_idle"]

            # Validate clip; fall back if the selected clip is not canonical.
            fallback_used = False
            if not selected.is_valid():
                self._fallback_count += 1
                fallback_used = True
                selected = GESTURE_BY_ID["neutral_idle"]

            clip = selected.clip

            # No-repeat guard: avoid re-selecting the same gesture for the
            # same request unless forced.
            if (
                not force
                and selected.gesture_id == self._last_gesture
                and self._last_request_id == request_id
            ):
                self._no_action_count += 1
                return GestureCommand(
                    gesture_id=selected.gesture_id,
                    category=selected.category.value,
                    clip=selected.clip,
                    loop=selected.loop,
                    priority=selected.priority.value,
                    duration=selected.duration,
                    hand=selected.hand,
                    transition_behaviour=selected.transition_behaviour,
                    request_id=request_id,
                    conversation_id=conversation_id,
                    turn_id=turn_id,
                    blendshape_targets=dict(selected.blendshape_targets),
                    expression="neutral",
                    status=GestureCommandStatus.NO_ACTION.value,
                    reason="no change: same gesture already active for this request",
                    fallback_used=fallback_used,
                )

            # Commit selection.
            self._last_gesture = selected.gesture_id
            self._last_category = selected.category
            self._last_request_id = request_id
            self._gesture_count += 1

            return GestureCommand(
                gesture_id=selected.gesture_id,
                category=selected.category.value,
                clip=selected.clip,
                loop=selected.loop,
                priority=selected.priority.value,
                duration=selected.duration,
                hand=selected.hand,
                transition_behaviour=selected.transition_behaviour,
                request_id=request_id,
                conversation_id=conversation_id,
                turn_id=turn_id,
                blendshape_targets=dict(selected.blendshape_targets),
                expression="neutral",
                status=GestureCommandStatus.PLAYING.value,
                reason="gesture selected",
                fallback_used=fallback_used,
            )

    def resolve_to_animation_command(
        self,
        gesture: GestureCommand,
        state: AnimationState,
        state_machine=None,
    ) -> Dict[str, object]:
        """Convert a GestureCommand into an animation-command dict.

        The clip is validated against the canonical set. If invalid, it falls
        back to LIB_idle. This keeps the gesture coordinator independent of
        the AnimationStateMachine while producing a frontend-compatible dict.
        """
        clip = gesture.clip if clip_is_supported(gesture.clip) else "LIB_idle"
        loop, duration = clip_behaviour(clip)
        return {
            "animation_id": clip,
            "clip": clip,
            "fallback_clip": fallback_clip_for(clip),
            "state": state.value,
            "priority": gesture.priority,
            "loop": loop,
            "transition_duration": gesture.transition_behaviour and duration or duration,
            "blend_time": duration,
            "request_id": gesture.request_id,
            "conversation_id": gesture.conversation_id,
            "turn_id": gesture.turn_id,
            "blendshape_targets": gesture.blendshape_targets,
            "expression": gesture.expression,
            "gesture_id": gesture.gesture_id,
            "category": gesture.category,
            "hand": gesture.hand,
            "duration": gesture.duration,
            "reason": gesture.reason,
            "fallback_used": gesture.fallback_used,
        }

    def select_motion_gesture(
        self,
        intent: Optional[str] = None,
        emotion: Optional[str] = None,
        query: Optional[str] = None,
        priority: object = AnimationPriority.NORMAL,
        request_id: Optional[str] = None,
        conversation_id: Optional[str] = None,
        turn_id: Optional[str] = None,
        cooldown_seconds: float = 4.0,
        avoid_repeat: bool = True,
    ) -> GestureCommand:
        """Select a Phase 5C verified ML_* gesture with anti-repetition rotation and cooldowns."""
        import time

        priority = _coerce_priority(priority)
        request_id = request_id or new_gesture_request_id()
        q = (query or "").lower()
        intent_l = (intent or "").lower()
        emotion_l = (emotion or "friendly").lower()

        with self._lock:
            now = time.time()
            # Keep cultural namaste & explicit high-priority greetings canonical
            if any(w in q for w in ("namaste", "vanakkam", "namaskar", "pranam")):
                return self.select_gesture(
                    intent="namaste",
                    emotion=emotion,
                    query=query,
                    priority=AnimationPriority.HIGH,
                    request_id=request_id,
                    conversation_id=conversation_id,
                    turn_id=turn_id,
                )

            category = self.categorize_intent(intent, emotion)
            emo_cat = self.emotion_category_override(emotion)
            if emo_cat is not None and intent_l not in ("listen", "think"):
                category = emo_cat

            # Prefer explanatory speaking pool when conversation carries explanatory query cues,
            # except when explicitly in thinking/listening posture, and never emit ml_standing_transition.
            pool: List[GestureProfile] = []
            if intent_l not in ("think", "listen", "encourage") and any(
                w in q for w in ("explain", "how does", "how do", "what is", "walk me through", "why does", "compare", "teach")
            ):
                category = GestureCategory.EXPLAINING
            elif category == GestureCategory.CONVERSATIONAL_IDLE and intent_l not in ("listen", "encourage"):
                pool = [
                    MOTION_GESTURE_LIBRARY["ml_open_palm_conversation"],
                    MOTION_GESTURE_LIBRARY["ml_explain_hands"],
                ]

            if not pool:
                pool = [
                    p
                    for p in MOTION_GESTURE_LIBRARY.values()
                    if p.category == category and p.gesture_id != "ml_standing_transition"
                ]
            if not pool:
                if category == GestureCategory.GREETING:
                    pool = [
                        MOTION_GESTURE_LIBRARY["ml_acknowledgement"],
                        MOTION_GESTURE_LIBRARY["ml_open_palm_conversation"],
                    ]
                elif category == GestureCategory.POINTING:
                    pool = [
                        MOTION_GESTURE_LIBRARY["ml_emphasis_point"],
                        MOTION_GESTURE_LIBRARY["ml_open_palm_conversation"],
                    ]
                else:
                    pool = [
                        MOTION_GESTURE_LIBRARY["ml_open_palm_conversation"],
                        MOTION_GESTURE_LIBRARY["ml_explain_hands"],
                        MOTION_GESTURE_LIBRARY["ml_chatting_expressive"],
                    ]

            def _score(p: GestureProfile) -> Tuple[int, int, int, str]:
                # Higher priority: non-repeated, off-cooldown, keyword hit, intent hit
                not_last = 1 if (not avoid_repeat or p.gesture_id not in self._recent_motion_gestures[-2:]) else 0
                last_t = self._gesture_last_used_at.get(p.gesture_id, 0.0)
                off_cd = 1 if (cooldown_seconds <= 0 or (now - last_t) >= cooldown_seconds) else 0
                kw_hit = 1 if (q and p.trigger_keywords and self._matches_keywords(q, p.trigger_keywords)) else 0
                int_hit = 1 if (intent_l and p.trigger_intents and intent_l in p.trigger_intents) else 0
                return (not_last, off_cd, kw_hit * 2 + int_hit, p.gesture_id)

            ranked = sorted(pool, key=_score, reverse=True)
            selected = ranked[0] if ranked else MOTION_GESTURE_LIBRARY["ml_idle_relaxed"]

            # Rotate among explaining/speaking variants if top choice was just used
            if (
                avoid_repeat
                and self._recent_motion_gestures
                and selected.gesture_id == self._recent_motion_gestures[-1]
                and len(ranked) > 1
            ):
                selected = ranked[1]

            if not selected.is_valid():
                self._fallback_count += 1
                selected = MOTION_GESTURE_LIBRARY["ml_idle_relaxed"]

            self._recent_motion_gestures.append(selected.gesture_id)
            if len(self._recent_motion_gestures) > 6:
                self._recent_motion_gestures.pop(0)
            self._gesture_last_used_at[selected.gesture_id] = now
            self._last_gesture = selected.gesture_id
            self._last_category = selected.category
            self._last_request_id = request_id
            self._gesture_count += 1

            return GestureCommand(
                gesture_id=selected.gesture_id,
                category=selected.category.value,
                clip=selected.clip,
                loop=selected.loop,
                priority=priority.value,
                duration=selected.duration,
                hand=selected.hand,
                transition_behaviour=selected.transition_behaviour,
                request_id=request_id,
                conversation_id=conversation_id,
                turn_id=turn_id,
                blendshape_targets=dict(selected.blendshape_targets),
                expression=emotion_l,
                status=GestureCommandStatus.PLAYING.value,
                reason="motion library contextual gesture selected",
                fallback_used=False,
            )

    def select_saki_gesture(
        self,
        intent: Optional[str] = None,
        emotion: Optional[str] = None,
        query: Optional[str] = None,
        priority: object = AnimationPriority.NORMAL,
        request_id: Optional[str] = None,
        conversation_id: Optional[str] = None,
        turn_id: Optional[str] = None,
        cooldown_seconds: float = 6.0,
        avoid_repeat: bool = True,
    ) -> GestureCommand:
        """Select a verified Phase 8 SAKI_* gesture with anti-repetition and cooldowns."""
        import time

        priority = _coerce_priority(priority)
        request_id = request_id or new_gesture_request_id()
        q = (query or "").lower()
        intent_l = (intent or "").lower()
        emotion_l = (emotion or "friendly").lower()

        with self._lock:
            now = time.time()
            if conversation_id:
                if conversation_id not in self._conv_motion_history:
                    self._conv_motion_history[conversation_id] = ([], {})
                recent_list, last_used_map = self._conv_motion_history[conversation_id]
            else:
                recent_list, last_used_map = self._recent_motion_gestures, self._gesture_last_used_at
            has_explain_q = any(
                w in q
                for w in ("explain", "how does", "how do", "what is", "walk me through", "why does", "compare", "teach", "define")
            )
            has_reassure_q = any(w in q for w in ("don't worry", "it's okay", "it is okay", "reassure", "calm down", "here for you"))
            has_concern_q = any(w in q for w in ("confused", "don't understand", "frustrat", "nothing works", "unclear", "stuck"))
            has_agree_q = any(w in q for w in ("got it", "makes sense", "agreed", "thank you", "thanks"))

            if any(w in q for w in ("namaste", "vanakkam", "namaskar", "pranam")) or intent_l == "namaste":
                chosen = SAKI_GESTURE_LIBRARY["saki_greeting_namaste"]
            elif intent_l in ("think", "complex_reasoning", "coding", "debugging"):
                pool = [
                    SAKI_GESTURE_LIBRARY["saki_thinking"],
                    SAKI_GESTURE_LIBRARY["saki_thoughtful"],
                ]
                chosen = None
            elif intent_l in ("listen", "listening_posture", "encourage"):
                pool = [SAKI_GESTURE_LIBRARY["saki_listening_posture"]]
                chosen = None
            elif has_reassure_q or intent_l == "reassure" or emotion_l in ("reassuring", "overwhelmed"):
                chosen = SAKI_GESTURE_LIBRARY["saki_reassuring"]
            elif has_concern_q or intent_l in ("concern", "empathize", "emotional_support") or emotion_l in ("frustrated", "sad", "concerned", "empathetic"):
                chosen = SAKI_GESTURE_LIBRARY["saki_concerned"]
            elif emotion_l == "surprised" or intent_l in ("surprise", "surprised"):
                chosen = SAKI_GESTURE_LIBRARY["saki_surprised"]
            elif has_explain_q:
                pool = [
                    SAKI_GESTURE_LIBRARY["saki_explain_hands"],
                    SAKI_GESTURE_LIBRARY["saki_open_palm"],
                ]
                chosen = None
            elif has_agree_q or intent_l in ("agree", "acknowledge"):
                chosen = SAKI_GESTURE_LIBRARY["saki_agreement_nod"]
            else:
                chosen = None
                category = self.categorize_intent(intent, emotion)
                if intent_l not in ("listen", "think", "explain"):
                    emo_cat = self.emotion_category_override(emotion)
                    if emo_cat is not None:
                        category = emo_cat

                if category == GestureCategory.EXPLAINING:
                    pool = [
                        SAKI_GESTURE_LIBRARY["saki_open_palm"],
                        SAKI_GESTURE_LIBRARY["saki_explain_hands"],
                    ]
                elif category == GestureCategory.CONVERSATIONAL_IDLE and intent_l in ("calm", "simple_chat", "casual_chat", "chat", "default"):
                    pool = [SAKI_GESTURE_LIBRARY["saki_calm_attentive"]]
                else:
                    pool = [
                        p
                        for p in SAKI_GESTURE_LIBRARY.values()
                        if p.category == category and p.gesture_id != "saki_reassuring"
                    ]
                if not pool:
                    if category == GestureCategory.GREETING:
                        pool = [SAKI_GESTURE_LIBRARY["saki_greeting_wave"], SAKI_GESTURE_LIBRARY["saki_greeting_namaste"]]
                    elif category == GestureCategory.POINTING:
                        pool = [SAKI_GESTURE_LIBRARY["saki_emphasis_subtle"], SAKI_GESTURE_LIBRARY["saki_open_palm"]]
                    else:
                        pool = [SAKI_GESTURE_LIBRARY["saki_calm_attentive"]]

            if chosen is None:
                def _score(p: GestureProfile) -> Tuple[int, int, int, str]:
                    not_last = 1 if (not avoid_repeat or p.gesture_id not in recent_list[-2:]) else 0
                    last_t = last_used_map.get(p.gesture_id, 0.0)
                    off_cd = 1 if (cooldown_seconds <= 0 or (now - last_t) >= cooldown_seconds) else 0
                    kw_hit = 1 if (q and p.trigger_keywords and self._matches_keywords(q, p.trigger_keywords)) else 0
                    int_hit = 1 if (intent_l and p.trigger_intents and intent_l in p.trigger_intents) else 0
                    return (not_last, off_cd, kw_hit * 2 + int_hit, p.gesture_id)

                ranked = sorted(pool, key=_score, reverse=True)
                chosen = ranked[0] if ranked else SAKI_GESTURE_LIBRARY["saki_calm_attentive"]

                if (
                    avoid_repeat
                    and recent_list
                    and chosen.gesture_id == recent_list[-1]
                    and len(ranked) > 1
                ):
                    chosen = ranked[1]

            if not chosen.is_valid():
                self._fallback_count += 1
                chosen = SAKI_GESTURE_LIBRARY["saki_idle_breathing"]

            recent_list.append(chosen.gesture_id)
            if len(recent_list) > 6:
                recent_list.pop(0)
            last_used_map[chosen.gesture_id] = now
            if conversation_id:
                self._recent_motion_gestures.append(chosen.gesture_id)
                if len(self._recent_motion_gestures) > 6:
                    self._recent_motion_gestures.pop(0)
                self._gesture_last_used_at[chosen.gesture_id] = now
            self._last_gesture = chosen.gesture_id
            self._last_category = chosen.category
            self._last_request_id = request_id
            self._gesture_count += 1

            return GestureCommand(
                gesture_id=chosen.gesture_id,
                category=chosen.category.value,
                clip=chosen.clip,
                loop=chosen.loop,
                priority=priority.value,
                duration=chosen.duration,
                hand=chosen.hand,
                transition_behaviour=chosen.transition_behaviour,
                request_id=request_id,
                conversation_id=conversation_id,
                turn_id=turn_id,
                blendshape_targets=dict(chosen.blendshape_targets),
                expression=emotion_l,
                status=GestureCommandStatus.PLAYING.value,
                reason="SAKI candidate contextual gesture selected",
                fallback_used=False,
            )

    def reset_to_neutral(
        self,
        request_id: Optional[str] = None,
        conversation_id: Optional[str] = None,
        turn_id: Optional[str] = None,
    ) -> GestureCommand:
        """Return a neutral-idle gesture command (conversation end / safety)."""
        request_id = request_id or new_gesture_request_id()
        profile = GESTURE_BY_ID["neutral_idle"]
        with self._lock:
            self._last_gesture = "neutral_idle"
            self._last_category = GestureCategory.NEUTRAL
            self._last_request_id = request_id
        return GestureCommand(
            gesture_id="neutral_idle",
            category="neutral",
            clip="LIB_idle",
            loop=True,
            priority=AnimationPriority.NORMAL.value,
            duration=0.0,
            hand="none",
            transition_behaviour="return to neutral idle pose",
            request_id=request_id,
            conversation_id=conversation_id,
            turn_id=turn_id,
            blendshape_targets={"Smile": 0.15},
            expression="neutral",
            status=GestureCommandStatus.PLAYING.value,
            reason="returned to neutral",
        )


# Phase 5B/5C verified motion-library gesture profiles (excluding rejected clips).
MOTION_GESTURE_LIBRARY: Dict[str, GestureProfile] = {
    "ml_idle_relaxed": GestureProfile(
        gesture_id="ml_idle_relaxed",
        category=GestureCategory.NEUTRAL,
        clip="ML_idle_relaxed",
        loop=True,
        priority=AnimationPriority.NORMAL,
        duration=3.0,
        hand="none",
        transition_behaviour="seamless relaxed standing idle loop",
        fallback="LIB_idle",
        trigger_intents=("idle", "neutral_standing"),
        trigger_keywords=(),
        blendshape_targets={"Smile": 0.16},
        description="Verified Phase 5B relaxed standing idle.",
    ),
    "ml_idle_weight_shift": GestureProfile(
        gesture_id="ml_idle_weight_shift",
        category=GestureCategory.CONVERSATIONAL_IDLE,
        clip="ML_idle_weight_shift",
        loop=True,
        priority=AnimationPriority.LOW,
        duration=3.0,
        hand="none",
        transition_behaviour="subtle standing weight shift variation",
        fallback="LIB_idle_shift",
        trigger_intents=("idle_variation", "weight_shift"),
        trigger_keywords=(),
        blendshape_targets={"Smile": 0.16},
        description="Verified Phase 5B subtle weight shift.",
    ),
    "ml_open_palm_conversation": GestureProfile(
        gesture_id="ml_open_palm_conversation",
        category=GestureCategory.EXPLAINING,
        clip="ML_open_palm_conversation",
        loop=False,
        priority=AnimationPriority.NORMAL,
        duration=3.0,
        hand="both",
        transition_behaviour="one-shot open palm explanation with smooth idle recovery",
        fallback="LIB_communication_explain",
        trigger_intents=("explain", "chat", "default", "open_palm_explain"),
        trigger_keywords=("explain", "tell me", "walk me through", "how", "what is"),
        blendshape_targets={"Smile": 0.28, "BrowUp": 0.08},
        description="Expressive asymmetric open-palm conversational gesture.",
    ),
    "ml_explain_hands": GestureProfile(
        gesture_id="ml_explain_hands",
        category=GestureCategory.EXPLAINING,
        clip="ML_explain_hands",
        loop=False,
        priority=AnimationPriority.NORMAL,
        duration=3.0,
        hand="both",
        transition_behaviour="one-shot balanced two-hand explanation",
        fallback="LIB_communication_explain",
        trigger_intents=("explain", "two_hand_explanation", "code_implementation"),
        trigger_keywords=("detailed", "architecture", "step by step", "compare", "show me"),
        blendshape_targets={"Smile": 0.24, "BrowUp": 0.10},
        description="Balanced two-hand conversational explanation.",
    ),
    "ml_chatting_expressive": GestureProfile(
        gesture_id="ml_chatting_expressive",
        category=GestureCategory.EXPLAINING,
        clip="ML_chatting_expressive",
        loop=False,
        priority=AnimationPriority.NORMAL,
        duration=3.0,
        hand="both",
        transition_behaviour="one-shot lively expressive chat with subtle stance shift",
        fallback="LIB_communication_explain",
        trigger_intents=("chat", "casual_chat", "story"),
        trigger_keywords=("awesome", "cool", "hey", "nice", "excited", "fun"),
        blendshape_targets={"Smile": 0.34, "Happy": 0.18},
        description="Lively expressive standing conversation.",
    ),
    "ml_emphasis_point": GestureProfile(
        gesture_id="ml_emphasis_point",
        category=GestureCategory.EMPHASIZING,
        clip="ML_emphasis_point",
        loop=False,
        priority=AnimationPriority.NORMAL,
        duration=3.0,
        hand="right",
        transition_behaviour="raised right hand emphasis beat with smooth return",
        fallback="LIB_communication_point",
        trigger_intents=("emphasize", "point", "point_forward"),
        trigger_keywords=("important", "key point", "crucial", "remember", "notice", "this one"),
        blendshape_targets={"Smile": 0.20, "BrowUp": 0.14},
        description="Clear right-hand emphasis/point gesture.",
    ),
    "ml_acknowledgement": GestureProfile(
        gesture_id="ml_acknowledgement",
        category=GestureCategory.ACKNOWLEDGING,
        clip="ML_acknowledgement",
        loop=False,
        priority=AnimationPriority.NORMAL,
        duration=2.5,
        hand="both",
        transition_behaviour="two-hand warm conversational acknowledgement",
        fallback="LIB_communication_thumbsup",
        trigger_intents=("acknowledge", "greet", "affirm"),
        trigger_keywords=("got it", "thanks", "thank you", "perfect", "great", "good job", "hello", "hi"),
        blendshape_targets={"Smile": 0.38, "Happy": 0.22, "BrowUp": 0.08},
        description="Warm conversational acknowledgement.",
    ),
    "ml_gentle_nod": GestureProfile(
        gesture_id="ml_gentle_nod",
        category=GestureCategory.CONVERSATIONAL_IDLE,
        clip="ML_gentle_nod",
        loop=True,
        priority=AnimationPriority.NORMAL,
        duration=2.5,
        hand="head",
        transition_behaviour="attentive looping nod while listening",
        fallback="LIB_listening_nod",
        trigger_intents=("listen", "encourage"),
        trigger_keywords=("listen", "hear me out"),
        blendshape_targets={"Smile": 0.22, "BrowUp": 0.14},
        description="Attentive gentle listening nod.",
    ),
    "ml_thinking_look": GestureProfile(
        gesture_id="ml_thinking_look",
        category=GestureCategory.THINKING,
        clip="ML_thinking_look",
        loop=False,
        priority=AnimationPriority.NORMAL,
        duration=3.0,
        hand="none",
        transition_behaviour="reflective look-aside during reasoning",
        fallback="LIB_thinking",
        trigger_intents=("think", "complex_reasoning", "coding", "debugging"),
        trigger_keywords=("why", "analyze", "think", "debug", "reason"),
        blendshape_targets={"Thinking": 0.32, "BrowDown": 0.16, "Smile": 0.0},
        description="Reflective thinking look.",
    ),
    "ml_head_turn": GestureProfile(
        gesture_id="ml_head_turn",
        category=GestureCategory.CONVERSATIONAL_IDLE,
        clip="ML_head_turn",
        loop=False,
        priority=AnimationPriority.LOW,
        duration=3.0,
        hand="none",
        transition_behaviour="subtle curious head turn and glance reaction",
        fallback="LIB_idle_shift",
        trigger_intents=("curious", "surprised", "proactive_glance"),
        trigger_keywords=(),
        blendshape_targets={"BrowUp": 0.18, "Smile": 0.16},
        description="Subtle curious head turn reaction.",
    ),
    "ml_standing_transition": GestureProfile(
        gesture_id="ml_standing_transition",
        category=GestureCategory.CONVERSATIONAL_IDLE,
        clip="ML_standing_transition",
        loop=False,
        priority=AnimationPriority.LOW,
        duration=3.0,
        hand="none",
        transition_behaviour="subtle relaxed posture settle",
        fallback="LIB_idle",
        trigger_intents=("settle", "standing_transition"),
        trigger_keywords=(),
        blendshape_targets={"Smile": 0.15},
        description="Natural relaxed standing posture settle.",
    ),
}


# Phase 8 candidate SAKI_* gesture library (verified 25-clip library).
SAKI_GESTURE_LIBRARY: Dict[str, GestureProfile] = {
    "saki_idle_breathing": GestureProfile(
        gesture_id="saki_idle_breathing",
        category=GestureCategory.NEUTRAL,
        clip="SAKI_idle_breathing",
        loop=True,
        priority=AnimationPriority.LOW,
        duration=4.5,
        hand="none",
        transition_behaviour="seamless standing breathing loop",
        fallback="LIB_idle",
        trigger_intents=("idle", "neutral_standing"),
        trigger_keywords=(),
        blendshape_targets={"Smile": 0.16},
        description="Primary Phase 8 standing idle breathing.",
    ),
    "saki_calm_attentive": GestureProfile(
        gesture_id="saki_calm_attentive",
        category=GestureCategory.CONVERSATIONAL_IDLE,
        clip="SAKI_calm_attentive",
        loop=True,
        priority=AnimationPriority.LOW,
        duration=4.0,
        hand="none",
        transition_behaviour="poised calm attentive interaction stance",
        fallback="LIB_idle",
        trigger_intents=("calm", "calm_attentive"),
        trigger_keywords=("calm", "steady", "okay"),
        blendshape_targets={"Smile": 0.18, "BrowUp": 0.06},
        description="Poised calm attentive standing stance.",
    ),
    "saki_open_palm": GestureProfile(
        gesture_id="saki_open_palm",
        category=GestureCategory.EXPLAINING,
        clip="SAKI_open_palm",
        loop=False,
        priority=AnimationPriority.NORMAL,
        duration=3.0,
        hand="both",
        transition_behaviour="one-shot conversational open palm then return to state hold",
        fallback="LIB_communication_explain",
        trigger_intents=("explain", "chat", "default", "open_palm_explain"),
        trigger_keywords=("explain", "tell me", "walk me through", "how", "what is"),
        blendshape_targets={"Smile": 0.28, "BrowUp": 0.08},
        description="Natural open-palm conversational explanation.",
    ),
    "saki_explain_hands": GestureProfile(
        gesture_id="saki_explain_hands",
        category=GestureCategory.EXPLAINING,
        clip="SAKI_explain_hands",
        loop=False,
        priority=AnimationPriority.NORMAL,
        duration=3.25,
        hand="both",
        transition_behaviour="one-shot balanced two-hand explanation",
        fallback="LIB_communication_explain",
        trigger_intents=("explain", "two_hand_explanation", "code_implementation"),
        trigger_keywords=("detailed", "architecture", "step by step", "compare", "show me"),
        blendshape_targets={"Smile": 0.26, "BrowUp": 0.08},
        description="Expressive conversational explanation with hands.",
    ),
    "saki_emphasis_subtle": GestureProfile(
        gesture_id="saki_emphasis_subtle",
        category=GestureCategory.POINTING,
        clip="SAKI_emphasis_subtle",
        loop=False,
        priority=AnimationPriority.NORMAL,
        duration=2.667,
        hand="right",
        transition_behaviour="one-shot subtle emphasis beat (standing-only hip sway)",
        fallback="LIB_communication_point",
        trigger_intents=("emphasize", "point", "point_forward", "emphasis_subtle"),
        trigger_keywords=("important", "key point", "crucial", "remember", "notice", "this one"),
        blendshape_targets={"Smile": 0.20, "BrowUp": 0.12},
        description="Subtle standing conversational emphasis gesture.",
    ),
    "saki_agreement_nod": GestureProfile(
        gesture_id="saki_agreement_nod",
        category=GestureCategory.ACKNOWLEDGING,
        clip="SAKI_agreement_nod",
        loop=False,
        priority=AnimationPriority.NORMAL,
        duration=2.25,
        hand="head",
        transition_behaviour="one-shot clear affirmative nod",
        fallback="LIB_communication_thumbsup",
        trigger_intents=("acknowledge", "agree", "agreement_nod"),
        trigger_keywords=("got it", "thanks", "thank you", "perfect", "great", "good job", "yes"),
        blendshape_targets={"Smile": 0.36, "Happy": 0.16, "BrowUp": 0.08},
        description="Warm affirmative agreement nod.",
    ),
    "saki_listening_posture": GestureProfile(
        gesture_id="saki_listening_posture",
        category=GestureCategory.CONVERSATIONAL_IDLE,
        clip="SAKI_listening_posture",
        loop=True,
        priority=AnimationPriority.NORMAL,
        duration=4.0,
        hand="none",
        transition_behaviour="attentive listening loop with eye gaze headroom",
        fallback="LIB_listening_nod",
        trigger_intents=("listen", "encourage", "listening_posture"),
        trigger_keywords=("listen", "hear me out", "are you listening"),
        blendshape_targets={"Smile": 0.20, "BrowUp": 0.14},
        description="Primary attentive listening posture.",
    ),
    "saki_gentle_nod": GestureProfile(
        gesture_id="saki_gentle_nod",
        category=GestureCategory.CONVERSATIONAL_IDLE,
        clip="SAKI_gentle_nod",
        loop=False,
        priority=AnimationPriority.NORMAL,
        duration=2.5,
        hand="head",
        transition_behaviour="subtle acknowledgement nod returning to listening posture",
        fallback="LIB_listening_nod",
        trigger_intents=("gentle_nod",),
        trigger_keywords=(),
        blendshape_targets={"Smile": 0.22, "BrowUp": 0.12},
        description="Gentle listening acknowledgement nod.",
    ),
    "saki_thinking": GestureProfile(
        gesture_id="saki_thinking",
        category=GestureCategory.THINKING,
        clip="SAKI_thinking",
        loop=True,
        priority=AnimationPriority.NORMAL,
        duration=3.25,
        hand="none",
        transition_behaviour="contemplative thinking loop",
        fallback="LIB_thinking",
        trigger_intents=("think", "complex_reasoning", "coding", "debugging"),
        trigger_keywords=("why", "analyze", "think", "debug", "reason"),
        blendshape_targets={"Thinking": 0.34, "BrowDown": 0.18, "Smile": 0.0},
        description="Primary thinking pose.",
    ),
    "saki_thoughtful": GestureProfile(
        gesture_id="saki_thoughtful",
        category=GestureCategory.THINKING,
        clip="SAKI_thoughtful",
        loop=True,
        priority=AnimationPriority.LOW,
        duration=3.75,
        hand="none",
        transition_behaviour="reflective thoughtful loop",
        fallback="LIB_thinking",
        trigger_intents=("thoughtful", "reflective"),
        trigger_keywords=("reflect", "consider", "ponder"),
        blendshape_targets={"Thinking": 0.26, "Smile": 0.10},
        description="Thoughtful reflective posture.",
    ),
    "saki_reassuring": GestureProfile(
        gesture_id="saki_reassuring",
        category=GestureCategory.EXPLAINING,
        clip="SAKI_reassuring",
        loop=False,
        priority=AnimationPriority.NORMAL,
        duration=3.0,
        hand="both",
        transition_behaviour="one-shot warm reassuring gesture",
        fallback="LIB_communication_explain",
        trigger_intents=("reassure", "reassuring"),
        trigger_keywords=("don't worry", "it's okay", "reassure", "calm down"),
        blendshape_targets={"Smile": 0.34, "Happy": 0.16, "BrowUp": 0.08},
        description="Warm comforting reassurance gesture.",
    ),
    "saki_concerned": GestureProfile(
        gesture_id="saki_concerned",
        category=GestureCategory.NEUTRAL,
        clip="SAKI_concerned",
        loop=False,
        priority=AnimationPriority.NORMAL,
        duration=3.5,
        hand="both",
        transition_behaviour="one-shot empathetic concerned reaction",
        fallback="LIB_idle",
        trigger_intents=("concern", "concerned", "empathize"),
        trigger_keywords=("sorry", "worried", "concerned", "unfortunate"),
        blendshape_targets={"Sad": 0.22, "BrowDown": 0.24, "Smile": 0.0},
        description="Empathetic concerned reaction.",
    ),
    "saki_surprised": GestureProfile(
        gesture_id="saki_surprised",
        category=GestureCategory.GREETING,
        clip="SAKI_surprised",
        loop=False,
        priority=AnimationPriority.HIGH,
        duration=2.25,
        hand="both",
        transition_behaviour="one-shot reactive surprise recoil",
        fallback="LIB_idle_shift",
        trigger_intents=("surprise", "surprised"),
        trigger_keywords=("wow", "really", "unexpected", "surprise"),
        blendshape_targets={"Surprise": 0.36, "BrowUp": 0.34, "Smile": 0.04},
        description="Reactive surprise gesture.",
    ),
    "saki_greeting_wave": GestureProfile(
        gesture_id="saki_greeting_wave",
        category=GestureCategory.GREETING,
        clip="SAKI_greeting_wave",
        loop=False,
        priority=AnimationPriority.HIGH,
        duration=2.833,
        hand="left",
        transition_behaviour="one-shot warm greeting wave",
        fallback="LIB_greeting_wave",
        trigger_intents=("greet", "wave"),
        trigger_keywords=("hello", "hi", "hey", "good morning", "good evening"),
        blendshape_targets={"Smile": 0.38, "Happy": 0.18, "BrowUp": 0.08},
        description="Natural raised-hand greeting wave.",
    ),
    "saki_greeting_namaste": GestureProfile(
        gesture_id="saki_greeting_namaste",
        category=GestureCategory.GREETING,
        clip="SAKI_greeting_namaste",
        loop=False,
        priority=AnimationPriority.HIGH,
        duration=3.75,
        hand="both",
        transition_behaviour="one-shot cultural namaste palm greeting",
        fallback="LIB_greeting_namaste",
        trigger_intents=("namaste", "namaste_approach"),
        trigger_keywords=("namaste", "vanakkam", "namaskar", "pranam"),
        blendshape_targets={"Smile": 0.44, "Happy": 0.22, "BrowUp": 0.10},
        description="Symmetric namaste palm greeting.",
    ),
}

# Module-level singleton, matching existing service conventions.
gesture_coordinator = GestureCoordinator()
