"""
Saki Semantic Behavior Planner & Action Resolver
Translates LLM intent, emotional state, and conversational context
into deterministic 3D behavior commands, animation clips, and facial blend shapes.
"""

import re
import time
import threading
from typing import Dict, Any, Optional, List
from backend.core.config import settings
from backend.models.behavior_schemas import SakiBehaviorCommandSchema, BehaviorQueueStatusSchema

# -----------------------------------------------------------------------------
# SEMANTIC ACTION REGISTRY (Legacy LIB_* + SAKI_* unified mappings)
# -----------------------------------------------------------------------------
ANIMATION_CLIP_REGISTRY: Dict[str, str] = {
    # Explaining & Inviting
    "open_palm_explain": "LIB_communication_explain",
    "two_hand_explanation": "LIB_communication_explain",
    "one_hand_emphasis": "LIB_communication_explain",
    "open_palm_invite": "LIB_communication_explain",
    "point_to_reference": "LIB_communication_point",
    "point_forward": "LIB_communication_point",
    "thumbs_up": "LIB_communication_thumbsup",

    # Greetings / Reverence
    "namaste": "LIB_namaste_hold",
    "namaste_approach": "LIB_greeting_namaste",
    "brief_wave": "LIB_greeting_wave",
    "wave": "LIB_greeting_wave",

    # Thinking
    "thinking_pose": "LIB_thinking",
    "thinking_chin": "LIB_thinking",
    "look_up_thinking": "LIB_thinking",
    "reflective_pause": "LIB_thinking",

    # Listening & Acknowledgment
    "attentive_listening": "LIB_listening_nod",
    "listening_posture": "SAKI_listening_posture",
    "subtle_nod": "LIB_listening_nod",
    "gentle_nod": "LIB_listening_nod",
    "agreement_nod": "SAKI_agreement_nod",
    "double_nod": "LIB_listening_nod",
    "curious_head_tilt": "LIB_listening_nod",

    # Posture / Idle
    "weight_shift_left": "LIB_idle_shift",
    "weight_shift_right": "LIB_idle_shift",
    "neutral_standing": "LIB_idle",
    "idle": "LIB_idle",
    "posture_adjust": "SAKI_posture_adjust",
    "subtle_head_look": "SAKI_subtle_head_look",
    "relaxed_hands": "SAKI_relaxed_hands",

    # Emotional / Relational
    "reassuring": "SAKI_reassuring",
    "concerned": "SAKI_concerned",
    "surprised": "SAKI_surprised",
    "thoughtful": "SAKI_thoughtful",
    "calm_attentive": "SAKI_calm_attentive",
    "emphasis_subtle": "SAKI_emphasis_subtle",

    # Seated Postures & Transitions
    "sitting_down": "LIB_sitting_down",
    "sit_down": "LIB_sitting_down",
    "sitting_idle": "LIB_sitting_idle",
    "seated_rest": "LIB_sitting_idle",
    "standing_up": "LIB_standing_up",
    "stand_up": "LIB_standing_up",

    # Manipulation & Object Interaction
    "reach": "LIB_reach",
    "reach_forward": "LIB_reach",
    "reach_object": "LIB_reach",
    "pickup_place": "LIB_pickup_place",
    "pick_up": "LIB_pickup_place",
    "manipulate_object": "LIB_pickup_place",

    # Locomotion & Deceleration
    "walk": "LIB_walk",
    "locomotion": "LIB_walk",
    "walk_to_stop": "LIB_stop",
    "stop": "LIB_stop",
    "turning": "LIB_turning",
    "turn_left": "LIB_turning",
    "turn_right": "LIB_turning",
}

# Candidate GLB SAKI_* Semantic Registry (25 verified clips)
SAKI_ANIMATION_CLIP_REGISTRY: Dict[str, str] = {
    # Greetings
    "wave": "SAKI_greeting_wave",
    "brief_wave": "SAKI_greeting_wave",
    "namaste": "SAKI_greeting_namaste",
    "namaste_approach": "SAKI_greeting_namaste",
    # Conversation & Explanation
    "open_palm_explain": "SAKI_open_palm",
    "open_palm_invite": "SAKI_open_palm",
    "two_hand_explanation": "SAKI_explain_hands",
    "explain_hands": "SAKI_explain_hands",
    "one_hand_emphasis": "SAKI_emphasis_subtle",
    "emphasis_subtle": "SAKI_emphasis_subtle",
    "point_to_reference": "SAKI_emphasis_subtle",
    "point_forward": "SAKI_emphasis_subtle",
    # Agreement & Listening
    "agreement_nod": "SAKI_agreement_nod",
    "thumbs_up": "SAKI_agreement_nod",
    "acknowledge": "SAKI_agreement_nod",
    "listening_posture": "SAKI_listening_posture",
    "attentive_listening": "SAKI_listening_posture",
    "gentle_nod": "SAKI_gentle_nod",
    "subtle_nod": "SAKI_gentle_nod",
    "double_nod": "SAKI_agreement_nod",
    "curious_head_tilt": "SAKI_listening_posture",
    # Thinking & Emotional
    "thinking_pose": "SAKI_thinking",
    "thinking_chin": "SAKI_thinking",
    "look_up_thinking": "SAKI_thinking",
    "reflective_pause": "SAKI_thoughtful",
    "thoughtful": "SAKI_thoughtful",
    "reassuring": "SAKI_reassuring",
    "concerned": "SAKI_concerned",
    "surprised": "SAKI_surprised",
    "calm_attentive": "SAKI_calm_attentive",
    # Idle & Posture
    "idle": "SAKI_idle_breathing",
    "neutral_standing": "SAKI_idle_breathing",
    "weight_shift_left": "SAKI_idle_weight_shift",
    "weight_shift_right": "SAKI_idle_weight_shift",
    "posture_adjust": "SAKI_posture_adjust",
    "subtle_head_look": "SAKI_subtle_head_look",
    "relaxed_hands": "SAKI_relaxed_hands",
    # Seated, Walk & Turn
    "sitting_down": "SAKI_sit_down",
    "sit_down": "SAKI_sit_down",
    "sitting_idle": "SAKI_sit_idle",
    "seated_rest": "SAKI_sit_idle",
    "standing_up": "SAKI_stand_up",
    "stand_up": "SAKI_stand_up",
    "walk": "SAKI_walk",
    "locomotion": "SAKI_walk",
    "walk_to_stop": "SAKI_walk_stop",
    "stop": "SAKI_walk_stop",
    "turning": "SAKI_turning",
    "turn_left": "SAKI_turning",
    "turn_right": "SAKI_turning",
    # Legacy fallbacks if requested
    "reach": "SAKI_open_palm",
    "pickup_place": "SAKI_open_palm",
}

for _saki_name in set(SAKI_ANIMATION_CLIP_REGISTRY.values()):
    ANIMATION_CLIP_REGISTRY.setdefault(_saki_name, _saki_name)
    SAKI_ANIMATION_CLIP_REGISTRY.setdefault(_saki_name, _saki_name)

# Facial Expression Target Weights
FACIAL_EXPRESSION_PRESETS: Dict[str, Dict[str, float]] = {
    "neutral": {"Smile": 0.0, "BrowUp": 0.0, "BrowDown": 0.0},
    "friendly_smile": {"Smile": 0.32, "BrowUp": 0.05},
    "warm_smile": {"Smile": 0.45, "BrowUp": 0.10},
    "thinking_brow": {"Smile": 0.0, "BrowDown": 0.25, "Thinking": 0.35},
    "surprised": {"Smile": 0.0, "Surprise": 0.40, "BrowUp": 0.40},
    "concerned": {"Smile": 0.0, "BrowDown": 0.30, "Sad": 0.25},
    "reassuring_expression": {"Smile": 0.28, "Happy": 0.14, "BrowUp": 0.08},
    "calm_attentive": {"Smile": 0.18, "BrowUp": 0.06},
}

# Conversational restraint & gesture frequency constants (seconds)
DEFAULT_MIN_GESTURE_INTERVAL_SEC = 4.5
DEFAULT_PER_GESTURE_COOLDOWN_SEC = 9.0
EXPRESSIVE_EXPLAIN_POOL = ("open_palm_explain", "two_hand_explanation", "emphasis_subtle")


EXPLANATORY_TASK_TYPES = {
    "explain",
    "code_implementation",
    "concept_learning",
    "general_reasoning",
    "coding_task",
    "visual_coding_task",
    "visual_reasoning",
    "information_request",
    "rag_retrieval",
    "web_research",
    "mixed_support_practical",
}

THINKING_TASK_TYPES = {"think", "complex_reasoning", "coding", "debugging"}

GREETING_WORDS_RE = re.compile(
    r"\b(hello|hi|hey|namaste|vanakkam|namaskar|pranam|good morning|good afternoon|good evening)\b"
)
EXPLAIN_PHRASE_RE = re.compile(
    r"\b(explain|tell me|show me|what is|what are|how does|how do|how is|walk me through|teach me|define|difference between|compare|why does|why do)\b"
)
EXPLICIT_EXPLAIN_VERB_RE = re.compile(
    r"\b(explain|teach me|walk me through|elaborate|how does|how do|define|difference between|compare)\b"
)
FOLLOWUP_PHRASE_RE = re.compile(
    r"\b(simpler|example|clarify|elaborate|more detail|what happens next|how about|and why|tell me more)\b"
)
CONFUSION_PHRASE_RE = re.compile(
    r"\b(confused|confusing|don't understand|do not understand|didn't understand|did not understand|unclear|makes no sense|lost me|what do you mean)\b"
)
FRUSTRATION_PHRASE_RE = re.compile(
    r"\b(frustrat\w*|annoy\w*|nothing works|nothing is working|broken|stuck|ugh|tired of this|so hard)\b"
)
REASSURANCE_PHRASE_RE = re.compile(
    r"\b(don't worry|do not worry|it's okay|it is okay|reassure|here for you|no worries|we got this|anxious|overwhelmed|scared|nervous)\b"
)


class BehaviorPlanner:
    def __init__(
        self,
        prefer_saki_library: Optional[bool] = None,
        min_gesture_interval: float = DEFAULT_MIN_GESTURE_INTERVAL_SEC,
        per_gesture_cooldown: float = DEFAULT_PER_GESTURE_COOLDOWN_SEC,
    ):
        self._lock = threading.Lock()
        self._prefer_saki_library = (
            bool(settings.use_saki_animation_library)
            if prefer_saki_library is None
            else bool(prefer_saki_library)
        )
        self._min_gesture_interval = min_gesture_interval
        self._per_gesture_cooldown = per_gesture_cooldown
        self._gesture_last_played_at: Dict[str, float] = {}
        self._last_expressive_at: float = 0.0
        self._conv_state: Dict[str, Dict[str, Any]] = {}
        default_idle_clip = "SAKI_idle_breathing" if self._prefer_saki_library else "LIB_idle"
        self._current_command = SakiBehaviorCommandSchema(
            intent="idle",
            emotion="neutral",
            expression="neutral",
            gaze="user",
            head_action="none",
            gesture="none",
            posture="neutral_standing",
            gesture_intensity=0.0,
            duration=4.0,
            priority="normal",
            resolved_clip=default_idle_clip,
            blendshape_targets={"Smile": 0.0},
        )
        self._current_state = "IDLE"
        self._history: List[str] = []
        self._last_gesture = "none"

    def _get_conv_state(self, conversation_id: str) -> Dict[str, Any]:
        cid = conversation_id or "default-session"
        if cid not in self._conv_state:
            self._conv_state[cid] = {
                "last_expressive_at": 0.0,
                "gesture_last_played_at": {},
                "last_gesture": "none",
            }
        return self._conv_state[cid]

    def set_prefer_saki_library(self, enabled: bool) -> None:
        with self._lock:
            self._prefer_saki_library = bool(enabled)

    def resolve_clip(self, gesture: str, use_saki: Optional[bool] = None) -> str:
        prefer_saki = self._prefer_saki_library if use_saki is None else use_saki
        if prefer_saki:
            if gesture in SAKI_ANIMATION_CLIP_REGISTRY:
                return SAKI_ANIMATION_CLIP_REGISTRY[gesture]
        return ANIMATION_CLIP_REGISTRY.get(
            gesture,
            "SAKI_idle_breathing" if prefer_saki else "LIB_idle",
        )

    def _pick_non_repeating_explain(self, now: float, state: Optional[Dict[str, Any]] = None) -> str:
        last_g = state["last_gesture"] if state is not None else self._last_gesture
        played_map = state["gesture_last_played_at"] if state is not None else self._gesture_last_played_at
        candidates = [
            g for g in EXPRESSIVE_EXPLAIN_POOL
            if g != last_g
            and (now - played_map.get(g, 0.0)) >= self._per_gesture_cooldown
        ]
        if candidates:
            return candidates[0]
        fallback = [g for g in EXPRESSIVE_EXPLAIN_POOL if g != last_g]
        return fallback[0] if fallback else "open_palm_explain"

    def plan_behavior(
        self,
        query: str,
        intent: Optional[str] = None,
        emotion: str = "friendly",
        tone: str = "warm_collaborative",
        is_greeting: bool = False,
        now: Optional[float] = None,
        use_saki: Optional[bool] = None,
        conversation_id: str = "default-session",
    ) -> SakiBehaviorCommandSchema:
        """
        Determines semantic body language based on conversational intent and emotion.
        Enforces anti-repetition, per-gesture cooldowns, and gesture frequency moderation
        per conversation session so calm/routine sentences do not trigger constant performances.
        """
        ts = time.time() if now is None else float(now)
        q_lower = (query or "").lower()
        emo_l = (emotion or "friendly").lower()
        intent_l = (intent or "").lower()
        head_act = "none"
        posture = "neutral_standing"
        intensity = 0.65

        with self._lock:
            state = self._get_conv_state(conversation_id)
            last_expr_at = state["last_expressive_at"]
            last_g = state["last_gesture"]

            on_global_cooldown = (
                last_expr_at > 0.0
                and (ts - last_expr_at) < self._min_gesture_interval
            )
            has_explain_cue = bool(EXPLAIN_PHRASE_RE.search(q_lower))
            has_explicit_explain_verb = bool(EXPLICIT_EXPLAIN_VERB_RE.search(q_lower))
            has_followup_cue = bool(FOLLOWUP_PHRASE_RE.search(q_lower))
            has_confusion_cue = bool(CONFUSION_PHRASE_RE.search(q_lower))
            has_frustration_cue = bool(FRUSTRATION_PHRASE_RE.search(q_lower))
            has_reassurance_cue = bool(REASSURANCE_PHRASE_RE.search(q_lower))
            has_namaste_cue = any(w in q_lower for w in ["namaste", "vanakkam", "namaskar", "pranam"])
            has_greeting_cue = bool(GREETING_WORDS_RE.search(q_lower))
            pure_greeting = (is_greeting or intent_l == "greet" or has_greeting_cue) and not (
                has_explain_cue or has_followup_cue or has_confusion_cue or has_frustration_cue or has_reassurance_cue
            ) and len(q_lower.split()) <= 6

            # 1. High-priority Greetings & Namaste (allow Namaste questions unless explicit explain verb is present)
            if has_namaste_cue and not has_explicit_explain_verb:
                selected_gesture = "namaste"
                selected_intent = "greet"
                selected_expr = "warm_smile"
                head_act = "gentle_nod"
                duration = 3.5
                priority = "high"
            elif pure_greeting:
                selected_gesture = "wave" if last_g != "wave" else "namaste"
                selected_intent = "greet"
                selected_expr = "friendly_smile"
                head_act = "gentle_nod"
                duration = 2.8
                priority = "high"

            # 2. High-priority Postural Transitions (Sit / Stand)
            elif any(w in q_lower for w in ["sit down", "take a seat", "please sit", "be seated"]):
                selected_gesture = "sitting_down"
                selected_intent = "posture_change"
                selected_expr = "friendly_smile"
                head_act = "gentle_nod"
                posture = "seated_rest"
                duration = 2.8
                priority = "high"
            elif any(w in q_lower for w in ["stand up", "please stand", "on your feet"]):
                selected_gesture = "standing_up"
                selected_intent = "posture_change"
                selected_expr = "friendly_smile"
                head_act = "gentle_nod"
                duration = 2.8
                priority = "high"

            # 3. Manipulation & Locomotion (explicit physical intents; avoid 'walk me through' false match)
            elif any(w in q_lower for w in ["reach for", "take this", "grab that", "reach"]):
                selected_gesture = "reach"
                selected_intent = "manipulate"
                selected_expr = "friendly_smile"
                duration = 2.2
                priority = "normal"
            elif any(w in q_lower for w in ["pick up", "place down", "move this", "set down"]):
                selected_gesture = "pickup_place"
                selected_intent = "manipulate"
                selected_expr = "friendly_smile"
                duration = 2.6
                priority = "normal"
            elif not has_explain_cue and (
                re.search(r"\b(walk over|walk forward|step forward|take a walk)\b", q_lower)
                or q_lower.strip() == "walk"
                or q_lower.strip().startswith("walk ")
                and not q_lower.strip().startswith("walk me through")
            ):
                selected_gesture = "walk"
                selected_intent = "locomotion"
                selected_expr = "friendly_smile"
                duration = 2.5
                priority = "normal"
            elif re.search(r"\b(stop|halt|stay there)\b", q_lower) and not has_explain_cue:
                selected_gesture = "walk_to_stop"
                selected_intent = "locomotion"
                selected_expr = "friendly_smile"
                head_act = "gentle_nod"
                duration = 1.8
                priority = "high"
            elif re.search(r"\b(turn around|turn left|turn right)\b", q_lower) or q_lower.strip() == "turn":
                selected_gesture = "turning"
                selected_intent = "locomotion"
                selected_expr = "friendly_smile"
                duration = 2.2
                priority = "normal"

            # 4. Reactive & Emotional (Surprise, Reassurance, Confusion/Frustration/Concern)
            elif emo_l == "surprised" or intent_l == "surprise" or any(w in q_lower for w in ["wow", "whoa", "unexpected", "surprise"]):
                selected_gesture = "surprised"
                selected_intent = "react"
                selected_expr = "surprised"
                duration = 2.25
                priority = "high"
            elif (
                emo_l in ("reassuring", "overwhelmed")
                or intent_l == "reassure"
                or has_reassurance_cue
            ):
                selected_gesture = "reassuring"
                selected_intent = "reassure"
                selected_expr = "reassuring_expression"
                head_act = "gentle_nod"
                duration = 3.0
                priority = "normal"
            elif (
                emo_l in ("concerned", "sad", "frustrated", "stressed", "empathetic")
                or intent_l in ("concern", "emotional_support")
                or has_frustration_cue
                or has_confusion_cue
            ):
                selected_gesture = "concerned"
                selected_intent = "empathize"
                selected_expr = "concerned"
                head_act = "gentle_nod"
                duration = 3.2
                priority = "normal"

            # 5. Agreement & Acknowledgment
            elif intent_l in ("agree", "acknowledge") or any(
                w in q_lower for w in ["got it", "understood", "makes sense", "great", "awesome", "perfect", "good job", "thanks", "thank you", "agreed"]
            ):
                selected_gesture = "agreement_nod" if self._last_gesture != "agreement_nod" else "gentle_nod"
                selected_intent = "acknowledge"
                selected_expr = "warm_smile"
                head_act = "double_nod"
                duration = 2.25
                priority = "normal"

            # 6. Thinking & Analysis
            elif intent_l in THINKING_TASK_TYPES or emo_l == "thoughtful":
                selected_gesture = "thoughtful" if self._last_gesture == "thinking_pose" else "thinking_pose"
                selected_intent = "think"
                selected_expr = "thinking_brow"
                head_act = "curious_tilt"
                duration = 3.25
                priority = "normal"

            # 7. Active Listening
            elif intent_l in ("listen", "encourage") or any(
                w in q_lower for w in ["listen", "hear me out", "are you listening"]
            ):
                selected_gesture = "listening_posture"
                selected_intent = "listen"
                selected_expr = "friendly_smile"
                head_act = "gentle_nod"
                posture = "attentive_lean"
                duration = 3.5
                priority = "normal"

            # 8. Explaining & Teaching (explicit explain phrase OR explanatory task_type)
            elif has_explain_cue or has_followup_cue or intent_l in EXPLANATORY_TASK_TYPES:
                if on_global_cooldown:
                    selected_gesture = "calm_attentive"
                    intensity = 0.25
                else:
                    selected_gesture = self._pick_non_repeating_explain(ts, state=state)
                selected_intent = "explain"
                selected_expr = "friendly_smile"
                head_act = "gentle_nod"
                posture = "attentive_lean"
                duration = 3.2
                priority = "normal"

            # 9. Routine Calm Conversation (never misclassify casual banter as explanation)
            else:
                selected_gesture = "calm_attentive" if self._prefer_saki_library or use_saki else "idle"
                selected_intent = "calm"
                selected_expr = "calm_attentive" if selected_gesture == "calm_attentive" else "friendly_smile"
                intensity = 0.2
                duration = 3.0
                priority = "normal"

            resolved_clip = self.resolve_clip(selected_gesture, use_saki=use_saki)
            blendshape_targets = dict(FACIAL_EXPRESSION_PRESETS.get(selected_expr, {"Smile": 0.32}))

            cmd = SakiBehaviorCommandSchema(
                intent=selected_intent,
                emotion=emotion,
                expression=selected_expr,
                gaze="thinking_away" if selected_intent == "think" else "user",
                head_action=head_act,
                gesture=selected_gesture,
                posture=posture,
                gesture_intensity=intensity,
                duration=duration,
                priority=priority,
                resolved_clip=resolved_clip,
                blendshape_targets=blendshape_targets,
            )

            self._current_command = cmd
            self._current_state = "SPEAKING" if selected_intent in ["explain", "greet"] else "RESPONDING"
            self._last_gesture = selected_gesture
            state["last_gesture"] = selected_gesture
            if selected_gesture not in ("calm_attentive", "idle", "neutral_standing", "listening_posture"):
                self._last_expressive_at = ts
                self._gesture_last_played_at[selected_gesture] = ts
                state["last_expressive_at"] = ts
                state["gesture_last_played_at"][selected_gesture] = ts
            self._history.append(f"{selected_intent}:{selected_gesture}")
            if len(self._history) > 20:
                self._history.pop(0)

        return cmd

    def get_current_status(self) -> BehaviorQueueStatusSchema:
        with self._lock:
            speech_st = None
            eff_state = self._current_state
            try:
                from backend.services.audio import active_speech_tracker
                speech_st = active_speech_tracker.get_status()
                if speech_st.get("is_speaking"):
                    eff_state = "SPEAKING"
            except Exception:
                pass

            return BehaviorQueueStatusSchema(
                current_action=self._current_command,
                state=eff_state,
                queue_length=1 if self._current_command.gesture != "none" else 0,
                history=list(self._history),
                speech_status=speech_st,
            )

    def trigger_action(self, gesture: str, expression: str = "friendly_smile", use_saki: Optional[bool] = None) -> SakiBehaviorCommandSchema:
        """Manual developer override to test specific action."""
        with self._lock:
            resolved_clip = self.resolve_clip(gesture, use_saki=use_saki)
            blendshape_targets = dict(FACIAL_EXPRESSION_PRESETS.get(expression, {"Smile": 0.32}))
            cmd = SakiBehaviorCommandSchema(
                intent="manual_trigger",
                emotion="focused",
                expression=expression,
                gaze="user",
                head_action="none",
                gesture=gesture,
                posture="neutral_standing",
                gesture_intensity=0.80,
                duration=3.0,
                priority="high",
                resolved_clip=resolved_clip,
                blendshape_targets=blendshape_targets,
            )
            self._current_command = cmd
            self._last_gesture = gesture
            self._history.append(f"manual:{gesture}")
        return cmd


behavior_planner = BehaviorPlanner()
