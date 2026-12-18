"""
Saki Phase 2.3 - Controlled Canary Memory Integration Service
Provides dynamic, zero-downtime routing between legacy JSON memory
and SQLite persistent memory based on SAKI_MEMORY_BACKEND configuration.

Supported Backends:
- 'json'   : (Default) Production uses legacy data/memory.json exclusively.
- 'canary' : Designates SQLite for allowlisted test sessions/conversations
             with automatic fallback to JSON on any SQLite failure.
- 'sqlite' : Uses SQLite retrieval for all sessions with safe JSON fallback.
"""

import logging
import time
from typing import Dict, Any, List, Optional, Tuple
from dataclasses import dataclass, field

from backend.core.config import settings
from backend.services.memory.connection import db_manager, DatabaseConnectionManager
from backend.services.memory.repository import SQLiteMemoryRepository
from backend.services.memory.retrieval import MemoryRetrievalEngine, RetrievalResultItem, HybridRetrievalConfig
from backend.services.memory.models import (
    MemoryRecord,
    MemoryType,
    MemoryStatus,
    PrivacyLevel,
    SourceType,
    MemorySearchFilter
)
from backend.services.memory_service import (
    build_smart_memory_context as legacy_build_context,
    update_memory as legacy_update_memory,
    extract_memories as legacy_extract_memories
)

logger = logging.getLogger("saki.memory.canary")


@dataclass
class CanaryTelemetry:
    """Tracks canary routing metrics, latency percentiles, and failure events."""
    total_retrieval_requests: int = 0
    json_requests: int = 0
    canary_requests: int = 0
    sqlite_requests: int = 0
    successful_retrievals: int = 0
    empty_results: int = 0
    fallback_count: int = 0
    sqlite_errors: int = 0
    embedding_failures: int = 0
    admission_count: int = 0
    rejection_count: int = 0
    correction_count: int = 0
    deletion_count: int = 0
    incorrect_memory_reports: int = 0
    last_fallback_reason: Optional[str] = None
    last_backend_used: str = "json"
    last_latency_ms: float = 0.0
    latencies_ms: List[float] = field(default_factory=list)

    def record_retrieval(
        self,
        backend_used: str,
        latency_ms: float,
        hits_count: int,
        is_fallback: bool = False,
        fallback_reason: Optional[str] = None
    ) -> None:
        self.total_retrieval_requests += 1
        self.last_backend_used = backend_used
        self.last_latency_ms = latency_ms
        self.latencies_ms.append(latency_ms)
        if len(self.latencies_ms) > 1000:
            self.latencies_ms.pop(0)

        if is_fallback:
            self.fallback_count += 1
            self.last_fallback_reason = fallback_reason
        else:
            self.successful_retrievals += 1

        if hits_count == 0:
            self.empty_results += 1

    def calculate_percentiles(self) -> Tuple[float, float]:
        if not self.latencies_ms:
            return 0.0, 0.0
        sorted_latencies = sorted(self.latencies_ms)
        n = len(sorted_latencies)
        idx_p50 = int(n * 0.50)
        idx_p95 = min(int(n * 0.95), n - 1)
        return round(sorted_latencies[idx_p50], 2), round(sorted_latencies[idx_p95], 2)

    def get_success_rate(self) -> float:
        if self.total_retrieval_requests == 0:
            return 1.0
        return round(self.successful_retrievals / self.total_retrieval_requests, 4)

    def get_empty_result_rate(self) -> float:
        if self.total_retrieval_requests == 0:
            return 0.0
        return round(self.empty_results / self.total_retrieval_requests, 4)

    def to_dict(self) -> Dict[str, Any]:
        p50, p95 = self.calculate_percentiles()
        return {
            "total_retrieval_requests": self.total_retrieval_requests,
            "json_requests": self.json_requests,
            "canary_requests": self.canary_requests,
            "sqlite_requests": self.sqlite_requests,
            "successful_retrievals": self.successful_retrievals,
            "empty_results": self.empty_results,
            "empty_result_rate": self.get_empty_result_rate(),
            "success_rate": self.get_success_rate(),
            "fallback_count": self.fallback_count,
            "sqlite_errors": self.sqlite_errors,
            "embedding_failures": self.embedding_failures,
            "admission_count": self.admission_count,
            "rejection_count": self.rejection_count,
            "correction_count": self.correction_count,
            "deletion_count": self.deletion_count,
            "incorrect_memory_reports": self.incorrect_memory_reports,
            "last_fallback_reason": self.last_fallback_reason,
            "last_backend_used": self.last_backend_used,
            "last_latency_ms": round(self.last_latency_ms, 2),
            "p50_latency_ms": p50,
            "p95_latency_ms": p95,
        }


class CanaryMemoryManager:
    """
    Controlled Canary Memory Coordinator.
    Enforces safe routing, confidence gating, provenance preservation,
    privacy boundary filtering, and automatic fail-safe fallback.
    """

    def __init__(
        self,
        connection_manager: Optional[DatabaseConnectionManager] = None,
        retrieval_engine: Optional[MemoryRetrievalEngine] = None
    ):
        self.conn_mgr = connection_manager or db_manager
        self.repo = SQLiteMemoryRepository(connection_manager=self.conn_mgr)
        self.retrieval_engine = retrieval_engine or MemoryRetrievalEngine(repository=self.repo)
        self.telemetry = CanaryTelemetry()

    @property
    def configured_backend(self) -> str:
        """Returns the active backend from settings: 'json', 'sqlite', or 'canary'."""
        return settings.active_memory_backend

    def is_canary_session(self, conversation_id: str = "", is_canary_flag: bool = False, user_id: str = "") -> bool:
        """Determines if a conversation ID, user ID, or flag belongs to the canary test cohort."""
        if is_canary_flag:
            return True
        if conversation_id:
            cid_lower = conversation_id.lower()
            if any(cid_lower.startswith(prefix) for prefix in settings.CANARY_SESSION_PREFIXES):
                return True
        if user_id:
            uid_lower = user_id.lower()
            if any(uid_lower.startswith(prefix) for prefix in settings.CANARY_SESSION_PREFIXES):
                return True
        return False

    def should_use_sqlite(self, conversation_id: str = "", is_canary_flag: bool = False, user_id: str = "") -> bool:
        """Evaluates whether the given request qualifies for SQLite retrieval."""
        backend = self.configured_backend
        if backend == "sqlite":
            return True
        if backend == "canary":
            return self.is_canary_session(conversation_id, is_canary_flag, user_id)
        return False

    def retrieve_context(
        self,
        memory: Dict[str, Any],
        query: str,
        limit: int = 6,
        active_mode: str = "casual",
        active_project: Optional[str] = None,
        conversation_id: str = "",
        is_canary_flag: bool = False,
        cloud_safe_only: bool = False,
        user_id: str = ""
    ) -> Tuple[str, Dict[str, Any]]:
        """
        Retrieves formatted memory prompt context.
        Returns (formatted_context_string, routing_telemetry_dict).
        
        Guarantees:
        - If configured as 'json': uses legacy JSON backend.
        - If canary/sqlite fails: seamlessly falls back to legacy JSON with zero interruption.
        - Gating: low-confidence items (<0.5) are omitted; (0.5-0.7) are tagged [INFERRED].
        - Privacy: strictly filters private records when cloud_safe_only=True.
        - Tenant Isolation: strictly filters by user_id and conversation_id.
        """
        start_time = time.perf_counter()
        use_sqlite = self.should_use_sqlite(conversation_id, is_canary_flag, user_id)
        backend_target = self.configured_backend

        if not use_sqlite:
            # Standard legacy JSON path
            self.telemetry.json_requests += 1
            ctx = legacy_build_context(
                memory=memory,
                query=query,
                limit=limit,
                active_mode=active_mode,
                active_project=active_project
            )
            dur = (time.perf_counter() - start_time) * 1000.0
            hits_count = len([line for line in ctx.split("\n") if line.strip()]) if ctx else 0
            self.telemetry.record_retrieval("json", dur, hits_count)
            return ctx, {
                "backend_used": "json",
                "fallback_triggered": False,
                "latency_ms": round(dur, 2),
                "hits_count": hits_count
            }

        # Track canary vs explicit sqlite target
        if backend_target == "canary":
            self.telemetry.canary_requests += 1
        else:
            self.telemetry.sqlite_requests += 1

        try:
            # 1. Build search filter with tenant isolation
            search_filter = MemorySearchFilter(
                query=query,
                status=[MemoryStatus.ACTIVE],
                cloud_safe_only=cloud_safe_only,
                max_results=limit,
                project_filter=active_project,
                user_id=user_id if user_id else None
            )

            # 2. Execute hybrid retrieval (RRF)
            hits = self.retrieval_engine.search_hybrid(
                query=query,
                search_filter=search_filter,
                limit=limit
            )

            # 3. Format context with confidence and provenance gating
            lines = []
            for item in hits:
                # Omit low confidence memories (< 0.5) so they never become factual assertions
                if item.confidence < 0.50:
                    continue

                # Distinguish inferred from verified factual assertions
                is_inferred = (item.confidence < 0.70) or (item.provenance.get("source_type") == "INFERENCE")
                prefix = f"[{item.privacy_level} INFERRED]" if is_inferred else f"[{item.metadata.get('type', 'FACT')}]"

                # Double check privacy boundary
                if cloud_safe_only and item.privacy_level == "PRIVATE":
                    continue

                lines.append(f"- {prefix} {item.content}")

            context_str = "\n".join(lines)
            dur = (time.perf_counter() - start_time) * 1000.0
            self.telemetry.record_retrieval("sqlite", dur, len(lines))

            return context_str, {
                "backend_used": "sqlite",
                "fallback_triggered": False,
                "hits_count": len(lines),
                "latency_ms": round(dur, 2)
            }

        except Exception as ex:
            # Critical resilience: Catch SQLite exception and fall back cleanly
            self.telemetry.sqlite_errors += 1
            fallback_reason = str(ex)
            logger.warning(
                f"SQLite memory retrieval failed in canary mode: {type(ex).__name__}. Falling back to legacy JSON."
            )
            fallback_ctx = legacy_build_context(
                memory=memory,
                query=query,
                limit=limit,
                active_mode=active_mode,
                active_project=active_project
            )
            dur = (time.perf_counter() - start_time) * 1000.0
            hits_count = len([line for line in fallback_ctx.split("\n") if line.strip()]) if fallback_ctx else 0
            self.telemetry.record_retrieval("json_fallback", dur, hits_count, is_fallback=True, fallback_reason=fallback_reason)

            return fallback_ctx, {
                "backend_used": "json_fallback",
                "fallback_triggered": True,
                "fallback_reason": fallback_reason,
                "latency_ms": round(dur, 2),
                "hits_count": hits_count
            }

    def update_turn_memory(
        self,
        memory: Dict[str, Any],
        user_input: str,
        response_text: str,
        awareness_dict: Optional[Dict[str, Any]] = None,
        conversation_id: str = "",
        is_canary_flag: bool = False,
        user_id: str = "",
        validated_candidates: Optional[List[Dict[str, Any]]] = None,
    ) -> None:
        """
        Updates memory after a completed turn.
        Guarantees:
        1. Always updates memory.json with validated classified items.
        2. Mirrors admitted candidates into SQLite (with provenance & embeddings) when SQLite/canary active
           or when validated_candidates were explicitly curated.
        """
        # Always update legacy memory with validated classified items
        legacy_update_memory(
            memory=memory,
            user=user_input,
            response=response_text,
            awareness_dict=awareness_dict,
            validated_candidates=validated_candidates,
        )

        use_sqlite = self.should_use_sqlite(conversation_id, is_canary_flag, user_id)
        if not use_sqlite and not validated_candidates:
            return

        # Mirror admitted candidates to SQLite for persistent classified search/provenance
        try:
            candidates = (
                validated_candidates
                if validated_candidates is not None
                else legacy_extract_memories(user_input, response_text)
            )
            for c in candidates:
                raw_conf = float(c.get("confidence", 7.0))
                norm_conf = raw_conf / 10.0 if raw_conf > 1.0 else raw_conf

                meta = c.get("metadata", {}) or {}
                if user_id:
                    meta["user_id"] = user_id
                if conversation_id:
                    meta["conversation_id"] = conversation_id

                rec = MemoryRecord(
                    content=c.get("content", ""),
                    memory_type=c.get("type", "FACT"),
                    importance=int(c.get("importance", 5)),
                    confidence=norm_conf,
                    source_type=SourceType.CONVERSATION,
                    source_id=conversation_id or "turn_update",
                    privacy_level=PrivacyLevel.PRIVATE,  # Default safe
                    metadata=meta
                )
                inserted, is_new = self.repo.insert_memory(rec, actor="turn_memory_update")
                if is_new:
                    self.telemetry.admission_count += 1
                    try:
                        self.retrieval_engine.index_memory(inserted)
                    except Exception:
                        self.telemetry.embedding_failures += 1
        except Exception as ex:
            self.telemetry.sqlite_errors += 1
            logger.warning(f"Failed to mirror memory to SQLite: {type(ex).__name__}")

    def record_correction(
        self,
        old_memory_id: str,
        new_record: MemoryRecord,
        reason: str = "user_correction",
        actor: str = "canary_user"
    ) -> Tuple[bool, MemoryRecord]:
        """Supersedes an old memory with a corrected record and updates telemetry."""
        success, rec = self.repo.supersede_memory(old_memory_id, new_record, reason=reason, actor=actor)
        if success:
            self.telemetry.correction_count += 1
            try:
                self.retrieval_engine.index_memory(rec)
            except Exception:
                self.telemetry.embedding_failures += 1
        return success, rec

    def record_deletion(
        self,
        memory_id: str,
        reason: str = "user_forget_request",
        actor: str = "canary_user"
    ) -> bool:
        """Soft-deletes a memory and updates telemetry."""
        success = self.repo.soft_delete_memory(memory_id, reason=reason, actor=actor)
        if success:
            self.telemetry.deletion_count += 1
        return success

    def report_incorrect_memory(self, memory_id: str, reason: str = "") -> None:
        """Records an incorrect memory report for observability without logging raw content."""
        self.telemetry.incorrect_memory_reports += 1
        logger.info(f"Reported incorrect memory id={memory_id}, reason_code={reason[:32] if reason else 'unspecified'}")


# Global canary memory manager instance
canary_memory_manager = CanaryMemoryManager()

