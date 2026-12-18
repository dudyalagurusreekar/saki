"""
Saki Phase 2.2 - Semantic & Hybrid Memory Retrieval Engine
Implements:
1. FTS5 Lexical Retrieval with query sanitization.
2. Dense Semantic Retrieval with vector cosine similarity.
3. Hybrid Retrieval with Reciprocal Rank Fusion (RRF) and Weighted Score Fusion (WSF).
Guarantees score normalization, configurable weights, and strict privacy boundary enforcement.
"""

from dataclasses import dataclass, field
from enum import Enum
import math
import time
from typing import List, Dict, Any, Optional, Tuple
import numpy as np

from backend.services.memory.models import (
    MemoryRecord,
    MemoryType,
    MemoryStatus,
    PrivacyLevel,
    MemorySearchFilter
)
from backend.services.memory.repository import SQLiteMemoryRepository
from backend.services.memory.embeddings import (
    BaseEmbeddingProvider,
    get_embedding_provider
)


class RetrievalMethod(str, Enum):
    LEXICAL = "LEXICAL"
    SEMANTIC = "SEMANTIC"
    HYBRID_RRF = "HYBRID_RRF"
    HYBRID_WEIGHTED = "HYBRID_WEIGHTED"


@dataclass
class HybridRetrievalConfig:
    """Configurable scoring parameters for hybrid fusion."""
    fusion_mode: str = "rrf"          # 'rrf' or 'weighted'
    rrf_k: int = 60                    # Cormack constant for RRF
    weight_lexical: float = 0.45       # Lexical component weight
    weight_semantic: float = 0.55      # Semantic component weight
    weight_importance: float = 0.15    # Importance multiplier weight
    weight_recency: float = 0.10       # Recency multiplier weight
    recency_half_life_days: float = 30.0
    min_similarity_threshold: float = 0.22  # Minimum cosine similarity for semantic relevance
    min_score_threshold: float = 0.05       # Noise filter threshold


@dataclass
class RetrievalResultItem:
    """Standardized retrieval output item."""
    memory_id: str
    content: str
    relevance_score: float             # Normalized final ranking score (0.0 to 1.0)
    similarity_score: Optional[float]  # Cosine similarity (if semantic/hybrid)
    lexical_score: Optional[float]     # Normalized BM25 score (if lexical/hybrid)
    importance: int
    confidence: float
    provenance: Dict[str, Any]
    privacy_level: str
    retrieval_method: RetrievalMethod
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "memory_id": self.memory_id,
            "content": self.content,
            "relevance_score": round(self.relevance_score, 4),
            "similarity_score": round(self.similarity_score, 4) if self.similarity_score is not None else None,
            "lexical_score": round(self.lexical_score, 4) if self.lexical_score is not None else None,
            "importance": self.importance,
            "confidence": round(self.confidence, 2),
            "privacy_level": self.privacy_level,
            "retrieval_method": self.retrieval_method.value,
            "provenance": self.provenance,
            "metadata": self.metadata
        }


def compute_recency_score(last_seen_timestamp: float, half_life_days: float = 30.0) -> float:
    """Computes exponential decay recency score in range (0.0, 1.0]."""
    delta_sec = max(0.0, time.time() - last_seen_timestamp)
    half_life_sec = half_life_days * 86400.0
    return math.exp(- (delta_sec * math.log(2)) / half_life_sec)


class MemoryRetrievalEngine:
    """
    Unified Memory Retrieval Engine.
    Executes lexical, semantic, and hybrid retrieval over SQLite persistent store.
    """

    def __init__(
        self,
        repository: SQLiteMemoryRepository,
        embedding_provider: Optional[BaseEmbeddingProvider] = None,
        default_config: Optional[HybridRetrievalConfig] = None
    ):
        self.repo = repository
        self.embedding_provider = embedding_provider or get_embedding_provider()
        self.config = default_config or HybridRetrievalConfig()

    def index_memory(self, record: MemoryRecord, overwrite: bool = False) -> None:
        """Generates and persists vector embedding for a memory record."""
        existing_vec = self.repo.get_embedding(record.id)
        if existing_vec is not None and not overwrite:
            return
        res = self.embedding_provider.embed_text(record.content)
        self.repo.save_embedding(
            memory_id=record.id,
            vector=res.vector,
            model_name=res.model_name,
            status="VALID"
        )

    def ensure_embeddings_for_active_memories(self) -> int:
        """Indexes all active memories in the repository that lack embeddings."""
        conn = self.repo.conn_mgr.get_connection()
        cur = conn.cursor()
        cur.execute(
            """
            SELECT m.* FROM memories m
            LEFT JOIN memory_embeddings e ON m.id = e.memory_id
            WHERE m.status = 'ACTIVE' AND e.memory_id IS NULL;
            """
        )
        rows = cur.fetchall()
        count = 0
        for r in rows:
            rec = self.repo._row_to_record(r)
            self.index_memory(rec, overwrite=True)
            count += 1
        return count

    # -------------------------------------------------------------
    # 1. LEXICAL RETRIEVAL (FTS5 BM25)
    # -------------------------------------------------------------
    def search_lexical(
        self,
        query: str,
        search_filter: Optional[MemorySearchFilter] = None,
        limit: int = 10
    ) -> List[RetrievalResultItem]:
        """Executes FTS5 exact lexical query and returns normalized ranking results."""
        f = search_filter or MemorySearchFilter(query=query, max_results=limit)
        f.query = query
        f.max_results = limit

        raw_hits = self.repo.search_lexical(f)
        results: List[RetrievalResultItem] = []

        for rec in raw_hits:
            lex_score = rec.score if rec.score is not None else 0.5
            results.append(
                RetrievalResultItem(
                    memory_id=rec.id,
                    content=rec.content,
                    relevance_score=lex_score,
                    similarity_score=None,
                    lexical_score=lex_score,
                    importance=rec.importance,
                    confidence=rec.confidence,
                    provenance={
                        "source_type": rec.source_type.value,
                        "source_id": rec.source_id,
                        "created_at": rec.created_at,
                        "last_seen": rec.last_seen
                    },
                    privacy_level=rec.privacy_level.value,
                    retrieval_method=RetrievalMethod.LEXICAL,
                    metadata=rec.metadata
                )
            )

        return results[:limit]

    # -------------------------------------------------------------
    # 2. DENSE SEMANTIC RETRIEVAL (Cosine Similarity)
    # -------------------------------------------------------------
    def search_semantic(
        self,
        query: str,
        search_filter: Optional[MemorySearchFilter] = None,
        limit: int = 10
    ) -> List[RetrievalResultItem]:
        """
        Executes dense semantic vector retrieval via cosine similarity dot product.
        Applies privacy boundary filtering and metadata matching.
        """
        if not query or not query.strip():
            return []

        # 1. Embed query
        query_embed = self.embedding_provider.embed_text(query)
        q_vec = query_embed.vector

        # 2. Fetch candidates from database joined with embeddings
        cloud_safe = search_filter.cloud_safe_only if search_filter else False
        privacy_levels = search_filter.privacy_levels if search_filter else None
        candidates = self.repo.get_memories_with_embeddings(
            cloud_safe_only=cloud_safe,
            privacy_levels=privacy_levels,
            status=MemoryStatus.ACTIVE
        )

        if not candidates:
            return []

        scored_items: List[Tuple[float, MemoryRecord]] = []
        for rec, m_vec in candidates:
            # Metadata pre-filtering
            if search_filter:
                if search_filter.memory_types and rec.memory_type not in search_filter.memory_types:
                    continue
                if search_filter.min_importance > 1 and rec.importance < search_filter.min_importance:
                    continue
                if search_filter.min_confidence > 0.0 and rec.confidence < search_filter.min_confidence:
                    continue
                if search_filter.project_filter:
                    p_target = search_filter.project_filter.lower()
                    if rec.metadata.get("project", "").lower() != p_target and p_target not in rec.content.lower():
                        continue
                if search_filter.user_id:
                    rec_user = rec.metadata.get("user_id") or (rec.source_id if rec.source_id == search_filter.user_id else None)
                    if rec_user != search_filter.user_id:
                        continue
                if search_filter.conversation_id:
                    rec_conv = rec.metadata.get("conversation_id") or (rec.source_id if rec.source_id == search_filter.conversation_id else None)
                    if rec_conv != search_filter.conversation_id:
                        continue

            # Dot product equals cosine similarity since both are L2-normalized
            sim = float(np.dot(q_vec, m_vec))
            # Clip between -1.0 and 1.0
            sim = max(-1.0, min(1.0, sim))
            scored_items.append((sim, rec))

        # Sort descending by cosine similarity
        scored_items.sort(key=lambda x: x[0], reverse=True)

        results: List[RetrievalResultItem] = []
        for sim, rec in scored_items:
            if sim < self.config.min_similarity_threshold:
                continue
            if len(results) >= limit:
                break
            # Normalize cosine (-1..1) to (0..1) for relevance score
            norm_sim = max(0.0, sim)
            results.append(
                RetrievalResultItem(
                    memory_id=rec.id,
                    content=rec.content,
                    relevance_score=norm_sim,
                    similarity_score=sim,
                    lexical_score=None,
                    importance=rec.importance,
                    confidence=rec.confidence,
                    provenance={
                        "source_type": rec.source_type.value,
                        "source_id": rec.source_id,
                        "created_at": rec.created_at,
                        "last_seen": rec.last_seen
                    },
                    privacy_level=rec.privacy_level.value,
                    retrieval_method=RetrievalMethod.SEMANTIC,
                    metadata=rec.metadata
                )
            )

        return results

    # -------------------------------------------------------------
    # 3. HYBRID RETRIEVAL (RRF & Weighted Score Fusion)
    # -------------------------------------------------------------
    def search_hybrid(
        self,
        query: str,
        search_filter: Optional[MemorySearchFilter] = None,
        limit: int = 10,
        config: Optional[HybridRetrievalConfig] = None
    ) -> List[RetrievalResultItem]:
        """
        Combines lexical BM25 and dense semantic retrieval using
        Reciprocal Rank Fusion (RRF) or Weighted Score Fusion (WSF).
        Incorporates importance boost and recency decay.
        """
        if not query or not query.strip():
            return []

        # Filter out empty token queries
        import re
        tokens = re.findall(r"[^\s\.,!?:;\"'()\[\]{}<>/\\#*`~_+\-=]+", query.lower())
        if not tokens:
            return []

        cfg = config or self.config
        fetch_k = max(20, limit * 2)

        # 1. Fetch lexical candidates
        lexical_hits = self.search_lexical(query, search_filter=search_filter, limit=fetch_k)

        # 2. Fetch semantic candidates
        semantic_hits = self.search_semantic(query, search_filter=search_filter, limit=fetch_k)

        # Collect union of memory candidates
        all_mem_ids = set()
        lex_map: Dict[str, Tuple[int, RetrievalResultItem]] = {}
        for rank, item in enumerate(lexical_hits):
            lex_map[item.memory_id] = (rank + 1, item)
            all_mem_ids.add(item.memory_id)

        sem_map: Dict[str, Tuple[int, RetrievalResultItem]] = {}
        for rank, item in enumerate(semantic_hits):
            sem_map[item.memory_id] = (rank + 1, item)
            all_mem_ids.add(item.memory_id)

        if not all_mem_ids:
            return []

        fusion_mode = cfg.fusion_mode.lower()
        scored_results: List[RetrievalResultItem] = []

        for mem_id in all_mem_ids:
            lex_entry = lex_map.get(mem_id)
            sem_entry = sem_map.get(mem_id)

            # Representative item
            rep_item = (sem_entry[1] if sem_entry else lex_entry[1])  # type: ignore

            importance_factor = rep_item.importance / 10.0
            last_seen = rep_item.provenance.get("last_seen", time.time())
            recency_factor = compute_recency_score(last_seen, cfg.recency_half_life_days)

            lex_score = lex_entry[1].lexical_score if lex_entry else 0.0
            sem_sim = sem_entry[1].similarity_score if sem_entry else 0.0
            norm_sem = max(0.0, sem_sim)

            if fusion_mode == "rrf":
                # Reciprocal Rank Fusion calculation
                rrf_score = 0.0
                if lex_entry:
                    rrf_score += cfg.weight_lexical / (cfg.rrf_k + lex_entry[0])
                if sem_entry:
                    rrf_score += cfg.weight_semantic / (cfg.rrf_k + sem_entry[0])

                # Normalize RRF to 0..1 scale based on max single-source theoretical rank
                max_rrf = (cfg.weight_lexical + cfg.weight_semantic) / (cfg.rrf_k + 1)
                norm_rrf = rrf_score / max_rrf if max_rrf > 0 else 0.0

                # Apply subtle importance & recency adjustment without flattening ranks
                final_score = norm_rrf * (1.0 + cfg.weight_importance * (importance_factor - 0.5)) * (1.0 + cfg.weight_recency * (recency_factor - 0.5))
                method = RetrievalMethod.HYBRID_RRF

            else:  # 'weighted'
                # Normalized linear weighted score fusion
                w_total = cfg.weight_lexical + cfg.weight_semantic + cfg.weight_importance + cfg.weight_recency
                final_score = (
                    cfg.weight_lexical * lex_score +
                    cfg.weight_semantic * norm_sem +
                    cfg.weight_importance * importance_factor +
                    cfg.weight_recency * recency_factor
                ) / w_total
                method = RetrievalMethod.HYBRID_WEIGHTED

            if final_score >= cfg.min_score_threshold:
                scored_results.append(
                    RetrievalResultItem(
                        memory_id=mem_id,
                        content=rep_item.content,
                        relevance_score=final_score,
                        similarity_score=sem_sim if sem_entry else None,
                        lexical_score=lex_score if lex_entry else None,
                        importance=rep_item.importance,
                        confidence=rep_item.confidence,
                        provenance=rep_item.provenance,
                        privacy_level=rep_item.privacy_level,
                        retrieval_method=method,
                        metadata=rep_item.metadata
                    )
                )

        # Sort descending by fused relevance score
        scored_results.sort(key=lambda x: x.relevance_score, reverse=True)

        # Normalize top score to 1.0 for output readability if results exist
        if scored_results:
            top_val = scored_results[0].relevance_score
            if top_val > 0.0:
                for it in scored_results:
                    it.relevance_score = round(it.relevance_score / top_val, 4)

        return scored_results[:limit]
