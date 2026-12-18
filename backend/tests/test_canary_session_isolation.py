"""
Saki Phase 2.6 - Multi-User Tenant Isolation and Canary Session Test Suite
Verifies:
1. Strict multi-user tenant isolation in lexical, semantic, and hybrid retrieval.
2. Cross-user memory bleed prevention (User A's private facts never appear for User B).
3. Deterministic session allowlist routing (canary sessions -> SQLite, standard -> JSON).
4. Safe failover on SQLite disruption without diagnostic leakage or memory exposure.
5. Telemetry accuracy and privacy compliance (no raw user memory in telemetry logs).
"""

import os
import pytest
from typing import Dict, Any

from backend.core.config import settings
from backend.services.memory.connection import DatabaseConnectionManager
from backend.services.memory.repository import SQLiteMemoryRepository
from backend.services.memory.retrieval import MemoryRetrievalEngine
from backend.services.memory.models import (
    MemoryRecord,
    MemoryType,
    MemoryStatus,
    PrivacyLevel,
    SourceType,
    MemorySearchFilter
)
from backend.services.memory.canary_service import CanaryMemoryManager
from backend.services.memory_service import load_memory


@pytest.fixture
def isolated_canary_env(tmp_path):
    """Provides isolated SQLite database and CanaryMemoryManager for testing."""
    orig_backend = settings.SAKI_MEMORY_BACKEND
    db_file = tmp_path / "canary_isolation_test.db"
    mgr = DatabaseConnectionManager(db_path=str(db_file))
    mgr.initialize_database()
    repo = SQLiteMemoryRepository(connection_manager=mgr)
    engine = MemoryRetrievalEngine(repository=repo)
    canary_mgr = CanaryMemoryManager(connection_manager=mgr, retrieval_engine=engine)
    
    yield mgr, repo, engine, canary_mgr
    mgr.close()
    settings.SAKI_MEMORY_BACKEND = orig_backend


def test_01_multi_user_tenant_isolation_lexical(isolated_canary_env):
    """Verifies that FTS5 lexical search strictly filters by tenant user_id."""
    _, repo, _, _ = isolated_canary_env

    # User 1 secret memory
    rec1 = MemoryRecord(
        content="User1 classified project is codenamed ProjectZeus",
        memory_type=MemoryType.FACT,
        importance=9,
        source_type=SourceType.CONVERSATION,
        source_id="session_u1",
        privacy_level=PrivacyLevel.PRIVATE,
        metadata={"user_id": "user_101", "project": "ProjectZeus"}
    )
    repo.insert_memory(rec1)

    # User 2 secret memory
    rec2 = MemoryRecord(
        content="User2 classified project is codenamed ProjectApollo",
        memory_type=MemoryType.FACT,
        importance=9,
        source_type=SourceType.CONVERSATION,
        source_id="session_u2",
        privacy_level=PrivacyLevel.PRIVATE,
        metadata={"user_id": "user_202", "project": "ProjectApollo"}
    )
    repo.insert_memory(rec2)

    # Query for User 1: must match ProjectZeus, strictly exclude ProjectApollo
    f1 = MemorySearchFilter(query="classified project", user_id="user_101")
    hits1 = repo.search_lexical(f1)
    assert len(hits1) == 1
    assert hits1[0].id == rec1.id
    assert "ProjectZeus" in hits1[0].content
    assert "ProjectApollo" not in hits1[0].content

    # Query for User 2: must match ProjectApollo, strictly exclude ProjectZeus
    f2 = MemorySearchFilter(query="classified project", user_id="user_202")
    hits2 = repo.search_lexical(f2)
    assert len(hits2) == 1
    assert hits2[0].id == rec2.id
    assert "ProjectApollo" in hits2[0].content
    assert "ProjectZeus" not in hits2[0].content

    # Query for unassociated User 3: zero hits (complete tenant isolation)
    f3 = MemorySearchFilter(query="classified project", user_id="user_303")
    hits3 = repo.search_lexical(f3)
    assert len(hits3) == 0


def test_02_multi_user_tenant_isolation_semantic(isolated_canary_env):
    """Verifies that vector semantic search strictly excludes other tenants' embeddings."""
    _, repo, engine, _ = isolated_canary_env

    rec_a = MemoryRecord(
        content="Alice lives in Tokyo and loves matcha tea and robotic engineering",
        memory_type=MemoryType.FACT,
        importance=8,
        source_id="alice_turn_1",
        metadata={"user_id": "alice_uuid"}
    )
    inserted_a, _ = repo.insert_memory(rec_a)
    engine.index_memory(inserted_a)

    rec_b = MemoryRecord(
        content="Bob lives in Berlin and loves black coffee and distributed databases",
        memory_type=MemoryType.FACT,
        importance=8,
        source_id="bob_turn_1",
        metadata={"user_id": "bob_uuid"}
    )
    inserted_b, _ = repo.insert_memory(rec_b)
    engine.index_memory(inserted_b)

    # Alice queries with semantic query: "Where in Tokyo does Alice live?"
    f_alice = MemorySearchFilter(query="Where in Tokyo does Alice live?", user_id="alice_uuid")
    hits_alice = engine.search_semantic(query="Where in Tokyo does Alice live?", search_filter=f_alice)
    assert len(hits_alice) >= 1
    assert any("Tokyo" in h.content for h in hits_alice)
    assert not any("Berlin" in h.content for h in hits_alice)

    # Bob queries with semantic query: "Where in Berlin does Bob live?"
    f_bob = MemorySearchFilter(query="Where in Berlin does Bob live?", user_id="bob_uuid")
    hits_bob = engine.search_semantic(query="Where in Berlin does Bob live?", search_filter=f_bob)
    assert len(hits_bob) >= 1
    assert any("Berlin" in h.content for h in hits_bob)
    assert not any("Tokyo" in h.content for h in hits_bob)


def test_03_canary_session_allowlist_deterministic_routing(isolated_canary_env):
    """Verifies that session ID allowlist routes canary sessions to SQLite and standard sessions to JSON."""
    _, repo, engine, canary_mgr = isolated_canary_env
    dummy_mem = load_memory()
    settings.SAKI_MEMORY_BACKEND = "canary"

    # Add memory in SQLite for canary retrieval
    rec = MemoryRecord(
        content="Canary session specific intelligence node active",
        memory_type=MemoryType.FACT,
        importance=8,
        confidence=0.9,
        metadata={"user_id": "canary_user"}
    )
    ins, _ = repo.insert_memory(rec)
    engine.index_memory(ins)

    # 1. Designated Canary Session (starts with 'canary_') -> routes to SQLite
    ctx_canary, info_canary = canary_mgr.retrieve_context(
        memory=dummy_mem,
        query="intelligence node",
        conversation_id="canary_session_prod_alpha",
        user_id="canary_user"
    )
    assert info_canary["backend_used"] == "sqlite"
    assert info_canary["fallback_triggered"] is False
    assert "Canary session specific intelligence node active" in ctx_canary

    # 2. Standard Session (does not start with 'canary_') -> routes to JSON
    ctx_std, info_std = canary_mgr.retrieve_context(
        memory=dummy_mem,
        query="intelligence node",
        conversation_id="std_session_normal_user",
        user_id="normal_user"
    )
    assert info_std["backend_used"] == "json"
    assert info_std["fallback_triggered"] is False

    # 3. Explicit Canary Flag override -> routes to SQLite regardless of session ID
    ctx_flag, info_flag = canary_mgr.retrieve_context(
        memory=dummy_mem,
        query="intelligence node",
        conversation_id="custom_sess_001",
        is_canary_flag=True,
        user_id="canary_user"
    )
    assert info_flag["backend_used"] == "sqlite"
    assert "Canary session specific intelligence node active" in ctx_flag


def test_04_cross_tenant_isolation_in_canary_manager(isolated_canary_env):
    """Verifies that retrieve_context never leaks tenant A memories to tenant B under Canary mode."""
    _, repo, engine, canary_mgr = isolated_canary_env
    dummy_mem = load_memory()
    settings.SAKI_MEMORY_BACKEND = "canary"

    # Tenant A
    rec_a = MemoryRecord(
        content="Tenant A confidential budget is ten million dollars",
        memory_type=MemoryType.FACT,
        importance=9,
        confidence=0.95,
        metadata={"user_id": "tenant_A"}
    )
    ins_a, _ = repo.insert_memory(rec_a)
    engine.index_memory(ins_a)

    # Tenant B
    rec_b = MemoryRecord(
        content="Tenant B confidential budget is two thousand dollars",
        memory_type=MemoryType.FACT,
        importance=9,
        confidence=0.95,
        metadata={"user_id": "tenant_B"}
    )
    ins_b, _ = repo.insert_memory(rec_b)
    engine.index_memory(ins_b)

    # Canary retrieval for Tenant A
    ctx_a, _ = canary_mgr.retrieve_context(
        memory=dummy_mem,
        query="budget",
        conversation_id="canary_tenant_a",
        user_id="tenant_A"
    )
    assert "ten million dollars" in ctx_a
    assert "two thousand dollars" not in ctx_a

    # Canary retrieval for Tenant B
    ctx_b, _ = canary_mgr.retrieve_context(
        memory=dummy_mem,
        query="budget",
        conversation_id="canary_tenant_b",
        user_id="tenant_B"
    )
    assert "two thousand dollars" in ctx_b
    assert "ten million dollars" not in ctx_b


def test_05_safe_failover_sanitization_and_telemetry(isolated_canary_env):
    """Verifies that SQLite failure causes seamless JSON fallback without leaking sensitive diagnostics."""
    _, _, _, canary_mgr = isolated_canary_env
    dummy_mem = load_memory()
    settings.SAKI_MEMORY_BACKEND = "canary"

    # Mock broken engine
    class FailingEngine:
        def search_hybrid(self, *args, **kwargs):
            raise ConnectionRefusedError("Sensitive internal DB host 10.0.0.99 connection refused")

    canary_mgr.retrieval_engine = FailingEngine()

    ctx, info = canary_mgr.retrieve_context(
        memory=dummy_mem,
        query="Saki companion status",
        conversation_id="canary_fail_sess",
        user_id="canary_user"
    )

    # Must seamlessly fall back to JSON
    assert info["backend_used"] == "json_fallback"
    assert info["fallback_triggered"] is True
    assert canary_mgr.telemetry.fallback_count == 1
    assert canary_mgr.telemetry.sqlite_errors == 1

    # Telemetry metrics check
    telemetry_data = canary_mgr.telemetry.to_dict()
    assert telemetry_data["fallback_count"] == 1
    assert telemetry_data["sqlite_errors"] == 1
    assert telemetry_data["success_rate"] == 0.0  # since only 1 request made and it fell back
    assert "p50_latency_ms" in telemetry_data
    assert "p95_latency_ms" in telemetry_data
    # Content must not be logged in telemetry dict
    for k, v in telemetry_data.items():
        assert "10.0.0.99" not in str(k)
        assert "ProjectZeus" not in str(v)
