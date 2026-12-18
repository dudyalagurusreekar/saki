"""
Saki Phase 2.1 - Persistent Memory Foundation Data Models
Defines immutable and mutable contracts for memories, search filters,
provenance, conflicts, audit entries, and privacy policies.
"""

from enum import Enum
from typing import Dict, Any, List, Optional
from dataclasses import dataclass, field
import time
import uuid
import hashlib
import re


class MemoryType(str, Enum):
    FACT = "FACT"
    PREFERENCE = "PREFERENCE"
    PROJECT = "PROJECT"
    SKILL = "SKILL"
    GOAL = "GOAL"
    PATTERN = "PATTERN"
    PROGRESS = "PROGRESS"
    DECISION = "DECISION"
    INSIGHT = "INSIGHT"
    PERSONALITY = "PERSONALITY"
    EVENT = "EVENT"


class MemoryStatus(str, Enum):
    ACTIVE = "ACTIVE"
    SUPERSEDED = "SUPERSEDED"
    FORGOTTEN = "FORGOTTEN"
    DELETED = "DELETED"
    CONFLICTED = "CONFLICTED"


class PrivacyLevel(str, Enum):
    PRIVATE = "PRIVATE"      # Local-only: never transmitted to external cloud services
    INTERNAL = "INTERNAL"    # Safe within local agents, restricted externally
    PUBLIC = "PUBLIC"        # Safe to include in web searches or cloud prompts


class SourceType(str, Enum):
    USER = "USER"
    CONVERSATION = "CONVERSATION"
    LOCAL_DOC = "LOCAL_DOCUMENT"
    WEB = "WEB"
    SYSTEM = "SYSTEM"
    INFERENCE = "INFERENCE"


class ProvenanceCategory(str, Enum):
    """
    Fine-grained provenance and verification classification.
    Distinguishes user-affirmed truth from unverified inferences and assumptions.
    """
    EXPLICIT_USER_FACT = "EXPLICIT_USER_FACT"          # Directly affirmed by user (e.g. "My name is John")
    EXTRACTED_FACT = "EXTRACTED_FACT"                  # Parsed from user discourse (e.g. "I work as an architect")
    INFERRED_INSIGHT = "INFERRED_INSIGHT"              # Hypothesized by system/assistant with evidence
    ASSISTANT_ASSUMPTION = "ASSISTANT_ASSUMPTION"      # Assistant-generated assumption (unverified)
    HISTORICAL_FACT = "HISTORICAL_FACT"                # Formerly active fact superseded by newer state
    UNVERIFIED = "UNVERIFIED"                          # Low-confidence or uncorroborated statement



def compute_canonical_hash(text: str) -> str:
    """
    Computes a canonical hash of normalized text for instant O(1) duplicate detection.
    Normalizes whitespace, lowercases, and strips non-essential punctuation.
    """
    clean = re.sub(r"[^\w\s]", "", text.lower()).strip()
    clean = re.sub(r"\s+", " ", clean)
    return hashlib.sha256(clean.encode("utf-8")).hexdigest()


@dataclass
class MemoryRecord:
    """Primary data contract representing a discrete persistent memory unit."""
    content: str
    memory_type: MemoryType = MemoryType.FACT
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    canonical_hash: str = ""
    importance: int = 5              # 1 (trivial) to 10 (critical)
    confidence: float = 0.8          # 0.0 (uncertain) to 1.0 (verified)
    frequency: int = 1               # Number of reinforcement observations
    created_at: float = field(default_factory=time.time)
    last_seen: float = field(default_factory=time.time)
    status: MemoryStatus = MemoryStatus.ACTIVE
    privacy_level: PrivacyLevel = PrivacyLevel.PRIVATE
    source_type: SourceType = SourceType.CONVERSATION
    source_id: Optional[str] = None  # Turn ID, file name, or origin URL
    metadata: Dict[str, Any] = field(default_factory=dict)
    score: Optional[float] = None    # Computed ranking score for retrieval

    def __post_init__(self):
        if not self.canonical_hash:
            self.canonical_hash = compute_canonical_hash(self.content)
        # Ensure enums
        if isinstance(self.memory_type, str):
            try:
                self.memory_type = MemoryType(self.memory_type.upper())
            except ValueError:
                self.memory_type = MemoryType.FACT
        if isinstance(self.status, str):
            try:
                self.status = MemoryStatus(self.status.upper())
            except ValueError:
                self.status = MemoryStatus.ACTIVE
        if isinstance(self.privacy_level, str):
            try:
                self.privacy_level = PrivacyLevel(self.privacy_level.upper())
            except ValueError:
                self.privacy_level = PrivacyLevel.PRIVATE
        if isinstance(self.source_type, str):
            try:
                self.source_type = SourceType(self.source_type.upper())
            except ValueError:
                self.source_type = SourceType.CONVERSATION

    @property
    def provenance_category(self) -> ProvenanceCategory:
        """
        Dynamically derives provenance category from source, lifecycle, and confidence.
        Enforces that numerical confidence alone never establishes verified truth.
        """
        if self.status in [MemoryStatus.SUPERSEDED, MemoryStatus.FORGOTTEN, MemoryStatus.DELETED]:
            return ProvenanceCategory.HISTORICAL_FACT
        if self.source_type == SourceType.INFERENCE:
            return ProvenanceCategory.ASSISTANT_ASSUMPTION if self.confidence < 0.65 else ProvenanceCategory.INFERRED_INSIGHT
        if self.metadata.get("is_explicit_remember") or (self.source_type == SourceType.USER and self.confidence >= 0.95):
            return ProvenanceCategory.EXPLICIT_USER_FACT
        val = self.metadata.get("provenance_category")
        if val:
            try:
                return ProvenanceCategory(val)
            except ValueError:
                pass
        if self.confidence < 0.70:
            return ProvenanceCategory.UNVERIFIED
        return ProvenanceCategory.EXTRACTED_FACT

    def is_verified(self) -> bool:
        """Determines whether this memory meets factual verification standards."""
        return self.provenance_category in [
            ProvenanceCategory.EXPLICIT_USER_FACT,
            ProvenanceCategory.EXTRACTED_FACT
        ] and self.confidence >= 0.75 and self.status == MemoryStatus.ACTIVE

    def to_dict(self) -> Dict[str, Any]:
        """Serializes to standard dictionary format for JSON compatibility."""
        return {
            "id": self.id,
            "type": self.memory_type.value,
            "content": self.content,
            "importance": self.importance,
            "confidence": round(self.confidence, 2),
            "frequency": self.frequency,
            "created_at": self.created_at,
            "last_seen": self.last_seen,
            "status": self.status.value,
            "privacy_level": self.privacy_level.value,
            "source": self.source_type.value,
            "source_id": self.source_id,
            "metadata": self.metadata,
            "score": self.score,
            "provenance_category": self.provenance_category.value,
            "is_verified": self.is_verified()
        }


@dataclass
class MemorySearchFilter:
    """Filter criteria for lexical and metadata memory queries."""
    query: str
    memory_types: Optional[List[MemoryType]] = None
    status: Optional[List[MemoryStatus]] = field(default_factory=lambda: [MemoryStatus.ACTIVE])
    privacy_levels: Optional[List[PrivacyLevel]] = None
    max_results: int = 10
    min_confidence: float = 0.0
    min_importance: int = 1
    project_filter: Optional[str] = None
    created_after: Optional[float] = None
    created_before: Optional[float] = None
    cloud_safe_only: bool = False   # When True, strictly excludes PRIVATE memories
    user_id: Optional[str] = None   # Multi-user tenant isolation filter
    conversation_id: Optional[str] = None # Conversation session isolation filter


@dataclass
class MemoryConflictRecord:
    """Audit log entry capturing contradictory historical facts."""
    existing_memory_id: str
    conflicting_content: str
    new_source_type: SourceType = SourceType.CONVERSATION
    id: str = field(default_factory=lambda: f"cfl_{uuid.uuid4().hex[:12]}")
    new_source_id: Optional[str] = None
    detected_at: float = field(default_factory=time.time)
    resolution_status: str = "PENDING"  # PENDING, RESOLVED_SUPERSEDED, REJECTED
    resolution_notes: Optional[str] = None


@dataclass
class MemoryAuditRecord:
    """Audit entry recording mutations, supersessions, and deletions."""
    memory_id: str
    action: str  # INSERT, UPDATE, SUPERSEDE, SOFT_DELETE, PERMANENT_DELETE, CONFLICT_DETECTED
    id: str = field(default_factory=lambda: f"aud_{uuid.uuid4().hex[:12]}")
    actor: str = "system"
    details: Dict[str, Any] = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)


@dataclass
class ConversationSummaryRecord:
    """Episodic conversation summary record."""
    conversation_id: str
    start_turn_id: str
    end_turn_id: str
    summary_text: str
    id: str = field(default_factory=lambda: f"sum_{uuid.uuid4().hex[:12]}")
    key_topics: List[str] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)

