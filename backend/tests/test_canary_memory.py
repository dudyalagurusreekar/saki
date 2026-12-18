"""
Saki Phase 2.3 - Automated Tests for Controlled Canary Memory Migration
Tests:
1. Configuration flag defaults, validation, and safe fallback.
2. Dry-run migration fidelity, count reconciliation, and source file immutability.
3. Duplicate import prevention, reinforcement, and idempotency.
4. Malformed record quarantine without silent discarding.
5. Canary session routing across 'json', 'canary', and 'sqlite' backends.
6. Automatic, transparent fail-safe fallback to legacy JSON on SQLite error.
7. Memory correctness: active vs. superseded facts, conflicts, and user corrections.
8. Confidence gating: distinguishing inferred vs. verified factual assertions.
9. Privacy boundaries: strict omission of PRIVATE memories under cloud_safe_only=True.
10. User deletion lifecycle (soft delete and permanent cascading purge).
11. Single-configuration rollback verification.
12. Byte-for-byte immutability of data/memory.json throughout all operations.
"""

import os
import sys
import json
import time
import pytest
from pathlib import Path

from backend.core.config import settings
from backend.services.memory.connection import DatabaseConnectionManager
from backend.services.memory.repository import SQLiteMemoryRepository
from backend.services.memory.models import (
    MemoryRecord,
    MemoryType,
    MemoryStatus,
    PrivacyLevel,
    SourceType,
    MemorySearchFilter
)
from backend.services.memory.migrator import MemoryMigrator, compute_file_sha256
from backend.services.memory.canary_service import CanaryMemoryManager
from backend.services.memory_service import load_memory

SOURCE_JSON = "data/memory.json"
EXPECTED_SHA = "ae8220a32785de3200090aad33f3f94fed15a3e65cad1b498d415f6bdc908799"


@pytest.fixture
def isolated_db(tmp_path):
    """Provides a fresh isolated SQLite database instance for test isolation."""
    db_file = tmp_path / "test_canary.db"
    mgr = DatabaseConnectionManager(db_path=str(db_file))
    mgr.initialize_database()
    yield mgr
    mgr.close()


# -----------------------------------------------------------------------------
# TEST 1: Config flag validation and default behavior
# -----------------------------------------------------------------------------
def test_01_configuration_backend_defaults_and_validation():
    # Verify default is 'json'
    assert settings.active_memory_backend == "json"
    
    # Test valid transitions
    settings.SAKI_MEMORY_BACKEND = "canary"
    assert settings.active_memory_backend == "canary"
    
    settings.SAKI_MEMORY_BACKEND = "sqlite"
    assert settings.active_memory_backend == "sqlite"
    
    # Test invalid configuration safely defaults to 'json'
    settings.SAKI_MEMORY_BACKEND = "unsupported_backend"
    assert settings.active_memory_backend == "json"
    
    # Reset
    settings.SAKI_MEMORY_BACKEND = "json"


# -----------------------------------------------------------------------------
# TEST 2: Dry-run migration fidelity & count reconciliation
# -----------------------------------------------------------------------------
def test_02_dry_run_migration_fidelity_and_immutability():
    sha_pre = compute_file_sha256(SOURCE_JSON)
    assert sha_pre.lower() == EXPECTED_SHA
    
    migrator = MemoryMigrator()
    report = migrator.execute_migration(source_path=SOURCE_JSON, dry_run=True)
    
    assert report.dry_run is True
    assert report.reconciliation_passed is True
    assert report.source_memory_count == 2
    assert report.migrated_memory_count == 2
    assert report.source_untouched is True
    assert compute_file_sha256(SOURCE_JSON).lower() == EXPECTED_SHA


# -----------------------------------------------------------------------------
# TEST 3: Duplicate import prevention & idempotency
# -----------------------------------------------------------------------------
def test_03_duplicate_import_prevention_and_idempotency(isolated_db):
    migrator = MemoryMigrator(target_conn_mgr=isolated_db)
    
    # First migration
    rep1 = migrator.execute_migration(source_path=SOURCE_JSON, dry_run=False, generate_embeddings=True)
    assert rep1.migrated_memory_count == 2
    assert rep1.duplicate_count == 0
    assert rep1.embedded_count == 2
    
    # Second migration (idempotent duplicate prevention)
    rep2 = migrator.execute_migration(source_path=SOURCE_JSON, dry_run=False, generate_embeddings=True)
    assert rep2.migrated_memory_count == 0
    assert rep2.duplicate_count == 2


# -----------------------------------------------------------------------------
# TEST 4: Malformed record quarantine without silent discarding
# -----------------------------------------------------------------------------
def test_04_malformed_record_quarantine_without_discard(isolated_db, tmp_path):
    bad_json_path = tmp_path / "bad_memory.json"
    bad_data = {
        "memories": [
            {"id": "valid_1", "content": "Valid factual statement", "type": "FACT", "importance": 8},
            {"id": "bad_1", "content": "   ", "type": "FACT"}, # empty content
            "not_a_dictionary_entry"                            # malformed type
        ],
        "conversation_history": []
    }
    with open(bad_json_path, "w", encoding="utf-8") as f:
        json.dump(bad_data, f)
        
    migrator = MemoryMigrator(target_conn_mgr=isolated_db)
    report = migrator.execute_migration(source_path=str(bad_json_path), dry_run=False)
    
    assert report.source_memory_count == 3
    assert report.migrated_memory_count == 1
    assert report.malformed_count == 2
    assert len(report.malformed_records) == 2


# -----------------------------------------------------------------------------
# TEST 5: Canary session routing across backends
# -----------------------------------------------------------------------------
def test_05_canary_session_routing_modes(isolated_db):
    # Populate isolated db
    migrator = MemoryMigrator(target_conn_mgr=isolated_db)
    migrator.execute_migration(source_path=SOURCE_JSON, dry_run=False, generate_embeddings=True)
    canary_mgr = CanaryMemoryManager(connection_manager=isolated_db)
    dummy_mem = load_memory()
    
    # 1. Backend='json'
    settings.SAKI_MEMORY_BACKEND = "json"
    _, info1 = canary_mgr.retrieve_context(dummy_mem, "Saki", conversation_id="conv_user")
    assert info1["backend_used"] == "json"
    _, info2 = canary_mgr.retrieve_context(dummy_mem, "Saki", conversation_id="canary_session")
    assert info2["backend_used"] == "json"
    
    # 2. Backend='canary'
    settings.SAKI_MEMORY_BACKEND = "canary"
    _, info3 = canary_mgr.retrieve_context(dummy_mem, "Saki", conversation_id="conv_user")
    assert info3["backend_used"] == "json"
    _, info4 = canary_mgr.retrieve_context(dummy_mem, "Saki", conversation_id="canary_session")
    assert info4["backend_used"] == "sqlite"
    
    # 3. Backend='sqlite'
    settings.SAKI_MEMORY_BACKEND = "sqlite"
    _, info5 = canary_mgr.retrieve_context(dummy_mem, "Saki", conversation_id="conv_user")
    assert info5["backend_used"] == "sqlite"
    
    settings.SAKI_MEMORY_BACKEND = "json"


# -----------------------------------------------------------------------------
# TEST 6: Automatic fail-safe fallback to legacy JSON on SQLite error
# -----------------------------------------------------------------------------
def test_06_canary_sqlite_failure_fallback_to_json(isolated_db):
    class ExplodingRetrievalEngine:
        def search_hybrid(self, *args, **kwargs):
            raise RuntimeError("Database connection suddenly dropped")
            
    canary_mgr = CanaryMemoryManager(
        connection_manager=isolated_db,
        retrieval_engine=ExplodingRetrievalEngine()
    )
    dummy_mem = load_memory()
    settings.SAKI_MEMORY_BACKEND = "canary"
    
    ctx, info = canary_mgr.retrieve_context(
        memory=dummy_mem,
        query="Saki companion",
        conversation_id="canary_session_1",
        is_canary_flag=True
    )
    
    assert info["backend_used"] == "json_fallback"
    assert info["fallback_triggered"] is True
    assert "Database connection suddenly dropped" in info["fallback_reason"]
    assert len(ctx) > 0, "Fallback context must contain legacy memory results"
    
    settings.SAKI_MEMORY_BACKEND = "json"


# -----------------------------------------------------------------------------
# TEST 7: Memory correctness (superseded facts & user corrections)
# -----------------------------------------------------------------------------
def test_07_memory_correctness_superseded_and_contradictory(isolated_db):
    canary_mgr = CanaryMemoryManager(connection_manager=isolated_db)
    repo = canary_mgr.repo
    
    old_fact = MemoryRecord(
        content="User primary programming language is Ruby",
        memory_type=MemoryType.SKILL,
        importance=7,
        confidence=0.9
    )
    repo.insert_memory(old_fact)
    canary_mgr.retrieval_engine.index_memory(old_fact)
    
    new_fact = MemoryRecord(
        content="User switched to Python as their primary programming language",
        memory_type=MemoryType.SKILL,
        importance=9,
        confidence=0.95
    )
    repo.supersede_memory(old_fact.id, new_fact, actor="user_correction", reason="Language migration")
    canary_mgr.retrieval_engine.index_memory(new_fact)
    
    # Active search should only return Python, not Ruby
    hits = repo.search_lexical(MemorySearchFilter(query="programming language"))
    assert len(hits) == 1
    assert "Python" in hits[0].content
    assert "Ruby" not in hits[0].content
    assert repo.get_memory(old_fact.id).status == MemoryStatus.SUPERSEDED


# -----------------------------------------------------------------------------
# TEST 8: Confidence gating (inferred vs verified factual assertions)
# -----------------------------------------------------------------------------
def test_08_confidence_gating_inferred_vs_factual(isolated_db):
    canary_mgr = CanaryMemoryManager(connection_manager=isolated_db)
    repo = canary_mgr.repo
    dummy_mem = load_memory()
    
    low = MemoryRecord(content="User might want to try skateboarding", confidence=0.35)
    med = MemoryRecord(content="User seems interested in neural networks", confidence=0.60, source_type=SourceType.INFERENCE)
    high = MemoryRecord(content="User is verified software architect", confidence=0.95)
    
    for r in [low, med, high]:
        repo.insert_memory(r)
        canary_mgr.retrieval_engine.index_memory(r)
        
    settings.SAKI_MEMORY_BACKEND = "sqlite"
    ctx, _ = canary_mgr.retrieve_context(dummy_mem, "skateboarding neural networks architect")
    
    assert "skateboarding" not in ctx, "Low confidence memory (<0.50) must be omitted"
    assert "neural networks" in ctx
    assert "INFERRED" in ctx, "Medium confidence memory (0.50-0.70) must be tagged as INFERRED"
    assert "architect" in ctx
    
    settings.SAKI_MEMORY_BACKEND = "json"


# -----------------------------------------------------------------------------
# TEST 9: Privacy boundaries & cloud-safe filtering
# -----------------------------------------------------------------------------
def test_09_privacy_boundary_cloud_safe_filtering(isolated_db):
    canary_mgr = CanaryMemoryManager(connection_manager=isolated_db)
    repo = canary_mgr.repo
    dummy_mem = load_memory()
    
    secret = MemoryRecord(content="Master vault passphrase is ALPHA_OMEGA", privacy_level=PrivacyLevel.PRIVATE)
    repo.insert_memory(secret)
    canary_mgr.retrieval_engine.index_memory(secret)
    
    settings.SAKI_MEMORY_BACKEND = "sqlite"
    
    # 1. Local query can retrieve it
    ctx_local, _ = canary_mgr.retrieve_context(dummy_mem, "ALPHA_OMEGA", cloud_safe_only=False)
    assert "ALPHA_OMEGA" in ctx_local
    
    # 2. Cloud-safe query MUST filter it out
    ctx_cloud, _ = canary_mgr.retrieve_context(dummy_mem, "ALPHA_OMEGA", cloud_safe_only=True)
    assert "ALPHA_OMEGA" not in ctx_cloud, "PRIVATE memory must never appear in cloud-safe context"
    
    settings.SAKI_MEMORY_BACKEND = "json"


# -----------------------------------------------------------------------------
# TEST 10: User deletion lifecycle & cascading embeddings
# -----------------------------------------------------------------------------
def test_10_user_deletion_lifecycle_and_cascading(isolated_db):
    canary_mgr = CanaryMemoryManager(connection_manager=isolated_db)
    repo = canary_mgr.repo
    
    mem = MemoryRecord(content="Temporary travel itinerary to Tokyo", importance=5)
    repo.insert_memory(mem)
    canary_mgr.retrieval_engine.index_memory(mem)
    
    # Permanent delete
    assert repo.permanent_delete_memory(mem.id, actor="user_request") is True
    assert repo.get_memory(mem.id) is None
    assert repo.get_embedding(mem.id) is None
    
    # Verify FTS purge
    hits = repo.search_lexical(MemorySearchFilter(query="Tokyo itinerary"))
    assert len(hits) == 0


# -----------------------------------------------------------------------------
# TEST 11: Single-configuration rollback verification
# -----------------------------------------------------------------------------
def test_11_single_toggle_instant_rollback(isolated_db):
    canary_mgr = CanaryMemoryManager(connection_manager=isolated_db)
    dummy_mem = load_memory()
    
    # Switch to canary
    settings.SAKI_MEMORY_BACKEND = "canary"
    _, info_canary = canary_mgr.retrieve_context(dummy_mem, "Saki", conversation_id="canary_turn_1")
    assert info_canary["backend_used"] == "sqlite"
    
    # Rollback via single configuration change
    settings.SAKI_MEMORY_BACKEND = "json"
    _, info_rb = canary_mgr.retrieve_context(dummy_mem, "Saki", conversation_id="canary_turn_1")
    assert info_rb["backend_used"] == "json"


# -----------------------------------------------------------------------------
# TEST 12: Byte-for-byte immutability of data/memory.json
# -----------------------------------------------------------------------------
def test_12_source_json_byte_for_byte_immutability():
    current_sha = compute_file_sha256(SOURCE_JSON)
    assert current_sha.lower() == EXPECTED_SHA, (
        f"CRITICAL: {SOURCE_JSON} was altered! Expected {EXPECTED_SHA}, got {current_sha}"
    )

