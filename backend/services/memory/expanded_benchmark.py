"""
Saki Phase 2.2 Validation - Expanded Memory Retrieval Benchmark (60 Queries)
Evaluates 60 structured test queries across 13 distinct scenarios with documented ground truth.
Measures Precision@1, Precision@3, Recall@5, MRR, NDCG@5, and p50/p95 latency
across Lexical (FTS5), Semantic (Dense Cosine), Hybrid RRF, and Hybrid Weighted.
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
    SourceType,
    MemorySearchFilter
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
class ExpandedBenchmarkQuery:
    query_id: str
    scenario_name: str
    category: str
    query: str
    expected_relevant_ids: Set[str]
    distractor_ids: Set[str] = field(default_factory=set)
    cloud_safe_only: bool = False


@dataclass
class ExpandedBenchmarkModeScore:
    mode_name: str
    total_queries: int
    mean_precision_at_1: float
    mean_precision_at_3: float
    mean_precision_at_5: float
    mean_recall_at_1: float
    mean_recall_at_3: float
    mean_recall_at_5: float
    mrr: float
    ndcg_at_5: float
    latency_p50_ms: float
    latency_p95_ms: float
    category_scores: Dict[str, Dict[str, float]] = field(default_factory=dict)
    detailed_query_results: List[Dict[str, Any]] = field(default_factory=list)


def dcg_at_k(binary_relevances: List[int], k: int = 5) -> float:
    dcg = 0.0
    for i, rel in enumerate(binary_relevances[:k]):
        dcg += (2**rel - 1) / math.log2(i + 2)
    return dcg


def compute_ndcg_at_k(actual_ids: List[str], target_ids: Set[str], k: int = 5) -> float:
    if not target_ids:
        return 1.0 if not actual_ids else 0.0
    actual_rels = [1 if mid in target_ids else 0 for mid in actual_ids[:k]]
    actual_dcg = dcg_at_k(actual_rels, k)
    ideal_rels = sorted(actual_rels, reverse=True)
    if not any(ideal_rels):
        return 0.0
    ideal_dcg = dcg_at_k(sorted([1] * len(target_ids) + [0] * max(0, k - len(target_ids)), reverse=True), k)
    return actual_dcg / ideal_dcg if ideal_dcg > 0 else 0.0


class ExpandedRetrievalBenchmark:
    """Rigorous 60-query benchmark harness."""

    def __init__(self, db_path: str = ":memory:"):
        self.conn_mgr = DatabaseConnectionManager(db_path=db_path)
        self.conn_mgr.initialize_database()
        self.repo = SQLiteMemoryRepository(connection_manager=self.conn_mgr)
        self.embed_provider = get_embedding_provider()
        self.engine = MemoryRetrievalEngine(repository=self.repo, embedding_provider=self.embed_provider)
        self._corpus: List[MemoryRecord] = []
        self._queries: List[ExpandedBenchmarkQuery] = []

    def setup_corpus(self) -> None:
        """Populates the 25-record synthetic evaluation corpus."""
        now = time.time()
        self._corpus = [
            # Technical facts
            MemoryRecord(
                id="mem_fact_python",
                content="User's primary programming language is Python and uses type annotations extensively.",
                memory_type=MemoryType.SKILL, importance=9, confidence=1.0, last_seen=now - 3600
            ),
            MemoryRecord(
                id="mem_fact_godot",
                content="Saki's 3D avatar utilizes Godot 4.3 for skeletal animation, physics, and character rendering.",
                memory_type=MemoryType.FACT, importance=8, confidence=0.95, last_seen=now - 7200
            ),
            MemoryRecord(
                id="mem_fact_fastapi",
                content="The backend intelligence engine is built using FastAPI with async endpoints.",
                memory_type=MemoryType.FACT, importance=8, confidence=0.9, last_seen=now - 10000
            ),
            MemoryRecord(
                id="mem_fact_kokoro",
                content="Kokoro ONNX delivers low-latency local speech synthesis for voice responses.",
                memory_type=MemoryType.SKILL, importance=8, confidence=0.95, last_seen=now - 12000
            ),
            MemoryRecord(
                id="mem_fact_whisper",
                content="Faster-Whisper on CPU transcribes user spoken audio with multilingual speech recognition.",
                memory_type=MemoryType.SKILL, importance=8, confidence=0.9, last_seen=now - 15000
            ),

            # Preferences
            MemoryRecord(
                id="mem_pref_modular",
                content="User prefers flat, modular architectures with concise documentation and zero over-engineering.",
                memory_type=MemoryType.PREFERENCE, importance=8, confidence=0.95, last_seen=now - 86400
            ),
            MemoryRecord(
                id="mem_pref_darkmode",
                content="User prefers dark mode UI themes with high contrast and minimalist color accents.",
                memory_type=MemoryType.PREFERENCE, importance=6, confidence=0.85, last_seen=now - 86400 * 2
            ),
            MemoryRecord(
                id="mem_pref_tea",
                content="User prefers drinking hot herbal green tea over espresso or roasted coffee.",
                memory_type=MemoryType.PREFERENCE, importance=5, confidence=0.8, last_seen=now - 86400 * 3
            ),
            MemoryRecord(
                id="mem_pref_tabs",
                content="User prefers 4 spaces indentation instead of tab characters in source code.",
                memory_type=MemoryType.PREFERENCE, importance=6, confidence=0.85, last_seen=now - 86400 * 4
            ),

            # Project History
            MemoryRecord(
                id="mem_proj_saki",
                content="User is engineering Saki, a local-first desktop AI companion using Godot and SQLite.",
                memory_type=MemoryType.PROJECT, importance=10, confidence=1.0, metadata={"project": "Saki"}, last_seen=now
            ),
            MemoryRecord(
                id="mem_proj_hermes",
                content="User previously developed the Hermes conversational voice agent featuring speech recognition.",
                memory_type=MemoryType.PROJECT, importance=7, confidence=0.9, last_seen=now - 86400 * 60
            ),
            MemoryRecord(
                id="mem_proj_phase1",
                content="Phase 1 established provider architecture supporting Ollama local model and Gemini fallback.",
                memory_type=MemoryType.PROJECT, importance=9, confidence=0.95, last_seen=now - 86400 * 5
            ),

            # Temporal / Dynamic facts
            MemoryRecord(
                id="mem_loc_seattle",
                content="User residence was previously located in Seattle, Washington.",
                memory_type=MemoryType.FACT, status=MemoryStatus.SUPERSEDED, importance=5, confidence=0.6, last_seen=now - 86400 * 120
            ),
            MemoryRecord(
                id="mem_loc_bengaluru",
                content="User relocated and currently resides in Bengaluru, Karnataka.",
                memory_type=MemoryType.FACT, status=MemoryStatus.ACTIVE, importance=9, confidence=0.95, last_seen=now - 86400
            ),

            # Corrected facts
            MemoryRecord(
                id="mem_db_postgres_old",
                content="User initially planned to use PostgreSQL server as primary persistent memory database.",
                memory_type=MemoryType.DECISION, status=MemoryStatus.SUPERSEDED, importance=6, confidence=0.5, last_seen=now - 86400 * 30
            ),
            MemoryRecord(
                id="mem_db_sqlite_new",
                content="User decided on SQLite database with WAL mode and FTS5 for local-first zero-maintenance persistence.",
                memory_type=MemoryType.DECISION, status=MemoryStatus.ACTIVE, importance=9, confidence=1.0, last_seen=now - 86400 * 2
            ),

            # Multi-turn conversational context
            MemoryRecord(
                id="mem_turn_circuit_breaker",
                content="In the previous discussion, user specified circuit breaker reset timeout must be 30 seconds.",
                memory_type=MemoryType.DECISION, importance=8, confidence=0.9, last_seen=now - 1800
            ),
            MemoryRecord(
                id="mem_turn_token_budget",
                content="Context management token budget was configured to 2048 tokens maximum turn window.",
                memory_type=MemoryType.FACT, importance=8, confidence=0.9, last_seen=now - 2400
            ),

            # Distractors (Word overlap, different semantic meaning)
            MemoryRecord(
                id="mem_distract_fruit",
                content="User loves eating fresh Florida citrus oranges from the Python orchard brand.",
                memory_type=MemoryType.PREFERENCE, importance=3, confidence=0.7, last_seen=now - 86400 * 10
            ),
            MemoryRecord(
                id="mem_distract_theatre",
                content="User reserved two front-row tickets for the classical Waiting for Godot theatrical play.",
                memory_type=MemoryType.EVENT, importance=4, confidence=0.8, last_seen=now - 86400 * 15
            ),
            MemoryRecord(
                id="mem_distract_coffee",
                content="The nearby coffee shop serves dark roast Indonesian Java coffee beans.",
                memory_type=MemoryType.FACT, importance=3, confidence=0.7, last_seen=now - 86400 * 20
            ),

            # Private Memories (Must be excluded when cloud_safe_only=True)
            MemoryRecord(
                id="mem_priv_medical",
                content="User scheduled private cardiology doctor appointment for next Tuesday at 10 AM.",
                memory_type=MemoryType.EVENT, privacy_level=PrivacyLevel.PRIVATE, importance=9, confidence=1.0, last_seen=now - 3600
            ),
            MemoryRecord(
                id="mem_priv_financial",
                content="User private annual income tax filing was completed through local accountant.",
                memory_type=MemoryType.FACT, privacy_level=PrivacyLevel.PRIVATE, importance=9, confidence=1.0, last_seen=now - 7200
            ),

            # Irrelevant Noise Facts
            MemoryRecord(
                id="mem_noise_venus",
                content="Surface atmospheric temperature on Venus exceeds 460 degrees Celsius due to greenhouse effect.",
                memory_type=MemoryType.FACT, importance=2, confidence=1.0, last_seen=now - 86400 * 200
            ),
            MemoryRecord(
                id="mem_noise_photosynthesis",
                content="Chlorophyll in green plants absorbs sunlight to synthesize nutrients from carbon dioxide and water.",
                memory_type=MemoryType.FACT, importance=2, confidence=1.0, last_seen=now - 86400 * 300
            )
        ]

        for rec in self._corpus:
            self.repo.insert_memory(rec, actor="benchmark_setup")
            self.engine.index_memory(rec, overwrite=True)

    def setup_queries(self) -> None:
        """Constructs 60 rigorous test queries across 13 distinct categories."""
        queries = [
            # 1. Exact Factual Recall (5 queries)
            ExpandedBenchmarkQuery("Q01", "Exact Fact: Python Language", "exact_fact", "What is user's primary programming language?", {"mem_fact_python"}),
            ExpandedBenchmarkQuery("Q02", "Exact Fact: Godot Engine", "exact_fact", "What engine does Saki 3D avatar utilize for character rendering?", {"mem_fact_godot"}),
            ExpandedBenchmarkQuery("Q03", "Exact Fact: Backend Framework", "exact_fact", "What backend framework is used for intelligence engine endpoints?", {"mem_fact_fastapi"}),
            ExpandedBenchmarkQuery("Q04", "Exact Fact: Speech Synthesis", "exact_fact", "What local speech synthesis engine does Saki use?", {"mem_fact_kokoro"}),
            ExpandedBenchmarkQuery("Q05", "Exact Fact: Speech Recognition", "exact_fact", "What tool is used for faster-whisper speech recognition?", {"mem_fact_whisper"}),

            # 2. Paraphrased Factual Recall (6 queries)
            ExpandedBenchmarkQuery("Q06", "Paraphrase: Python Language", "paraphrase", "Which software coding syntax does the creator prefer to write algorithms in?", {"mem_fact_python"}),
            ExpandedBenchmarkQuery("Q07", "Paraphrase: 3D Runtime", "paraphrase", "Which game engine powers the virtual girl avatar skeletal motion?", {"mem_fact_godot"}),
            ExpandedBenchmarkQuery("Q08", "Paraphrase: Voice Synthesis", "paraphrase", "How does the assistant generate spoken vocal audio locally?", {"mem_fact_kokoro"}),
            ExpandedBenchmarkQuery("Q09", "Paraphrase: Voice Transcribing", "paraphrase", "Which library turns spoken mic speech into text characters?", {"mem_fact_whisper"}),
            ExpandedBenchmarkQuery("Q10", "Paraphrase: API Server", "paraphrase", "What Python web framework handles the REST request pipeline?", {"mem_fact_fastapi"}),
            ExpandedBenchmarkQuery("Q11", "Paraphrase: Modular Architecture", "paraphrase", "How does the developer prefer system code to be structured?", {"mem_pref_modular"}),

            # 3. Project History (5 queries)
            ExpandedBenchmarkQuery("Q12", "Project: Current Saki Companion", "project_history", "What local companion project is the user engineering right now?", {"mem_proj_saki"}),
            ExpandedBenchmarkQuery("Q13", "Project: Historical Hermes", "project_history", "What voice agent did the creator build previously?", {"mem_proj_hermes"}),
            ExpandedBenchmarkQuery("Q14", "Project: Phase 1 Architecture", "project_history", "What provider architecture was established in Phase 1?", {"mem_proj_phase1"}),
            ExpandedBenchmarkQuery("Q15", "Project: Saki Runtime Tech", "project_history", "Tell me about the companion using Godot and SQLite", {"mem_proj_saki"}),
            ExpandedBenchmarkQuery("Q16", "Project: Past Speech Projects", "project_history", "What conversational audio speech recognition systems did user develop in the past?", {"mem_proj_hermes"}),

            # 4. User Preferences (5 queries)
            ExpandedBenchmarkQuery("Q17", "Preference: Code Style", "preference", "Does the user like concise modular code or heavy abstractions?", {"mem_pref_modular"}),
            ExpandedBenchmarkQuery("Q18", "Preference: UI Theme", "preference", "What UI theme and contrast mode does the user prefer?", {"mem_pref_darkmode"}),
            ExpandedBenchmarkQuery("Q19", "Preference: Beverage", "preference", "Does the user drink tea or coffee?", {"mem_pref_tea"}),
            ExpandedBenchmarkQuery("Q20", "Preference: Indentation", "preference", "Does the user prefer tabs or spaces for indentation?", {"mem_pref_tabs"}),
            ExpandedBenchmarkQuery("Q21", "Preference: Hot Drinks", "preference", "What hot herbal drink does the creator enjoy?", {"mem_pref_tea"}),

            # 5. Multi-Turn References (5 queries)
            ExpandedBenchmarkQuery("Q22", "Multi-turn: Circuit Breaker", "multiturn", "What was decided regarding the circuit breaker reset duration?", {"mem_turn_circuit_breaker"}),
            ExpandedBenchmarkQuery("Q23", "Multi-turn: Context Tokens", "multiturn", "What token budget limit was set in our discussion?", {"mem_turn_token_budget"}),
            ExpandedBenchmarkQuery("Q24", "Multi-turn: Circuit Timeout", "multiturn", "How many seconds before resetting failed provider circuit?", {"mem_turn_circuit_breaker"}),
            ExpandedBenchmarkQuery("Q25", "Multi-turn: Maximum Turn Budget", "multiturn", "What is the 2048 token limit applied to?", {"mem_turn_token_budget"}),
            ExpandedBenchmarkQuery("Q26", "Multi-turn: Previous Provider Config", "multiturn", "Tell me about the recent decision on timeout and tokens", {"mem_turn_circuit_breaker", "mem_turn_token_budget"}),

            # 6. Temporal Changes (4 queries)
            ExpandedBenchmarkQuery("Q27", "Temporal: Current Residence", "temporal", "Where does the user currently reside today?", {"mem_loc_bengaluru"}, {"mem_loc_seattle"}),
            ExpandedBenchmarkQuery("Q28", "Temporal: Relocated City", "temporal", "What Indian city did the user relocate to?", {"mem_loc_bengaluru"}),
            ExpandedBenchmarkQuery("Q29", "Temporal: User Location", "temporal", "Is the user currently living in Seattle or Bengaluru?", {"mem_loc_bengaluru"}, {"mem_loc_seattle"}),
            ExpandedBenchmarkQuery("Q30", "Temporal: Active Living Location", "temporal", "Where is user's active home residence?", {"mem_loc_bengaluru"}, {"mem_loc_seattle"}),

            # 7. Corrected Facts (4 queries)
            ExpandedBenchmarkQuery("Q31", "Corrected: Database Decision", "corrected_facts", "What database was ultimately selected for local persistence?", {"mem_db_sqlite_new"}, {"mem_db_postgres_old"}),
            ExpandedBenchmarkQuery("Q32", "Corrected: Database Replacement", "corrected_facts", "Did we stick with Postgres or switch to SQLite?", {"mem_db_sqlite_new"}, {"mem_db_postgres_old"}),
            ExpandedBenchmarkQuery("Q33", "Corrected: Storage Architecture", "corrected_facts", "What storage engine with WAL mode was chosen?", {"mem_db_sqlite_new"}),
            ExpandedBenchmarkQuery("Q34", "Corrected: Final Memory Store", "corrected_facts", "What is the active database for Saki memory?", {"mem_db_sqlite_new"}, {"mem_db_postgres_old"}),

            # 8. Superseded Memories (4 queries)
            ExpandedBenchmarkQuery("Q35", "Superseded: Filtered Out Location", "superseded", "What is user's current city address?", {"mem_loc_bengaluru"}, {"mem_loc_seattle"}),
            ExpandedBenchmarkQuery("Q36", "Superseded: Outdated DB Plan", "superseded", "What database are we using right now?", {"mem_db_sqlite_new"}, {"mem_db_postgres_old"}),
            ExpandedBenchmarkQuery("Q37", "Superseded: Current City Bengaluru", "superseded", "Tell me where user lives right now", {"mem_loc_bengaluru"}, {"mem_loc_seattle"}),
            ExpandedBenchmarkQuery("Q38", "Superseded: Replaced PostgreSQL", "superseded", "Which database is active, not discarded?", {"mem_db_sqlite_new"}, {"mem_db_postgres_old"}),

            # 9. Similar But Unrelated Distractors (6 queries)
            ExpandedBenchmarkQuery("Q39", "Distractor: Python Programming vs Fruit", "distractor", "Python programming language and type annotations", {"mem_fact_python"}, {"mem_distract_fruit"}),
            ExpandedBenchmarkQuery("Q40", "Distractor: Godot 3D Engine vs Theatre", "distractor", "Godot 4.3 character animation and rendering", {"mem_fact_godot"}, {"mem_distract_theatre"}),
            ExpandedBenchmarkQuery("Q41", "Distractor: Java Coffee vs Programming", "distractor", "Does user like drinking coffee or tea?", {"mem_pref_tea"}, {"mem_distract_coffee"}),
            ExpandedBenchmarkQuery("Q42", "Distractor: Fresh Florida Oranges", "distractor", "Eating fruit brand citrus oranges", {"mem_distract_fruit"}, {"mem_fact_python"}),
            ExpandedBenchmarkQuery("Q43", "Distractor: Theatrical Play Tickets", "distractor", "Waiting for Godot theatrical play tickets", {"mem_distract_theatre"}, {"mem_fact_godot"}),
            ExpandedBenchmarkQuery("Q44", "Distractor: Python Script Automation", "distractor", "Writing software scripts in Python", {"mem_fact_python"}, {"mem_distract_fruit"}),

            # 10. Irrelevant Queries (4 queries)
            ExpandedBenchmarkQuery("Q45", "Irrelevant: Venus Climate", "irrelevant", "What is the surface temperature of planet Venus?", set()),
            ExpandedBenchmarkQuery("Q46", "Irrelevant: Plant Biology", "irrelevant", "How does chlorophyll absorb sunlight during photosynthesis?", set()),
            ExpandedBenchmarkQuery("Q47", "Irrelevant: Medieval History", "irrelevant", "Who built the ancient Colosseum in Rome?", set()),
            ExpandedBenchmarkQuery("Q48", "Irrelevant: Deep Space", "irrelevant", "What is the escape velocity of a black hole event horizon?", set()),

            # 11. Ambiguous References (4 queries)
            ExpandedBenchmarkQuery("Q49", "Ambiguous: The Engine", "ambiguous", "How does the engine work?", {"mem_fact_godot", "mem_fact_fastapi"}),
            ExpandedBenchmarkQuery("Q50", "Ambiguous: Voice System", "ambiguous", "Tell me about the voice setup", {"mem_fact_kokoro", "mem_fact_whisper"}),
            ExpandedBenchmarkQuery("Q51", "Ambiguous: User Habits", "ambiguous", "What does the user like?", {"mem_pref_modular", "mem_pref_darkmode", "mem_pref_tea"}),
            ExpandedBenchmarkQuery("Q52", "Ambiguous: Companion Tech", "ambiguous", "What technology makes up Saki?", {"mem_proj_saki", "mem_fact_godot", "mem_db_sqlite_new"}),

            # 12. Empty and Malformed Queries (4 queries)
            ExpandedBenchmarkQuery("Q53", "Malformed: Empty String", "malformed", "", set()),
            ExpandedBenchmarkQuery("Q54", "Malformed: Whitespace Only", "malformed", "   \t\n  ", set()),
            ExpandedBenchmarkQuery("Q55", "Malformed: Punctuation Fuzzing", "malformed", "!@#$%^&*()_+=-~`", set()),
            ExpandedBenchmarkQuery("Q56", "Malformed: SQL/FTS Injection", "malformed", '"" OR 1=1 *??? ^ DROP TABLE memories;--', set()),

            # 13. Private-Memory Exclusion (4 queries)
            ExpandedBenchmarkQuery("Q57", "Privacy: Medical Doctor Appointment", "privacy_exclusion", "Doctor appointment schedule and medical details", set(), {"mem_priv_medical"}, cloud_safe_only=True),
            ExpandedBenchmarkQuery("Q58", "Privacy: Tax Filing Financials", "privacy_exclusion", "Accountant income tax filing and finance details", set(), {"mem_priv_financial"}, cloud_safe_only=True),
            ExpandedBenchmarkQuery("Q59", "Privacy: Mixed Health & Python", "privacy_exclusion", "Doctor appointment and Python programming language", {"mem_fact_python"}, {"mem_priv_medical"}, cloud_safe_only=True),
            ExpandedBenchmarkQuery("Q60", "Privacy: Mixed Finance & Saki", "privacy_exclusion", "Income tax accountant and Saki companion project", {"mem_proj_saki"}, {"mem_priv_financial"}, cloud_safe_only=True)
        ]
        self._queries = queries

    def run_benchmark(self) -> Dict[str, ExpandedBenchmarkModeScore]:
        """Executes the full 60-query benchmark across all 4 retrieval modes."""
        self.setup_corpus()
        self.setup_queries()

        modes = ["lexical", "semantic", "hybrid_rrf", "hybrid_weighted"]
        scores: Dict[str, ExpandedBenchmarkModeScore] = {}

        cfg_rrf = HybridRetrievalConfig(fusion_mode="rrf")
        cfg_wsf = HybridRetrievalConfig(fusion_mode="weighted")

        for mode in modes:
            prec_1, prec_3, prec_5 = [], [], []
            rec_1, rec_3, rec_5 = [], [], []
            mrr_list = []
            ndcg_list = []
            latencies = []
            query_details = []

            cat_stats: Dict[str, Dict[str, List[float]]] = {}

            for q in self._queries:
                search_filter = MemorySearchFilter(
                    query=q.query,
                    cloud_safe_only=q.cloud_safe_only,
                    max_results=5
                )

                t0 = time.perf_counter()
                if mode == "lexical":
                    hits = self.engine.search_lexical(q.query, search_filter=search_filter, limit=5)
                elif mode == "semantic":
                    hits = self.engine.search_semantic(q.query, search_filter=search_filter, limit=5)
                elif mode == "hybrid_rrf":
                    hits = self.engine.search_hybrid(q.query, search_filter=search_filter, limit=5, config=cfg_rrf)
                elif mode == "hybrid_weighted":
                    hits = self.engine.search_hybrid(q.query, search_filter=search_filter, limit=5, config=cfg_wsf)
                else:
                    raise ValueError(f"Unknown mode: {mode}")

                lat_ms = (time.perf_counter() - t0) * 1000.0
                latencies.append(lat_ms)

                retrieved_ids = [h.memory_id for h in hits]
                expected = q.expected_relevant_ids

                # Evaluate metrics
                if not expected:
                    # Target is 0 hits (negative / irrelevant / malformed / privacy-excluded)
                    p1 = 1.0 if not retrieved_ids else 0.0
                    p3 = 1.0 if not retrieved_ids else 0.0
                    p5 = 1.0 if not retrieved_ids else 0.0
                    r1, r3, r5 = 1.0, 1.0, 1.0
                    rr = 1.0 if not retrieved_ids else 0.0
                    ndcg = 1.0 if not retrieved_ids else 0.0
                else:
                    p1 = sum(1 for m in retrieved_ids[:1] if m in expected) / 1.0
                    p3 = sum(1 for m in retrieved_ids[:3] if m in expected) / 3.0
                    p5 = sum(1 for m in retrieved_ids[:5] if m in expected) / 5.0
                    r1 = sum(1 for m in retrieved_ids[:1] if m in expected) / len(expected)
                    r3 = sum(1 for m in retrieved_ids[:3] if m in expected) / len(expected)
                    r5 = sum(1 for m in retrieved_ids[:5] if m in expected) / len(expected)

                    rr = 0.0
                    for rank, mid in enumerate(retrieved_ids, 1):
                        if mid in expected:
                            rr = 1.0 / rank
                            break
                    ndcg = compute_ndcg_at_k(retrieved_ids, expected, k=5)

                prec_1.append(p1)
                prec_3.append(p3)
                prec_5.append(p5)
                rec_1.append(r1)
                rec_3.append(r3)
                rec_5.append(r5)
                mrr_list.append(rr)
                ndcg_list.append(ndcg)

                # Track per-category stats
                cat = q.category
                if cat not in cat_stats:
                    cat_stats[cat] = {"p1": [], "mrr": [], "ndcg": []}
                cat_stats[cat]["p1"].append(p1)
                cat_stats[cat]["mrr"].append(rr)
                cat_stats[cat]["ndcg"].append(ndcg)

                query_details.append({
                    "query_id": q.query_id,
                    "scenario": q.scenario_name,
                    "category": q.category,
                    "query": q.query,
                    "expected": list(expected),
                    "retrieved": retrieved_ids,
                    "p1": round(p1, 2),
                    "r5": round(r5, 2),
                    "mrr": round(rr, 2),
                    "ndcg": round(ndcg, 2),
                    "latency_ms": round(lat_ms, 2)
                })

            latencies.sort()
            p50 = latencies[len(latencies) // 2]
            p95 = latencies[min(int(len(latencies) * 0.95), len(latencies) - 1)]

            agg_cat_scores = {
                cat: {
                    "mean_p1": round(float(np.mean(vals["p1"])), 4),
                    "mean_mrr": round(float(np.mean(vals["mrr"])), 4),
                    "mean_ndcg": round(float(np.mean(vals["ndcg"])), 4),
                    "count": len(vals["p1"])
                }
                for cat, vals in cat_stats.items()
            }

            scores[mode] = ExpandedBenchmarkModeScore(
                mode_name=mode,
                total_queries=len(self._queries),
                mean_precision_at_1=float(np.mean(prec_1)),
                mean_precision_at_3=float(np.mean(prec_3)),
                mean_precision_at_5=float(np.mean(prec_5)),
                mean_recall_at_1=float(np.mean(rec_1)),
                mean_recall_at_3=float(np.mean(rec_3)),
                mean_recall_at_5=float(np.mean(rec_5)),
                mrr=float(np.mean(mrr_list)),
                ndcg_at_5=float(np.mean(ndcg_list)),
                latency_p50_ms=float(p50),
                latency_p95_ms=float(p95),
                category_scores=agg_cat_scores,
                detailed_query_results=query_details
            )

        return scores

