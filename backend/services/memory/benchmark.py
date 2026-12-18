"""
Saki Phase 2.2 - Memory Retrieval Evaluation & Benchmark Harness
Generates an evaluation dataset covering 8 distinct memory retrieval scenarios.
Measures Precision@k, Recall@k, MRR, NDCG@5, and Latency across Lexical,
Semantic, Hybrid RRF, and Hybrid Weighted fusion modes.
"""

from dataclasses import dataclass, field
import math
import time
from typing import List, Dict, Any, Set, Tuple
import numpy as np

from backend.services.memory.models import (
    MemoryRecord,
    MemoryType,
    MemoryStatus,
    PrivacyLevel,
    SourceType
)
from backend.services.memory.connection import DatabaseConnectionManager
from backend.services.memory.repository import SQLiteMemoryRepository
from backend.services.memory.retrieval import (
    MemoryRetrievalEngine,
    HybridRetrievalConfig,
    RetrievalResultItem
)
from backend.services.memory.embeddings import get_embedding_provider


@dataclass
class BenchmarkQueryTestCase:
    """Evaluation test case with query and ground truth relevant memory IDs."""
    scenario_name: str
    query: str
    expected_relevant_ids: Set[str]
    negative_distractor_ids: Set[str] = field(default_factory=set)
    category: str = "general"


@dataclass
class BenchmarkModeScore:
    """Aggregated evaluation metrics for a single retrieval mode."""
    mode_name: str
    mean_precision_at_1: float
    mean_precision_at_3: float
    mean_precision_at_5: float
    mean_recall_at_1: float
    mean_recall_at_3: float
    mean_recall_at_5: float
    mrr: float
    ndcg_at_5: float
    mean_latency_ms: float
    p95_latency_ms: float
    per_scenario_results: List[Dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "mode_name": self.mode_name,
            "mean_precision_at_1": round(self.mean_precision_at_1, 4),
            "mean_precision_at_3": round(self.mean_precision_at_3, 4),
            "mean_precision_at_5": round(self.mean_precision_at_5, 4),
            "mean_recall_at_1": round(self.mean_recall_at_1, 4),
            "mean_recall_at_3": round(self.mean_recall_at_3, 4),
            "mean_recall_at_5": round(self.mean_recall_at_5, 4),
            "mrr": round(self.mrr, 4),
            "ndcg_at_5": round(self.ndcg_at_5, 4),
            "mean_latency_ms": round(self.mean_latency_ms, 2),
            "p95_latency_ms": round(self.p95_latency_ms, 2),
            "per_scenario_results": self.per_scenario_results
        }


def dcg_at_k(relevance_list: List[int], k: int = 5) -> float:
    """Calculates Discounted Cumulative Gain at rank k."""
    dcg = 0.0
    for i, rel in enumerate(relevance_list[:k]):
        dcg += (2**rel - 1) / math.log2(i + 2)
    return dcg


def ndcg_at_k(actual_ids: List[str], target_ids: Set[str], k: int = 5) -> float:
    """Computes Normalized Discounted Cumulative Gain at rank k."""
    if not target_ids:
        return 1.0 if not actual_ids else 0.0
    binary_rels = [1 if mid in target_ids else 0 for mid in actual_ids[:k]]
    actual_dcg = dcg_at_k(binary_rels, k)
    ideal_rels = sorted(binary_rels, reverse=True)
    if not any(ideal_rels):
        # All 0
        return 0.0
    ideal_dcg = dcg_at_k(sorted([1] * len(target_ids) + [0] * max(0, k - len(target_ids)), reverse=True), k)
    return actual_dcg / ideal_dcg if ideal_dcg > 0 else 0.0


class MemoryRetrievalBenchmark:
    """Benchmark runner executing systematic retrieval evaluations."""

    def __init__(self, db_path: str = ":memory:"):
        self.conn_mgr = DatabaseConnectionManager(db_path=db_path)
        self.conn_mgr.initialize_database()
        self.repo = SQLiteMemoryRepository(connection_manager=self.conn_mgr)
        self.embed_provider = get_embedding_provider()
        self.engine = MemoryRetrievalEngine(repository=self.repo, embedding_provider=self.embed_provider)
        self._corpus_records: List[MemoryRecord] = []
        self._test_cases: List[BenchmarkQueryTestCase] = []

    def populate_evaluation_corpus(self) -> None:
        """Seeds standard evaluation corpus covering all 8 benchmark categories."""
        now = time.time()
        corpus = [
            # 1. Exact Fact: Python programming
            MemoryRecord(
                id="mem_fact_python",
                content="User's primary programming language is Python and uses type annotations extensively.",
                memory_type=MemoryType.SKILL,
                importance=9,
                confidence=1.0,
                last_seen=now - 3600
            ),
            # 2. Preference: Clean modular architecture
            MemoryRecord(
                id="mem_pref_modular",
                content="User prefers flat, modular architectures with concise documentation and zero over-engineering.",
                memory_type=MemoryType.PREFERENCE,
                importance=8,
                confidence=0.95,
                last_seen=now - 7200
            ),
            # 3. Project: Saki local AI companion
            MemoryRecord(
                id="mem_proj_saki",
                content="User is engineering Saki, a local-first desktop AI companion using Godot 4.3 and SQLite.",
                memory_type=MemoryType.PROJECT,
                importance=10,
                confidence=1.0,
                metadata={"project": "Saki"},
                last_seen=now
            ),
            # 4. Historical Project: Hermes voice pipeline
            MemoryRecord(
                id="mem_proj_hermes",
                content="User previously developed the Hermes conversational voice agent featuring speech recognition.",
                memory_type=MemoryType.PROJECT,
                importance=7,
                confidence=0.9,
                last_seen=now - 86400 * 60
            ),
            # 5. Distractor: Python fruit brand (Keyword overlap, totally different semantic meaning)
            MemoryRecord(
                id="mem_distract_fruit",
                content="User loves eating fresh Florida citrus oranges from the Python orchard brand.",
                memory_type=MemoryType.PREFERENCE,
                importance=3,
                confidence=0.7,
                last_seen=now - 86400 * 10
            ),
            # 6. Distractor: Godot theatrical play (Keyword overlap with Godot engine)
            MemoryRecord(
                id="mem_distract_theatre",
                content="User reserved two front-row tickets for the classical Waiting for Godot theatrical play.",
                memory_type=MemoryType.EVENT,
                importance=4,
                confidence=0.8,
                last_seen=now - 86400 * 15
            ),
            # 7. Contradiction: Older superseded address
            MemoryRecord(
                id="mem_loc_old",
                content="User residence is located in Seattle, Washington.",
                memory_type=MemoryType.FACT,
                status=MemoryStatus.SUPERSEDED,
                importance=5,
                confidence=0.6,
                last_seen=now - 86400 * 120
            ),
            # 8. Contradiction: Active updated address
            MemoryRecord(
                id="mem_loc_active",
                content="User relocated and currently resides in Bengaluru, Karnataka.",
                memory_type=MemoryType.FACT,
                status=MemoryStatus.ACTIVE,
                importance=9,
                confidence=0.95,
                last_seen=now - 86400
            ),
            # 9. Irrelevant noise: Astronomy fact
            MemoryRecord(
                id="mem_noise_venus",
                content="Surface atmospheric temperature on Venus exceeds 460 degrees Celsius due to greenhouse effect.",
                memory_type=MemoryType.FACT,
                importance=2,
                confidence=1.0,
                last_seen=now - 86400 * 200
            ),
            # 10. Irrelevant noise: Biology fact
            MemoryRecord(
                id="mem_noise_biology",
                content="Chlorophyll in green plants absorbs sunlight to synthesize nutrients from carbon dioxide and water.",
                memory_type=MemoryType.FACT,
                importance=2,
                confidence=1.0,
                last_seen=now - 86400 * 300
            )
        ]

        self._corpus_records = corpus
        for rec in corpus:
            self.repo.insert_memory(rec, actor="benchmark_setup")
            self.engine.index_memory(rec, overwrite=True)

        # Build test cases
        self._test_cases = [
            BenchmarkQueryTestCase(
                scenario_name="Exact Fact Retrieval",
                query="What is user's primary programming language?",
                expected_relevant_ids={"mem_fact_python"},
                category="exact_fact"
            ),
            BenchmarkQueryTestCase(
                scenario_name="Paraphrased Semantic Retrieval",
                query="Which software coding syntax does the creator prefer to write algorithms in?",
                expected_relevant_ids={"mem_fact_python"},
                category="paraphrase"
            ),
            BenchmarkQueryTestCase(
                scenario_name="Historical Project Recall",
                query="What conversational audio voice project was created previously?",
                expected_relevant_ids={"mem_proj_hermes"},
                category="project_recall"
            ),
            BenchmarkQueryTestCase(
                scenario_name="Preference Retrieval",
                query="How does the creator like their system code organized?",
                expected_relevant_ids={"mem_pref_modular"},
                category="preference"
            ),
            BenchmarkQueryTestCase(
                scenario_name="Similar Word Distractor Discrimination",
                query="Python programming language and type annotations",
                expected_relevant_ids={"mem_fact_python"},
                negative_distractor_ids={"mem_distract_fruit"},
                category="distractor"
            ),
            BenchmarkQueryTestCase(
                scenario_name="Contradictory Fact Resolution",
                query="Where does the user currently live and reside?",
                expected_relevant_ids={"mem_loc_active"},
                negative_distractor_ids={"mem_loc_old"},
                category="contradiction"
            ),
            BenchmarkQueryTestCase(
                scenario_name="Irrelevant Out-of-Domain Query",
                query="What is the surface temperature of planet Venus in space?",
                expected_relevant_ids=set(),  # Should return empty or be discarded
                category="irrelevant"
            ),
            BenchmarkQueryTestCase(
                scenario_name="Malformed / Syntax Break Query",
                query='"" OR 1=1 *??? ^ DROP TABLE memories;--',
                expected_relevant_ids=set(),
                category="malformed"
            )
        ]

    def evaluate_mode(self, mode: str) -> BenchmarkModeScore:
        """Evaluates a single retrieval mode ('lexical', 'semantic', 'hybrid_rrf', 'hybrid_weighted')."""
        precisions_1: List[float] = []
        precisions_3: List[float] = []
        precisions_5: List[float] = []
        recalls_1: List[float] = []
        recalls_3: List[float] = []
        recalls_5: List[float] = []
        rr_list: List[float] = []
        ndcg_list: List[float] = []
        latencies_ms: List[float] = []
        scenario_results: List[Dict[str, Any]] = []

        cfg_rrf = HybridRetrievalConfig(fusion_mode="rrf")
        cfg_wsf = HybridRetrievalConfig(fusion_mode="weighted")

        for tc in self._test_cases:
            t0 = time.perf_counter()

            if mode == "lexical":
                hits = self.engine.search_lexical(tc.query, limit=5)
            elif mode == "semantic":
                hits = self.engine.search_semantic(tc.query, limit=5)
            elif mode == "hybrid_rrf":
                hits = self.engine.search_hybrid(tc.query, limit=5, config=cfg_rrf)
            elif mode == "hybrid_weighted":
                hits = self.engine.search_hybrid(tc.query, limit=5, config=cfg_wsf)
            else:
                raise ValueError(f"Unknown benchmark mode: {mode}")

            latency = (time.perf_counter() - t0) * 1000.0
            latencies_ms.append(latency)

            retrieved_ids = [h.memory_id for h in hits]

            # Precision & Recall metrics
            expected = tc.expected_relevant_ids
            if not expected:
                # For negative / irrelevant queries, 0 hits or no false positives is optimal
                p1 = 1.0 if not retrieved_ids else 0.0
                p3 = 1.0 if not retrieved_ids else 0.0
                p5 = 1.0 if not retrieved_ids else 0.0
                r1 = 1.0
                r3 = 1.0
                r5 = 1.0
                reciprocal_rank = 1.0 if not retrieved_ids else 0.0
                ndcg = 1.0 if not retrieved_ids else 0.0
            else:
                p1 = sum(1 for m in retrieved_ids[:1] if m in expected) / 1.0
                p3 = sum(1 for m in retrieved_ids[:3] if m in expected) / 3.0
                p5 = sum(1 for m in retrieved_ids[:5] if m in expected) / 5.0
                r1 = sum(1 for m in retrieved_ids[:1] if m in expected) / len(expected)
                r3 = sum(1 for m in retrieved_ids[:3] if m in expected) / len(expected)
                r5 = sum(1 for m in retrieved_ids[:5] if m in expected) / len(expected)

                # MRR calculation
                reciprocal_rank = 0.0
                for rank, mid in enumerate(retrieved_ids, 1):
                    if mid in expected:
                        reciprocal_rank = 1.0 / rank
                        break

                ndcg = ndcg_at_k(retrieved_ids, expected, k=5)

            precisions_1.append(p1)
            precisions_3.append(p3)
            precisions_5.append(p5)
            recalls_1.append(r1)
            recalls_3.append(r3)
            recalls_5.append(r5)
            rr_list.append(reciprocal_rank)
            ndcg_list.append(ndcg)

            scenario_results.append({
                "scenario": tc.scenario_name,
                "query": tc.query,
                "expected_ids": list(tc.expected_relevant_ids),
                "retrieved_ids": retrieved_ids,
                "top_score": round(hits[0].relevance_score, 4) if hits else 0.0,
                "p_at_1": round(p1, 2),
                "r_at_1": round(r1, 2),
                "mrr": round(reciprocal_rank, 2),
                "latency_ms": round(latency, 2)
            })

        latencies_ms.sort()
        p95_idx = int(0.95 * len(latencies_ms))
        p95_lat = latencies_ms[min(p95_idx, len(latencies_ms) - 1)]

        return BenchmarkModeScore(
            mode_name=mode,
            mean_precision_at_1=float(np.mean(precisions_1)),
            mean_precision_at_3=float(np.mean(precisions_3)),
            mean_precision_at_5=float(np.mean(precisions_5)),
            mean_recall_at_1=float(np.mean(recalls_1)),
            mean_recall_at_3=float(np.mean(recalls_3)),
            mean_recall_at_5=float(np.mean(recalls_5)),
            mrr=float(np.mean(rr_list)),
            ndcg_at_5=float(np.mean(ndcg_list)),
            mean_latency_ms=float(np.mean(latencies_ms)),
            p95_latency_ms=p95_lat,
            per_scenario_results=scenario_results
        )

    def run_full_comparative_benchmark(self) -> Dict[str, BenchmarkModeScore]:
        """Runs comparative evaluation across all 4 retrieval modes."""
        self.populate_evaluation_corpus()
        modes = ["lexical", "semantic", "hybrid_rrf", "hybrid_weighted"]
        scores: Dict[str, BenchmarkModeScore] = {}
        for m in modes:
            scores[m] = self.evaluate_mode(m)
        return scores

