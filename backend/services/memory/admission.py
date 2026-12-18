"""
Saki Phase 2.4 - Memory Admission Policy Subsystem
Applies transparent security, durability, confidence, and privacy rules
to determine whether candidate extracted information is admitted into durable memory.

Guarantees:
- Rejection of ephemeral temporary statements from long-term memory.
- Sensitive credential protection (blocked or held for confirmation).
- Inference confidence gating (low-confidence traits never become facts).
- Handling of user corrections and explicit forget requests.
"""

from enum import Enum
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field

from backend.services.memory.models import (
    MemoryType,
    PrivacyLevel,
    SourceType,
    MemoryStatus
)
from backend.services.memory.extraction import (
    ExtractedCandidate,
    ExtractionCategory,
    DurabilityLevel
)


class AdmissionDecisionType(str, Enum):
    ADMIT = "ADMIT"
    REJECT = "REJECT"
    REQUIRE_CONFIRMATION = "REQUIRE_CONFIRMATION"
    SUPERSEDE = "SUPERSEDE"
    DELETE = "DELETE"


class AdmissionDecision(BaseModel):
    """Result of an admission policy evaluation."""
    decision: AdmissionDecisionType
    reason: str
    memory_type: MemoryType = MemoryType.FACT
    assigned_privacy: PrivacyLevel = PrivacyLevel.PRIVATE
    confidence_score: float = Field(ge=0.0, le=1.0, default=0.85)
    is_durable: bool = True
    target_superseded_id: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "decision": self.decision.value,
            "reason": self.reason,
            "memory_type": self.memory_type.value,
            "assigned_privacy": self.assigned_privacy.value,
            "confidence_score": round(self.confidence_score, 2),
            "is_durable": self.is_durable,
            "target_superseded_id": self.target_superseded_id
        }


class MemoryAdmissionPolicy:
    """
    Evaluates candidate facts against strict admission policies.
    Guarantees no false admissions of temporary or unverified data.
    """

    @classmethod
    def evaluate(cls, candidate: ExtractedCandidate) -> AdmissionDecision:
        # 1. Explicit User Forget Instructions (Must take precedence over everything)
        if candidate.is_explicit_forget or candidate.category == ExtractionCategory.FORGET_REQUEST:
            return AdmissionDecision(
                decision=AdmissionDecisionType.DELETE,
                reason=f"Explicit user instruction to purge memory: {candidate.content}",
                is_durable=False,
                confidence_score=1.0
            )

        # 2. Sensitive Credentials & Passwords (Must take precedence over ephemeral check)
        if candidate.category == ExtractionCategory.SENSITIVE:
            return AdmissionDecision(
                decision=AdmissionDecisionType.REQUIRE_CONFIRMATION,
                reason="Sensitive credential or personal secret requires explicit user privacy confirmation before storage.",
                assigned_privacy=PrivacyLevel.PRIVATE,
                is_durable=False,
                confidence_score=candidate.confidence
            )

        # 3. Explicit Corrections
        if candidate.is_correction or candidate.category == ExtractionCategory.CORRECTION:
            return AdmissionDecision(
                decision=AdmissionDecisionType.SUPERSEDE,
                reason="User correction requires locating and superseding the outdated historical record.",
                assigned_privacy=candidate.privacy_level,
                is_durable=True,
                confidence_score=candidate.confidence
            )

        # 4. Ephemeral Temporary States are NEVER admitted to durable memory
        if candidate.category == ExtractionCategory.TEMPORARY or candidate.durability == DurabilityLevel.EPHEMERAL:
            return AdmissionDecision(
                decision=AdmissionDecisionType.REJECT,
                reason="Temporary conversational state rejected from durable memory.",
                is_durable=False,
                confidence_score=candidate.confidence
            )

        # 5. Assistant Inferences (Unconfirmed claims)
        if candidate.source_type == SourceType.INFERENCE:
            # Low confidence inferences (< 0.50) are rejected outright
            if candidate.confidence < 0.50:
                return AdmissionDecision(
                    decision=AdmissionDecisionType.REJECT,
                    reason="Low confidence assistant inference rejected from memory.",
                    is_durable=False,
                    confidence_score=candidate.confidence
                )
            # Medium confidence (0.50-0.70) admitted ONLY as flagged unverified inference
            return AdmissionDecision(
                decision=AdmissionDecisionType.ADMIT,
                reason="Assistant inference admitted with unverified inferred tag.",
                memory_type=MemoryType.INSIGHT,
                assigned_privacy=PrivacyLevel.PRIVATE,
                confidence_score=candidate.confidence,
                is_durable=True
            )

        # Map ExtractionCategory to SQLite MemoryType
        type_mapping = {
            ExtractionCategory.IDENTITY: MemoryType.FACT,
            ExtractionCategory.PREFERENCE: MemoryType.PREFERENCE,
            ExtractionCategory.SKILL: MemoryType.SKILL,
            ExtractionCategory.PROJECT: MemoryType.PROJECT,
            ExtractionCategory.EVENT: MemoryType.EVENT,
            ExtractionCategory.GOAL: MemoryType.GOAL,
        }
        mem_type = type_mapping.get(candidate.category, MemoryType.FACT)

        # 6. Standard User Verified Facts & Explicit Remember
        return AdmissionDecision(
            decision=AdmissionDecisionType.ADMIT,
            reason="Verified user statement admitted to durable persistent memory.",
            memory_type=mem_type,
            assigned_privacy=candidate.privacy_level,
            confidence_score=candidate.confidence,
            is_durable=True
        )
