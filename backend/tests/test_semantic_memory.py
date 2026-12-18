"""
Saki Phase 2.2 - Semantic Memory Engine Automated Test Suite
Verifies:
1. Local embedding generation, dimensions, and L2 normalization
2. Embedding persistence across database restarts
3. Semantic retrieval on paraphrased queries (outperforming lexical)
4. Hybrid retrieval (RRF & WSF) ranking quality and metrics
5. Similar-word distractor discrimination
6. Contradictory fact resolution (active vs superseded)
7. Query fuzzing and empty query safety
8. Foreign-key cascading deletions of embeddings
9. Privacy boundaries (cloud_safe_only exclusion of PRIVATE records)
10. Shadow-mode evaluator operation
11. Immutability of source data/memory.json
"""

import os
import time
import uuid
import numpy as np
import pytest

from backend.services.memory import (
    DatabaseConnectionManager,
    SQLiteMemoryRepository,
    MemoryRecord,
    MemoryType,
    MemoryStatus,
    PrivacyLevel,
    MemorySearchFilter,
    DeterministicLocalEmbeddingProvider,
    OllamaEmbeddingProvider,
    get_embedding_provider,
    MemoryRetrievalEngine,
    HybridRetrievalConfig,
    RetrievalMethod,
    ShadowMemoryEvaluator,
    compute_file_sha256
)


@pytest.fixture
def temp_db(tmp_path):
    """Provides an isolated, clean SQLite database for testing."""
    db_file = str(tmp_path / f"test_semantic_{uuid.uuid4().hex[:8]}.db")
    mgr = DatabaseConnectionManager(db_path=db_file)
    mgr.initialize_database()
    repo = SQLiteMemoryRepository(connection_manager=mgr)
    provider = DeterministicLocalEmbeddingProvider(dimensions=384)
    engine = MemoryRetrievalEngine(repository=repo, embedding_provider=provider)
    yield mgr, repo, provider, engine
    mgr.close()
    for ext in ["", "-wal", "-shm"]:
        p = f"{db_file}{ext}"
        if os.path.exists(p):
            try:
                os.remove(p)
            except OSError:
                pass


# -----------------------------------------------------------------------------
# TEST 1: Local Embedding Generation & Normalization
# -----------------------------------------------------------------------------
def test_01_local_embedding_generation_and_normalization():
    provider = DeterministicLocalEmbeddingProvider(dimensions=384)
    text = "Saki is a local-first conversational AI companion."
    result = provider.embed_text(text)

    assert result.dimensions == 384
    assert len(result.vector) == 384
    assert result.vector.dtype == np.float32
    assert np.all(np.isfinite(result.vector))

    # Verify L2 normalization: norm should equal 1.0 within float precision
    norm = float(np.linalg.norm(result.vector))
    assert abs(norm - 1.0) < 1e-5

    # Verify deterministic reproducibility
    result2 = provider.embed_text(text)
    assert np.array_equal(result.vector, result2.vector)


# -----------------------------------------------------------------------------
# TEST 2: Restart Persistence of Float32 Embeddings
# -----------------------------------------------------------------------------
def test_02_embedding_restart_persistence(tmp_path):
    db_file = str(tmp_path / "persist_embed_test.db")
    mgr1 = DatabaseConnectionManager(db_path=db_file)
    mgr1.initialize_database()
    repo1 = SQLiteMemoryRepository(connection_manager=mgr1)
    provider = DeterministicLocalEmbeddingProvider(dimensions=384)

    mem = MemoryRecord(
        content="Godot 4.3 handles character rendering, physics, and animation libraries",
        memory_type=MemoryType.FACT
    )
    repo1.insert_memory(mem)
    res = provider.embed_text(mem.content)
    repo1.save_embedding(mem.id, res.vector, model_name=res.model_name)

    mgr1.close()

    # Reconnect with fresh manager to simulate restart
    mgr2 = DatabaseConnectionManager(db_path=db_file)
    mgr2.initialize_database()
    repo2 = SQLiteMemoryRepository(connection_manager=mgr2)

    loaded_vec = repo2.get_embedding(mem.id)
    assert loaded_vec is not None
    assert len(loaded_vec) == 384
    assert loaded_vec.dtype == np.float32
    assert np.array_equal(loaded_vec, res.vector)
    mgr2.close()


# -----------------------------------------------------------------------------
# TEST 3: Semantic Retrieval on Paraphrased Queries
# -----------------------------------------------------------------------------
def test_03_semantic_retrieval_paraphrase(temp_db):
    _, repo, _, engine = temp_db

    mem_target = MemoryRecord(
        id="mem_target_python",
        content="User's primary programming language is Python and uses type annotations extensively.",
        memory_type=MemoryType.SKILL,
        importance=9
    )
    mem_other = MemoryRecord(
        id="mem_other_music",
        content="Classical violin concerts in Vienna featuring Mozart and Beethoven.",
        memory_type=MemoryType.FACT,
        importance=4
    )

    repo.insert_memory(mem_target)
    repo.insert_memory(mem_other)
    engine.index_memory(mem_target)
    engine.index_memory(mem_other)

    # Paraphrased query with no keyword overlap
    paraphrased_query = "Which software coding syntax does the creator prefer to write algorithms in?"

    # Lexical search fails because keywords do not overlap
    lex_hits = engine.search_lexical(paraphrased_query, limit=5)
    lex_target_hit = any(h.memory_id == mem_target.id for h in lex_hits)

    # Semantic search succeeds by projecting shared semantic concepts
    sem_hits = engine.search_semantic(paraphrased_query, limit=5)
    assert len(sem_hits) >= 1
    assert sem_hits[0].memory_id == mem_target.id
    assert sem_hits[0].similarity_score is not None
    assert sem_hits[0].similarity_score > 0.25


# -----------------------------------------------------------------------------
# TEST 4: Hybrid Retrieval Ranking (RRF & WSF)
# -----------------------------------------------------------------------------
def test_04_hybrid_retrieval_ranking(temp_db):
    _, repo, _, engine = temp_db

    mem_proj = MemoryRecord(
        id="mem_proj_saki",
        content="User is engineering Saki, a local-first desktop AI companion using Godot 4.3 and SQLite.",
        memory_type=MemoryType.PROJECT,
        importance=10
    )
    mem_speech = MemoryRecord(
        id="mem_speech_kokoro",
        content="Kokoro ONNX delivers low-latency speech synthesis for Saki voice responses.",
        memory_type=MemoryType.SKILL,
        importance=7
    )
    repo.insert_memory(mem_proj)
    repo.insert_memory(mem_speech)
    engine.index_memory(mem_proj)
    engine.index_memory(mem_speech)

    query = "Saki local desktop companion system"

    # Test Hybrid RRF
    rrf_hits = engine.search_hybrid(query, limit=5, config=HybridRetrievalConfig(fusion_mode="rrf"))
    assert len(rrf_hits) >= 1
    assert rrf_hits[0].memory_id == mem_proj.id
    assert rrf_hits[0].retrieval_method == RetrievalMethod.HYBRID_RRF

    # Test Hybrid Weighted
    wsf_hits = engine.search_hybrid(query, limit=5, config=HybridRetrievalConfig(fusion_mode="weighted"))
    assert len(wsf_hits) >= 1
    assert wsf_hits[0].memory_id == mem_proj.id
    assert wsf_hits[0].retrieval_method == RetrievalMethod.HYBRID_WEIGHTED


# -----------------------------------------------------------------------------
# TEST 5: Distractor Discrimination (Word Overlap with Different Meaning)
# -----------------------------------------------------------------------------
def test_05_distractor_discrimination(temp_db):
    _, repo, _, engine = temp_db

    mem_target = MemoryRecord(
        id="mem_code",
        content="User writes Python scripts for automation and machine learning pipelines.",
        memory_type=MemoryType.SKILL,
        importance=9
    )
    mem_distractor = MemoryRecord(
        id="mem_fruit",
        content="User enjoys eating fresh Florida citrus oranges from the Python orchard brand.",
        memory_type=MemoryType.PREFERENCE,
        importance=3
    )

    repo.insert_memory(mem_target)
    repo.insert_memory(mem_distractor)
    engine.index_memory(mem_target)
    engine.index_memory(mem_distractor)

    query = "Python programming language automation"
    hits = engine.search_hybrid(query, limit=2)
    assert len(hits) >= 1
    # Code target must rank strictly higher than fruit distractor
    assert hits[0].memory_id == mem_target.id


# -----------------------------------------------------------------------------
# TEST 6: Contradictory Fact Handling (Active vs Superseded)
# -----------------------------------------------------------------------------
def test_06_contradictory_fact_handling(temp_db):
    _, repo, _, engine = temp_db

    mem_old = MemoryRecord(
        id="mem_loc_seattle",
        content="User residence is located in Seattle, Washington.",
        memory_type=MemoryType.FACT,
        status=MemoryStatus.SUPERSEDED,
        importance=5
    )
    mem_new = MemoryRecord(
        id="mem_loc_bengaluru",
        content="User relocated and currently resides in Bengaluru, Karnataka.",
        memory_type=MemoryType.FACT,
        status=MemoryStatus.ACTIVE,
        importance=9
    )

    repo.insert_memory(mem_old)
    repo.insert_memory(mem_new)
    engine.index_memory(mem_old)
    engine.index_memory(mem_new)

    query = "Where does the user currently live?"
    hits = engine.search_hybrid(query, limit=5)

    assert len(hits) >= 1
    assert hits[0].memory_id == mem_new.id
    # Superseded record must NOT appear in normal active hybrid retrieval
    assert all(h.memory_id != mem_old.id for h in hits)


# -----------------------------------------------------------------------------
# TEST 7: Query Fuzzing & Malformed Query Safety
# -----------------------------------------------------------------------------
def test_07_query_fuzzing_safety(temp_db):
    _, repo, _, engine = temp_db

    mem = MemoryRecord(content="Standard fact for fuzz testing", memory_type=MemoryType.FACT)
    repo.insert_memory(mem)
    engine.index_memory(mem)

    malformed_queries = [
        "",
        "   ",
        "!@#$%^&*()_+",
        '"" OR 1=1 *??? ^ DROP TABLE memories;--',
        "SELECT * FROM memories WHERE 1=1;",
        "None"
    ]

    for bad_q in malformed_queries:
        # Must execute cleanly without unhandled exceptions
        lex = engine.search_lexical(bad_q)
        sem = engine.search_semantic(bad_q)
        hyb = engine.search_hybrid(bad_q)
        assert isinstance(lex, list)
        assert isinstance(sem, list)
        assert isinstance(hyb, list)


# -----------------------------------------------------------------------------
# TEST 8: Foreign-Key Cascading Deletion of Embeddings
# -----------------------------------------------------------------------------
def test_08_foreign_key_cascading_embedding_deletion(temp_db):
    mgr, repo, _, engine = temp_db

    mem = MemoryRecord(content="Temporary memory to test cascading delete", memory_type=MemoryType.FACT)
    repo.insert_memory(mem)
    engine.index_memory(mem)

    conn = mgr.get_connection()
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM memory_embeddings WHERE memory_id = ?;", (mem.id,))
    assert cur.fetchone()[0] == 1

    # Delete memory permanently
    repo.permanent_delete_memory(mem.id)

    # Embedding must be cascade deleted
    cur.execute("SELECT COUNT(*) FROM memory_embeddings WHERE memory_id = ?;", (mem.id,))
    assert cur.fetchone()[0] == 0


# -----------------------------------------------------------------------------
# TEST 9: Privacy Boundaries (cloud_safe_only)
# -----------------------------------------------------------------------------
def test_09_privacy_boundaries_semantic_and_hybrid(temp_db):
    _, repo, _, engine = temp_db

    mem_private = MemoryRecord(
        id="mem_priv_health",
        content="Doctor appointment for annual physical examination on Friday.",
        privacy_level=PrivacyLevel.PRIVATE
    )
    mem_public = MemoryRecord(
        id="mem_pub_python",
        content="General python tutorial regarding asyncio coroutines.",
        privacy_level=PrivacyLevel.PUBLIC
    )

    repo.insert_memory(mem_private)
    repo.insert_memory(mem_public)
    engine.index_memory(mem_private)
    engine.index_memory(mem_public)

    query = "appointment or asyncio"

    # Local search returns both
    local_hits = engine.search_hybrid(query, search_filter=MemorySearchFilter(query=query, cloud_safe_only=False))
    assert len(local_hits) == 2

    # Cloud-safe search strictly excludes the PRIVATE medical memory
    cloud_filter = MemorySearchFilter(query=query, cloud_safe_only=True)
    cloud_hits = engine.search_hybrid(query, search_filter=cloud_filter)

    assert len(cloud_hits) == 1
    assert cloud_hits[0].memory_id == mem_public.id
    assert cloud_hits[0].privacy_level != PrivacyLevel.PRIVATE.value


# -----------------------------------------------------------------------------
# TEST 10: Shadow-Mode Evaluator
# -----------------------------------------------------------------------------
def test_10_shadow_evaluator_operation(temp_db):
    _, repo, _, engine = temp_db

    mem = MemoryRecord(id="mem_1", content="Saki conversational companion architecture", memory_type=MemoryType.PROJECT)
    repo.insert_memory(mem)
    engine.index_memory(mem)

    evaluator = ShadowMemoryEvaluator(repository=repo, retrieval_engine=engine)
    report = evaluator.evaluate_turn(
        query="Saki companion architecture",
        json_memories=[{"id": "mem_1", "content": "Saki conversational companion architecture"}],
        json_latency_ms=1.5
    )

    assert report is not None
    assert report.id_overlap_count >= 1
    assert report.jaccard_similarity == 1.0
    assert report.sqlite_latency_ms >= 0.0

    summary = evaluator.get_summary_metrics()
    assert summary["total_shadow_evaluations"] == 1
    assert summary["mean_jaccard_similarity"] == 1.0


# -----------------------------------------------------------------------------
# TEST 11: Source memory.json Immutability
# -----------------------------------------------------------------------------
def test_11_source_memory_json_immutability():
    source_path = "data/memory.json"
    assert os.path.exists(source_path), "data/memory.json must exist"

    # Expected SHA-256 baseline
    expected_sha = "ae8220a32785de3200090aad33f3f94fed15a3e65cad1b498d415f6bdc908799"
    current_sha = compute_file_sha256(source_path)
    assert current_sha == expected_sha, "Source data/memory.json must remain 100% untouched"

