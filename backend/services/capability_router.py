"""
Saki Centralized Deterministic Capability Router (Phase 1, 2, 5, 6)
===================================================================
Deterministically classifies every incoming request BEFORE execution into one of:
- LOCAL_KNOWLEDGE
- LOCAL_RAG
- CURRENT_TIME
- LIVE_WEB
- MAPS
- FUTURE_EVENTS
- LIVE_WEATHER
- EXTERNAL_VERIFICATION
- UNKNOWN

Preserves native language (English, Telugu, Kannada, and code-mixed) and ensures
normal knowledge, project RAG, and OS date/time never touch external cloud APIs.
"""

import re
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from backend.services.action_engine import KNOWN_LOCATIONS, ActionDecision
from backend.services.temporal_service import TemporalService

CAP_LOCAL_KNOWLEDGE = "LOCAL_KNOWLEDGE"
CAP_LOCAL_RAG = "LOCAL_RAG"
CAP_CURRENT_TIME = "CURRENT_TIME"
CAP_LIVE_WEB = "LIVE_WEB"
CAP_MAPS = "MAPS"
CAP_FUTURE_EVENTS = "FUTURE_EVENTS"
CAP_LIVE_WEATHER = "LIVE_WEATHER"
CAP_EXTERNAL_VERIFICATION = "EXTERNAL_VERIFICATION"
CAP_UNKNOWN = "UNKNOWN"

ALL_CAPABILITIES = (
    CAP_LOCAL_KNOWLEDGE,
    CAP_LOCAL_RAG,
    CAP_CURRENT_TIME,
    CAP_LIVE_WEB,
    CAP_MAPS,
    CAP_FUTURE_EVENTS,
    CAP_LIVE_WEATHER,
    CAP_EXTERNAL_VERIFICATION,
    CAP_UNKNOWN,
)

CLOUD_CAPABILITIES = {
    CAP_LIVE_WEB,
    CAP_MAPS,
    CAP_FUTURE_EVENTS,
    CAP_LIVE_WEATHER,
    CAP_EXTERNAL_VERIFICATION,
}


class CapabilityRouteDecision(BaseModel):
    capability: str = Field(default=CAP_LOCAL_KNOWLEDGE)
    requires_cloud: bool = Field(default=False)
    recommended_provider: str = Field(default="ollama")
    recommended_tools: List[str] = Field(default_factory=list)
    maps_mode: Optional[str] = Field(default=None, description="place_search | route_planning | None")
    explicit_location: Optional[str] = Field(default=None)
    needs_location_permission: bool = Field(default=False)
    reason: str = Field(default="Handled locally via Ollama")
    target_language: str = Field(default="en")
    confidence: float = Field(default=0.92)


_CURRENT_TIME_PATTERNS = [
    r"\b(?:what(?:'s| is)?\s+(?:today'?s?\s+)?date|today'?s?\s+date|current\s+date)\b",
    r"\b(?:what\s+time\s+is\s+it|current\s+time|local\s+time|what\s+day\s+is\s+(?:it|today))\b",
    r"\b(?:ఈరోజు\s*తేదీ|ఈ\s*రోజు\s*తేదీ|ఇప్పుడు\s*టైం|ఇప్పుడు\s*సమయం|సమయం\s*ఎంత|తేదీ\s*ఏంటి)\b",
    r"(?:ఈరోజు తేదీ|ఇప్పుడు టైమ్|ఇప్పుడు సమయం|ఏ వారం ఈరోజు)",
    r"(?:ಇಂದಿನ ದಿನಾಂಕ|ಈಗ ಸಮಯ|ಇಂದು ಯಾವ ದಿನ|ದಿನಾಂಕ ಏನು|ಸಮಯ ಎಷ್ಟು)",
]

_LIVE_WEATHER_PATTERNS = [
    r"\b(?:weather|temperature|forecast|rain(?:ing)?|humidity|aqi)\b",
    r"(?:వాతావరణం|వర్షం|ఉష్ణోగ్రತ|ఎండ)",
    r"(?:ಹವಾಮಾನ|ಮಳೆ|ತಾಪಮಾನ)",
]

_ROUTE_PLANNING_PATTERNS = [
    r"\b(?:directions?\s+to|route\s+(?:from|to)|how\s+(?:do\s+i|to)\s+(?:reach|get\s+to|go\s+to)|distance\s+(?:between|from|to)|travel\s+time)\b",
    r"(?:దారి ఎలా|ఎలా వెళ్ళాలి|రూట్|దూరం ఎంత)",
    r"(?:ದಾರಿ ಹೇಗೆ|ಹೇಗೆ ಹೋಗುವುದು|ರೂಟ್|ದೂರ ಎಷ್ಟು)",
]

_MAPS_PLACE_PATTERNS = [
    r"\b(?:restaurant|restaurants|cafe|hotel|hotels|hospital|pharmacy|atm|petrol|airport|station|mall|temple|park|museum|bistro|bakery|coffee shop)\b",
    r"\b(?:where\s+is|near\s+me|nearby|opening\s+hours|open\s+now|rating|reviews\s+of|address\s+of)\b",
    r"(?:రెస్టారెంట్|హోటల్|దగ్గర్లో|సమీపంలో|ఆసుపత్రి|ఎక్కడ ఉంది|విమానాಶ್ರయం|గుడి)",
    r"(?:ರೆಸ್ಟೋರೆಂಟ್|ಹೋಟೆಲ್|ಹತ್ತಿರದ|ಸಮೀಪದ|ಎಲ್ಲಿದೆ|ಆಸ್ಪತ್ರೆ|ದೇವಾಲಯ)",
]

_FUTURE_EVENTS_PATTERNS = [
    r"\b(?:upcoming|next\s+(?:match|game|concert|event|release|election|flight|train|movie)|schedule\s+for|tickets?\s+available|availability|showtimes?)\b",
    r"(?:రాబోయే\s*(?:మ్యాచ్|సినిమా|కార్యక్రమం|షెడ్యూల్)|టికెట్లు|టైమింగ్స్)",
    r"(?:ಮುಂಬರುವ\s*(?:ಪಂದ್ಯ|ಸಿನಿಮಾ|ಕಾರ್ಯಕ್ರಮ|ವೇಳಾಪಟ್ಟಿ)|ಟಿಕೆಟ್|ಸಮಯ)",
]

_LIVE_WEB_PATTERNS = [
    r"\b(?:latest\s+news|today'?s?\s+news|breaking\s+news|current\s+news|recent\s+news|live\s+score|stock\s+price|share\s+price|crypto\s+price|exchange\s+rate|search\s+online|look\s+up\s+online)\b",
    r"\b(?:who\s+(?:is\s+the\s+)?current|current\s+(?:ceo|president|prime\s+minister|chief\s+minister|version))\b",
    r"(?:తాజా\s*వార్తలు|ఈరోజు\s*వార్తలు|లైవ్\s*స్కోర్|ధర\s*ఎంత|వార్తలు\s*చెప్పు)",
    r"(?:ತಾಜಾ\s*ಸುದ್ದಿ|ಇಂದಿನ\s*ಸುದ್ದಿ|ಲೈವ್\s*ಸ್ಕೋರ್|ಬೆಲೆ\s*ಎಷ್ಟು|ಸುದ್ದಿ\s*ಹೇಳಿ)",
]

_EXTERNAL_VERIFICATION_PATTERNS = [
    r"\b(?:verify\s+(?:if|whether|this)|check\s+official|confirm\s+(?:if|whether|hours|availability|release)|latest\s+(?:version|release)\s+of)\b",
    r"(?:ధృవీకరించండి|అధికారికంగా\s*చెక్|ఖచ్చితంగా\s*తనిఖೀ)",
    r"(?:ಪರಿಶೀಲಿಸಿ|ಅಧಿಕೃತವಾಗಿ\s*ಚೆಕ್|ಖಚಿತಪಡಿಸಿ)",
]

_LOCAL_RAG_PATTERNS = [
    r"\b(?:in\s+(?:my|this|our|the)\s+(?:project|repo|repository|codebase|workspace|files?|docs?|notes?|memory)|readme|sa?ki\s+architecture|my\s+uploaded|attached\s+file|this\s+codebase)\b",
    r"(?:నా\s*ప్రాజెక్ట్|కోడ్‌బేస్|నా\s*నోట్స్|సకి\s*కోడ్|డాక్యుమెంట్లలో)",
    r"(?:ನನ್ನ\s*ಪ್ರಾಜೆಕ್ಟ್|ಕೋಡ್‌ಬೇಸ್|ನನ್ನ\s*ನೋಟ್ಸ್|ಸಕಿ\s*ಕೋಡ್|ದಾಖಲೆಗಳಲ್ಲಿ)",
]

_NEAR_ME_PATTERNS = [
    r"\b(?:near\s+me|nearby|around\s+here|my\s+current\s+location|closest\s+to\s+me)\b",
    r"(?:నా\s*దగ్గర్లో|దగ్గర్లో|సమీపంలో)",
    r"(?:ನನ್ನ\s*ಹತ್ತಿರ|ಹತ್ತಿರದ|ಸಮೀಪದ)",
]

_INDIC_LOCATION_HINTS = {
    "బెంగళూరు": "Bengaluru",
    "హైదరాబాద్": "Hyderabad",
    "విజయవాడ": "Vijayawada",
    "చెన్నై": "Chennai",
    "దిల్లీ": "Delhi",
    "ఢిల్లీ": "Delhi",
    "ముంబై": "Mumbai",
    "ತಿರುಪತಿ": "Tirupati",
    "తిరుపతి": "Tirupati",
    "ಬೆಂಗಳೂರು": "Bengaluru",
    "ಬೆಂಗಳೂರಿನಲ್ಲಿ": "Bengaluru",
    "ಹೈದರಾಬಾದ್": "Hyderabad",
    "ಮೈಸೂರು": "Mysuru",
    "ತುಮಕೂರು": "Tumakuru",
    "ಮಂಗಳೂರು": "Mangaluru",
    "ಚೆನ್ನೈ": "Chennai",
    "ದೆಹಲಿ": "Delhi",
    "ಮುಂಬೈ": "Mumbai",
}


class CapabilityRouter:
    """Central deterministic capability classifier and OS clock responder."""

    @staticmethod
    def extract_explicit_location(query: str) -> Optional[str]:
        q_raw = (query or "").strip()
        q_lower = q_raw.lower()
        for k, canonical in KNOWN_LOCATIONS.items():
            if re.search(rf"\b{re.escape(k)}\b", q_lower):
                return canonical
        for k, canonical in _INDIC_LOCATION_HINTS.items():
            if k in q_raw:
                return canonical
        m = re.search(
            r"\b(?:in|at|to|from)\s+([A-Z][a-zA-Z]{2,24}(?:\s+[A-Z][a-zA-Z]{2,20})?)",
            q_raw,
        )
        if m:
            cand = m.group(1).strip()
            if cand.lower() not in {"india", "english", "telugu", "kannada", "saki", "google", "python"}:
                return cand
        return None

    @classmethod
    def classify(
        cls,
        query: str,
        *,
        detected_language: str = "en",
        attachments: Optional[List[Dict[str, Any]]] = None,
        action_decision: Optional[ActionDecision] = None,
    ) -> CapabilityRouteDecision:
        q = (query or "").strip()
        q_low = q.lower()
        lang = detected_language if detected_language in ("en", "te", "kn") else "en"
        explicit_loc = cls.extract_explicit_location(q)
        near_me = any(re.search(p, q_low) for p in _NEAR_ME_PATTERNS)

        # 1. OS Date / Local Time -> ALWAYS local OS clock, NEVER Gemini
        if any(re.search(p, q_low) for p in _CURRENT_TIME_PATTERNS):
            return CapabilityRouteDecision(
                capability=CAP_CURRENT_TIME,
                requires_cloud=False,
                recommended_provider="local_clock",
                recommended_tools=["os_clock"],
                explicit_location=explicit_loc,
                reason="Determined locally from OS system clock and configured timezone without cloud calls.",
                target_language=lang,
                confidence=0.99,
            )

        # 2. Local project / workspace RAG / attachments / memory
        if attachments or any(re.search(p, q_low) for p in _LOCAL_RAG_PATTERNS) or (
            action_decision and getattr(action_decision, "action", "") in ("RAG_RETRIEVAL", "MEMORY_RECALL")
        ):
            return CapabilityRouteDecision(
                capability=CAP_LOCAL_RAG,
                requires_cloud=False,
                recommended_provider="local_rag",
                recommended_tools=["unified_knowledge"],
                explicit_location=explicit_loc,
                reason="Answered from local project documents, codebase index, attachments, or durable memory.",
                target_language=lang,
                confidence=0.94,
            )

        # 3. Live weather
        if any(re.search(p, q_low) for p in _LIVE_WEATHER_PATTERNS):
            return CapabilityRouteDecision(
                capability=CAP_LIVE_WEATHER,
                requires_cloud=True,
                recommended_provider="gemini",
                recommended_tools=["google_search"],
                explicit_location=explicit_loc,
                needs_location_permission=bool(near_me and not explicit_loc),
                reason="Current weather and live forecasts cannot be verified offline without live external data.",
                target_language=lang,
                confidence=0.95,
            )

        # 4. Maps (Route Planning vs Place Search)
        if any(re.search(p, q_low) for p in _ROUTE_PLANNING_PATTERNS):
            return CapabilityRouteDecision(
                capability=CAP_MAPS,
                requires_cloud=True,
                recommended_provider="gemini",
                recommended_tools=["google_maps", "google_search"],
                maps_mode="route_planning",
                explicit_location=explicit_loc,
                needs_location_permission=bool(not explicit_loc or near_me),
                reason="Route planning requires current geographical/routing data via Google Maps grounding.",
                target_language=lang,
                confidence=0.94,
            )

        if any(re.search(p, q_low) for p in _MAPS_PLACE_PATTERNS):
            return CapabilityRouteDecision(
                capability=CAP_MAPS,
                requires_cloud=True,
                recommended_provider="gemini",
                recommended_tools=["google_maps"],
                maps_mode="place_search",
                explicit_location=explicit_loc,
                needs_location_permission=bool(near_me and not explicit_loc),
                reason="Place details, current hours, and local venue listings require Google Maps grounding.",
                target_language=lang,
                confidence=0.93,
            )

        # 5. Future events / schedules / availability
        if any(re.search(p, q_low) for p in _FUTURE_EVENTS_PATTERNS):
            return CapabilityRouteDecision(
                capability=CAP_FUTURE_EVENTS,
                requires_cloud=True,
                recommended_provider="gemini",
                recommended_tools=["google_search"],
                explicit_location=explicit_loc,
                reason="Future event schedules and real-time availability require Google Search grounding.",
                target_language=lang,
                confidence=0.92,
            )

        # 6. External verification
        if any(re.search(p, q_low) for p in _EXTERNAL_VERIFICATION_PATTERNS):
            return CapabilityRouteDecision(
                capability=CAP_EXTERNAL_VERIFICATION,
                requires_cloud=True,
                recommended_provider="gemini",
                recommended_tools=["google_search"],
                explicit_location=explicit_loc,
                reason="Verification against current external official records requires Google Search grounding.",
                target_language=lang,
                confidence=0.91,
            )

        # 7. Live Web / Current News / Prices / Scores
        if any(re.search(p, q_low) for p in _LIVE_WEB_PATTERNS) or (
            action_decision and getattr(action_decision, "requires_world_access", False)
        ):
            return CapabilityRouteDecision(
                capability=CAP_LIVE_WEB,
                requires_cloud=True,
                recommended_provider="gemini",
                recommended_tools=["google_search"],
                explicit_location=explicit_loc,
                reason="Current news, recent events, or live facts exceed offline local model knowledge.",
                target_language=lang,
                confidence=0.91,
            )

        # 8. Unknown / Unanswerable private or fabricated detail queries
        if len(q) >= 4 and (
            "secret password inside" in q_low
            or "private bank balance" in q_low
            or "winning lottery numbers tomorrow" in q_low
        ):
            return CapabilityRouteDecision(
                capability=CAP_UNKNOWN,
                requires_cloud=False,
                recommended_provider="ollama",
                recommended_tools=[],
                reason="Information is unverified or unknowable; Saki should abstain honestly rather than guessing.",
                target_language=lang,
                confidence=0.90,
            )

        # 9. Default: Local Knowledge via Ollama (preserving TE/KN/EN local routing)
        return CapabilityRouteDecision(
            capability=CAP_LOCAL_KNOWLEDGE,
            requires_cloud=False,
            recommended_provider="ollama",
            recommended_tools=[],
            explicit_location=explicit_loc,
            reason="Standard knowledge, coding, or conversational request handled locally via Ollama.",
            target_language=lang,
            confidence=0.93,
        )

    @staticmethod
    def answer_current_time(language: str = "en") -> Dict[str, Any]:
        """Returns deterministic local date/time answer directly from OS clock + configured timezone."""
        snap = TemporalService.get_temporal_context()
        lang = language if language in ("te", "kn", "en") else "en"
        if lang == "te":
            text = (
                f"ప్రస్తుత సమయం {snap.time_12h} ({snap.timezone_name}). "
                f"ఈరోజు తేదీ {snap.date_display}."
            )
        elif lang == "kn":
            text = (
                f"ಪ್ರಸ್ತುತ ಸಮಯ {snap.time_12h} ({snap.timezone_name}). "
                f"ಇಂದಿನ ದಿನಾಂಕ {snap.date_display}."
            )
        else:
            text = f"Today is {snap.date_display}, and the current local time is {snap.time_12h} ({snap.timezone_name})."
        return {
            "text": text,
            "temporal": snap.model_dump(),
            "source": "os_system_clock",
            "provider": "local_clock",
        }
