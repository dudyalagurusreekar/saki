"""
Saki Phase 2.2 - Shadow Mode Retrieval Evaluator
Executes the SQLite semantic/hybrid memory retrieval in shadow mode
alongside the existing JSON retrieval service.
Guarantees zero change to production prompts or conversation responses.
Logs only privacy-safe comparison telemetry and latency metrics.
"""

from collections import deque
from dataclasses import dataclass, field
import json
import logging
import os
import time
from typing import List, Dict, Any, Optional, Set

from backend.services.memory.models import MemorySearchFilter, PrivacyLevel
from backend.services.memory.repository import SQLiteMemoryRepository
from backend.services.memory.retrieval import (
    MemoryRetrievalEngine,
    HybridRetrievalConfig,
    RetrievalResultItem
)
from backend.services.memory.connection import db_manager
from backend.services.memory.embeddings import get_embedding_provider

logger = logging.getLogger("saki.shadow_memory")


@dataclass
class ShadowComparisonReport:
    """Telemetry report comparing JSON vs SQLite retrieval results for a single turn."""
    query_masked: str
    json_retrieved_count: int
    sqlite_retrieved_count: int
    json_memory_ids: List[str]
    sqlite_memory_ids: List[str]
    id_overlap_count: int
    jaccard_similarity: float
    json_latency_ms: float
    sqlite_latency_ms: float
    sqlite_top_scores: List[float]
    sqlite_methods: List[str]
    missing_in_sqlite: List[str]
    novel_in_sqlite: List[str]
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "query_masked": self.query_masked,
            "json_retrieved_count": self.json_retrieved_count,
            "sqlite_retrieved_count": self.sqlite_retrieved_count,
            "json_memory_ids": self.json_memory_ids,
            "sqlite_memory_ids": self.sqlite_memory_ids,
            "id_overlap_count": self.id_overlap_count,
            "jaccard_similarity": round(self.jaccard_similarity, 4),
            "json_latency_ms": round(self.json_latency_ms, 2),
            "sqlite_latency_ms": round(self.sqlite_latency_ms, 2),
            "sqlite_top_scores": [round(s, 4) for s in self.sqlite_top_scores],
            "sqlite_methods": self.sqlite_methods,
            "missing_in_sqlite": self.missing_in_sqlite,
            "novel_in_sqlite": self.novel_in_sqlite,
            "timestamp": self.timestamp
        }


class ShadowMemoryEvaluator:
    """
    Shadow evaluator running SQLite hybrid retrieval in parallel with JSON retrieval.
    Strictly isolated: does not alter conversation state, prompt strings, or responses.
    """

    def __init__(
        self,
        repository: Optional[SQLiteMemoryRepository] = None,
        retrieval_engine: Optional[MemoryRetrievalEngine] = None,
        max_history: int = 100
    ):
        self.repo = repository or SQLiteMemoryRepository(connection_manager=db_manager)
        self.engine = retrieval_engine or MemoryRetrievalEngine(
            repository=self.repo,
            embedding_provider=get_embedding_provider()
        )
        self.history: deque = deque(maxlen=max_history)
        self.enabled = True

    def evaluate_turn(
        self,
        query: str,
        json_memories: List[Dict[str, Any]],
        json_latency_ms: float = 0.0,
        active_project: Optional[str] = None
    ) -> Optional[ShadowComparisonReport]:
        """
        Runs SQLite hybrid retrieval alongside JSON retrieval and compares results.
        Never raises exceptions to caller.
        """
        if not self.enabled:
            return None

        try:
            t0 = time.perf_counter()

            # Execute shadow SQLite hybrid search
            search_filter = MemorySearchFilter(
                query=query,
                project_filter=active_project,
                max_results=len(json_memories) if json_memories else 5
            )
            sqlite_hits = self.engine.search_hybrid(
                query=query,
                search_filter=search_filter,
                limit=search_filter.max_results
            )
            sqlite_latency = (time.perf_counter() - t0) * 1000.0

            # Compute set overlap metrics
            json_ids = [m.get("id", "") for m in json_memories if m.get("id")]
            sqlite_ids = [h.memory_id for h in sqlite_hits]

            set_json: Set[str] = set(json_ids)
            set_sqlite: Set[str] = set(sqlite_ids)

            overlap = set_json.intersection(set_sqlite)
            union = set_json.union(set_sqlite)
            jaccard = (len(overlap) / len(union)) if union else 1.0

            # Mask query for privacy in logs (keep only word count / initial char)
            words = query.strip().split()
            masked_query = f"{words[0][:2]}... [{len(words)} words]" if words else "[empty]"

            report = ShadowComparisonReport(
                query_masked=masked_query,
                json_retrieved_count=len(json_ids),
                sqlite_retrieved_count=len(sqlite_ids),
                json_memory_ids=json_ids,
                sqlite_memory_ids=sqlite_ids,
                id_overlap_count=len(overlap),
                jaccard_similarity=jaccard,
                json_latency_ms=json_latency_ms,
                sqlite_latency_ms=sqlite_latency,
                sqlite_top_scores=[h.relevance_score for h in sqlite_hits],
                sqlite_methods=[h.retrieval_method.value for h in sqlite_hits],
                missing_in_sqlite=list(set_json - set_sqlite),
                novel_in_sqlite=list(set_sqlite - set_json)
            )

            self.history.append(report)
            return report

        except Exception as e:
            logger.warning(f"Shadow memory evaluation failed safely: {e}")
            return None

    def get_summary_metrics(self) -> Dict[str, Any]:
        """Returns aggregated summary metrics across all recorded shadow runs."""
        if not self.history:
            return {
                "total_shadow_evaluations": 0,
                "mean_jaccard_similarity": 0.0,
                "mean_sqlite_latency_ms": 0.0,
                "mean_json_latency_ms": 0.0
            }

        jaccards = [r.jaccard_similarity for r in self.history]
        sq_lats = [r.sqlite_latency_ms for r in self.history]
        js_lats = [r.json_latency_ms for r in self.history]

        return {
            "total_shadow_evaluations": len(self.history),
            "mean_jaccard_similarity": round(sum(jaccards) / len(jaccards), 4),
            "mean_sqlite_latency_ms": round(sum(sq_lats) / len(sq_lats), 2),
            "mean_json_latency_ms": round(sum(js_lats) / len(js_lats), 2)
        }


# Global singleton shadow evaluator
shadow_evaluator = ShadowMemoryEvaluator()

