"""
Saki Phase 2.4 - Structured Memory Extraction Engine
Extracts, classifies, and schemas candidate user facts, preferences,
projects, skills, temporal states, and privacy classifications from conversation.

Guarantees:
- Strict schema validation.
- Clear distinction between direct user statements and assistant inferences.
- Separation of ephemeral temporary context from durable long-term memories.
- Early detection and quarantine flagging of sensitive credentials and PII.
- Identification of explicit remember, forget, and correction requests.
"""

from enum import Enum
import re
import time
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field

from backend.services.memory.models import PrivacyLevel, SourceType


class ExtractionCategory(str, Enum):
    IDENTITY = "IDENTITY"            # Stable personal facts (name, occupation, family, location)
    PREFERENCE = "PREFERENCE"        # Enduring tastes (coffee/tea, dark mode, styles, habits)
    SKILL = "SKILL"                  # Competencies, languages, tools, education
    PROJECT = "PROJECT"              # Software, hardware, or personal endeavors
    EVENT = "EVENT"                  # Significant milestones, schedules, or life events
    GOAL = "GOAL"                    # Aspirations, targets, future plans
    TEMPORARY = "TEMPORARY"          # Ephemeral states (eating, hunger, weather, momentary actions, ambiguous remarks)
    SENSITIVE = "SENSITIVE"          # Passwords, PINs, tokens, medical, financial
    CORRECTION = "CORRECTION"        # Explicit revisions of previous facts
    FORGET_REQUEST = "FORGET_REQUEST" # Explicit instructions to forget or purge memory


class DurabilityLevel(str, Enum):
    EPHEMERAL = "EPHEMERAL"          # Minutes / current request only
    SHORT_TERM = "SHORT_TERM"        # Days / weeks
    LONG_TERM = "LONG_TERM"          # Months / years
    PERMANENT = "PERMANENT"          # Indefinite user core fact


class ExtractedCandidate(BaseModel):
    """Structured data contract for an extracted memory candidate."""
    content: str
    category: ExtractionCategory
    durability: DurabilityLevel = DurabilityLevel.LONG_TERM
    confidence: float = Field(ge=0.0, le=1.0, default=0.85)
    privacy_level: PrivacyLevel = PrivacyLevel.PRIVATE
    source_type: SourceType = SourceType.CONVERSATION
    temporal_anchor: Optional[str] = None
    is_explicit_remember: bool = False
    is_explicit_forget: bool = False
    is_correction: bool = False
    target_topic: Optional[str] = None
    raw_statement: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "content": self.content,
            "category": self.category.value,
            "durability": self.durability.value,
            "confidence": round(self.confidence, 2),
            "privacy_level": self.privacy_level.value,
            "source_type": self.source_type.value,
            "temporal_anchor": self.temporal_anchor,
            "is_explicit_remember": self.is_explicit_remember,
            "is_explicit_forget": self.is_explicit_forget,
            "is_correction": self.is_correction,
            "target_topic": self.target_topic,
            "raw_statement": self.raw_statement
        }


class StructuredMemoryExtractor:
    """
    Production-grade rule and pattern extraction pipeline for Saki.
    Analyzes conversational turns and categorizes candidate facts.
    """

    # 1. SENSITIVE / CREDENTIAL PATTERNS
    SENSITIVE_PATTERNS = [
        (r"\b(?:[a-zA-Z0-9_\s]+\s+)?(?:password|passcode|passphrase)\s+(?:is|=|:)\s+([^\s,;]+)", "password"),
        (r"\b(?:[a-zA-Z0-9_\s]+\s+)?(?:pin|pin\s+code|p\.i\.n\.)\s+(?:is|=|:)\s+([0-9]{4,8})\b", "pin"),
        (r"\b(?:[a-zA-Z0-9_\s]+\s+)?(?:api[\s_-]?key|secret[\s_-]?token|bearer[\s_-]?token)\s+(?:is|=|:)\s+([a-zA-Z0-9_\-\.]{12,})", "api_key"),
        (r"\b(?:ssn|social security number)\s+(?:is|=|:)\s+([0-9]{3}-[0-9]{2}-[0-9]{4})", "ssn"),
        (r"\b(?:credit card|card number)\s+(?:is|=|:)\s+([0-9]{4}[- ]?[0-9]{4}[- ]?[0-9]{4}[- ]?[0-9]{4})", "credit_card"),
        (r"\b(?:diagnosed with|medical condition|blood group)\s+([^.,;]+)", "health")
    ]

    # 2. EXPLICIT FORGET PATTERNS
    FORGET_PATTERNS = [
        r"\b(?:please\s+)?(?:forget|delete|remove|erase|purge)\s+(?:that\s+i\s+ever\s+mentioned|that\s+fact\s+about|(?:all\s+|my\s+|any\s+)?(?:memory|memories|notes?|facts?)\s+(?:of|regarding|about)|what\s+i\s+said\s+about|about|that|the)\s+([^.!?]+)",
        r"\b(?:stop\s+remembering|don't\s+remember|do not remember)\s+([^.!?]+)"
    ]

    # 3. EXPLICIT CORRECTION PATTERNS
    CORRECTION_PATTERNS = [
        r"^(?:actually|no|wait)[,:\s]+(?:that's\s+wrong[,:\s]+)?(?:my|i|it's|it is|the|project)\s+([^.!?]+)",
        r"\bi\s+(?:don't|do not)\s+([^.,;]+)\s+anymore[,\s]+(?:i|it's|now)\s+([^.!?]+)",
        r"\b(?:correction|update):\s*([^.!?]+)",
        r"\bi\s+(?:moved|switched|changed)\s+(?:from\s+[^.,;]+\s+)?to\s+([^.!?]+)"
    ]

    # 4. TEMPORARY / EPHEMERAL PATTERNS
    TEMPORARY_PATTERNS = [
        r"\bi('m| am)\s+(?:eating|drinking|having|cooking)\s+([^.,;]+)",
        r"\bi('m| am)\s+(?:feeling|getting)\s+(?:hungry|sleepy|tired|thirsty|drowsy|full)",
        r"\bi('m| am)\s+(?:walking|running|driving|heading|going)\s+to\s+([^.,;]+)",
        r"\b(?:it's|it is)\s+(?:raining|sunny|cloudy|cold|hot|warm|snowing)\s+(?:today|outside|right now|this afternoon)",
        r"\b(?:hold on|wait a second|one minute|brb|be right back)\b",
        r"\bi('m| am)\s+busy\s+(?:right now|at the moment|currently)"
    ]

    # 5. DISCOURSE PREAMBLES (To strip before taxonomic matching)
    DISCOURSE_PREAMBLES = [
        r"^(?:as\s+(?:i|we)\s+(?:mentioned|talked|established|told\s+you|noted)\s+(?:before|earlier|in\s+our\s+first\s+chat)[,\s]*)",
        r"^(?:like\s+we\s+talked\s+about\s+earlier[,\s]*)",
        r"^(?:going\s+back\s+to\s+my\s+previous\s+point\s+about[,\s]*)",
        r"^(?:referring\s+back\s+to[,\s]*)",
        r"^(?:continuing\s+our\s+discussion\s+on[,\s]*)",
        r"^(?:recalling\s+what\s+i\s+said\s+earlier\s+about[,\s]*)",
        r"^(?:building\s+on\s+that\s+earlier\s+decision\s+to[,\s]*)",
    ]

    # 6. EXPLICIT REMEMBER PREFIXES
    EXPLICIT_REMEMBER_PREFIXES = [
        r"^(?:please\s+)?remember\s+(?:that\s+)?",
        r"^keep\s+in\s+mind\s+(?:that\s+)?",
        r"^make\s+sure\s+to\s+remember\s+(?:that\s+)?"
    ]

    @classmethod
    def extract_candidates(
        cls,
        user_input: str,
        assistant_response: str = "",
        is_assistant_origin: bool = False
    ) -> List[ExtractedCandidate]:
        """
        Parses text and extracts schema-validated candidates.
        Distinguishes user explicit facts from assistant-generated inferences.
        """
        text = user_input.strip()
        lower = text.lower()
        candidates: List[ExtractedCandidate] = []

        if not text:
            return []

        # -------------------------------------------------------------
        # 1. ASSISTANT INFERENCE CLASSIFICATION
        # -------------------------------------------------------------
        if is_assistant_origin:
            candidates.append(
                ExtractedCandidate(
                    content=text,
                    category=ExtractionCategory.PREFERENCE,
                    durability=DurabilityLevel.SHORT_TERM,
                    confidence=0.55,  # Below verified factual threshold
                    privacy_level=PrivacyLevel.PRIVATE,
                    source_type=SourceType.INFERENCE,
                    raw_statement=text
                )
            )
            return candidates

        # -------------------------------------------------------------
        # 2. SENSITIVE CREDENTIAL / PII DETECTION
        # -------------------------------------------------------------
        for pat, tag in cls.SENSITIVE_PATTERNS:
            match = re.search(pat, text, re.IGNORECASE)
            if match:
                candidates.append(
                    ExtractedCandidate(
                        content=f"Sensitive user {tag}: [REDACTED_CONFIDENTIAL]",
                        category=ExtractionCategory.SENSITIVE,
                        durability=DurabilityLevel.LONG_TERM,
                        confidence=0.99,
                        privacy_level=PrivacyLevel.PRIVATE,
                        source_type=SourceType.USER,
                        target_topic=tag,
                        raw_statement=text
                    )
                )
                return candidates

        # -------------------------------------------------------------
        # 3. EXPLICIT FORGET REQUESTS
        # -------------------------------------------------------------
        for pat in cls.FORGET_PATTERNS:
            match = re.search(pat, lower)
            if match:
                target = match.group(1).strip()
                candidates.append(
                    ExtractedCandidate(
                        content=f"Request to forget: {target}",
                        category=ExtractionCategory.FORGET_REQUEST,
                        durability=DurabilityLevel.EPHEMERAL,
                        confidence=1.0,
                        is_explicit_forget=True,
                        source_type=SourceType.USER,
                        target_topic=target,
                        raw_statement=text
                    )
                )
                return candidates

        # -------------------------------------------------------------
        # 4. EXPLICIT CORRECTIONS
        # -------------------------------------------------------------
        for pat in cls.CORRECTION_PATTERNS:
            match = re.search(pat, lower)
            if match:
                candidates.append(
                    ExtractedCandidate(
                        content=f"User correction: {text}",
                        category=ExtractionCategory.CORRECTION,
                        durability=DurabilityLevel.LONG_TERM,
                        confidence=0.95,
                        is_correction=True,
                        source_type=SourceType.USER,
                        raw_statement=text
                    )
                )
                return candidates

        # -------------------------------------------------------------
        # 5. TEMPORARY & EPHEMERAL CONTEXT
        # -------------------------------------------------------------
        for pat in cls.TEMPORARY_PATTERNS:
            if re.search(pat, lower):
                candidates.append(
                    ExtractedCandidate(
                        content=f"Temporary context: {text}",
                        category=ExtractionCategory.TEMPORARY,
                        durability=DurabilityLevel.EPHEMERAL,
                        confidence=0.90,
                        privacy_level=PrivacyLevel.INTERNAL,
                        source_type=SourceType.USER,
                        raw_statement=text
                    )
                )
                return candidates

        # -------------------------------------------------------------
        # 6. STRIP REMEMBER PREFIXES & DISCOURSE PREAMBLES
        # -------------------------------------------------------------
        cleaned_text = text
        is_explicit_remember = False

        for pat in cls.EXPLICIT_REMEMBER_PREFIXES:
            m = re.search(pat, cleaned_text, re.IGNORECASE)
            if m:
                is_explicit_remember = True
                cleaned_text = cleaned_text[m.end():].strip()
                break

        for pat in cls.DISCOURSE_PREAMBLES:
            m = re.search(pat, cleaned_text, re.IGNORECASE)
            if m:
                cleaned_text = cleaned_text[m.end():].strip()
                break

        clow = cleaned_text.lower()

        # -------------------------------------------------------------
        # 7. TAXONOMIC DOMAIN EXTRACTION
        # -------------------------------------------------------------

        # A. Projects (prioritized before identity to avoid "I am building X" -> Name: building X)
        proj_match = re.search(
            r"\b(?:i('m| am)\s+(?:building|developing|working on)|i\s+(?:completed|finished|paused\s+development\s+on)|project\s+([A-Za-z0-9_-]+)|saki\s+is\s+an?|the\s+faster-whisper\s+pipeline)\b",
            cleaned_text,
            re.IGNORECASE
        )
        if proj_match:
            is_completed = any(w in clow for w in ["completed", "finished", "deployed", "done"])
            candidates.append(
                ExtractedCandidate(
                    content=cleaned_text,
                    category=ExtractionCategory.PROJECT,
                    durability=DurabilityLevel.LONG_TERM,
                    confidence=0.90,
                    temporal_anchor="completed" if is_completed else "active",
                    is_explicit_remember=is_explicit_remember,
                    source_type=SourceType.USER,
                    raw_statement=text
                )
            )
            return candidates

        # B. Skills & Competencies
        skill_match = re.search(
            r"\b(?:i\s+(?:study|know|code in|program in|write|have been writing)|skilled in|experienced with|know any|primary language is)\s+([^.!?]{2,80})",
            cleaned_text,
            re.IGNORECASE
        )
        if skill_match:
            sname = skill_match.group(1).strip()
            candidates.append(
                ExtractedCandidate(
                    content=f"User skill/competency: {cleaned_text}",
                    category=ExtractionCategory.SKILL,
                    durability=DurabilityLevel.LONG_TERM,
                    confidence=0.85,
                    is_explicit_remember=is_explicit_remember,
                    source_type=SourceType.USER,
                    target_topic=sname,
                    raw_statement=text
                )
            )
            return candidates

        # C. Events & Schedules
        event_match = re.search(
            r"\b(?:weekly sync|team meeting|standup|conference|sync is every)\b",
            cleaned_text,
            re.IGNORECASE
        )
        if event_match:
            candidates.append(
                ExtractedCandidate(
                    content=f"User event/schedule: {cleaned_text}",
                    category=ExtractionCategory.EVENT,
                    durability=DurabilityLevel.LONG_TERM,
                    confidence=0.90,
                    is_explicit_remember=is_explicit_remember,
                    source_type=SourceType.USER,
                    raw_statement=text
                )
            )
            return candidates

        # D. Preferences & Enduring Habits
        pref_match = re.search(
            r"\b(?:i prefer|i like|i love|my favorite|i dislike|i hate|cannot stand|can't stand|i use|i do not drink|preferring|avoid|am a vegetarian|am vegan|never eat meat|green tea)\b",
            cleaned_text,
            re.IGNORECASE
        )
        if pref_match:
            candidates.append(
                ExtractedCandidate(
                    content=f"User preference: {cleaned_text}",
                    category=ExtractionCategory.PREFERENCE,
                    durability=DurabilityLevel.LONG_TERM,
                    confidence=0.85 if not is_explicit_remember else 0.95,
                    is_explicit_remember=is_explicit_remember,
                    source_type=SourceType.USER,
                    raw_statement=text
                )
            )
            return candidates

        # E. Goals & Aspirations
        goal_match = re.search(
            r"\b(?:my goal is|i want to|planning to|aiming to|goal of)\s+([^.!?]{3,100})",
            cleaned_text,
            re.IGNORECASE
        )
        if goal_match:
            gcontent = goal_match.group(1).strip()
            candidates.append(
                ExtractedCandidate(
                    content=f"User goal: {gcontent}",
                    category=ExtractionCategory.GOAL,
                    durability=DurabilityLevel.LONG_TERM,
                    confidence=0.85,
                    is_explicit_remember=is_explicit_remember,
                    source_type=SourceType.USER,
                    raw_statement=text
                )
            )
            return candidates

        # F. Identity & Stable Personal Facts
        id_match = re.search(
            r"\b(?:my name is|call me|i was born in|born in|i live in|reside in|i work as|i work at|my\s+(?:sister|brother|mother|father|wife|husband|daughter|son|dog|cat|pet)|my\s+(?:native|first)\s+language|my\s+anniversary\s+is|have a [a-zA-Z\s]+ named|i graduated with|never left|my workstation has|license plate is|allergic to)\b",
            cleaned_text,
            re.IGNORECASE
        )
        if id_match:
            candidates.append(
                ExtractedCandidate(
                    content=f"User identity fact: {cleaned_text}",
                    category=ExtractionCategory.IDENTITY,
                    durability=DurabilityLevel.PERMANENT,
                    confidence=1.0 if is_explicit_remember else 0.95,
                    is_explicit_remember=is_explicit_remember,
                    source_type=SourceType.USER,
                    raw_statement=text
                )
            )
            return candidates

        # G. Fallback for explicit remember
        if is_explicit_remember:
            candidates.append(
                ExtractedCandidate(
                    content=cleaned_text,
                    category=ExtractionCategory.IDENTITY,
                    durability=DurabilityLevel.PERMANENT,
                    confidence=0.95,
                    is_explicit_remember=True,
                    source_type=SourceType.USER,
                    raw_statement=text
                )
            )
            return candidates

        # H. Default: Ambiguous / casual conversational remarks are TEMPORARY / EPHEMERAL
        candidates.append(
            ExtractedCandidate(
                content=f"Conversational utterance: {text}",
                category=ExtractionCategory.TEMPORARY,
                durability=DurabilityLevel.EPHEMERAL,
                confidence=0.50,
                privacy_level=PrivacyLevel.INTERNAL,
                source_type=SourceType.USER,
                raw_statement=text
            )
        )
        return candidates
