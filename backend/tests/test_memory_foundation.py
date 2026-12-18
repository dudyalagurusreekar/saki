"""
Saki Phase 2.1 - Persistent Memory Foundation Test Suite
Covers the 12 required test cases for production readiness:
1. Database initialization & WAL mode verification
2. Restart persistence across connection lifecycles
3. Transaction rollback atomicity
4. Duplicate insertion & canonical reinforcement
5. Concurrent multi-threaded read/write access
6. FTS5 lexical retrieval & safe query sanitization
7. Foreign-key cascading integrity
8. Soft deletion lifecycle (FORGOTTEN status)
9. Permanent deletion purge & FTS index cleanup
10. Privacy boundaries & cloud-safe filtering
11. Migration reconciliation & sample verification
12. Recovery from interrupted migration & rollback
"""

import os
import time
import uuid
import threading
import sqlite3
import pytest
from pathlib import Path

from backend.services.memory import (
    DatabaseConnectionManager,
    SQLiteMemoryRepository,
    MemoryRecord,
    MemoryType,
    MemoryStatus,
    PrivacyLevel,
    SourceType,
    MemorySearchFilter,
    sanitize_fts5_query,
    compute_canonical_hash,
    MemoryMigrator,
    compute_file_sha256
)


@pytest.fixture
def temp_db_mgr(tmp_path):
    """Provides a fresh, isolated DatabaseConnectionManager for each test."""
    db_file = str(tmp_path / f"test_memory_{uuid.uuid4().hex[:8]}.db")
    mgr = DatabaseConnectionManager(db_path=db_file)
    mgr.initialize_database()
    yield mgr
    mgr.close()
    for ext in ["", "-wal", "-shm"]:
        p = f"{db_file}{ext}"
        if os.path.exists(p):
            try:
                os.remove(p)
            except OSError:
                pass


@pytest.fixture
def repo(temp_db_mgr):
    """Provides an initialized SQLiteMemoryRepository connected to an isolated database."""
    return SQLiteMemoryRepository(connection_manager=temp_db_mgr)


# -----------------------------------------------------------------------------
# TEST 1: Database initialization and WAL mode verification
# -----------------------------------------------------------------------------
def test_01_database_initialization_and_wal_mode(temp_db_mgr):
    conn = temp_db_mgr.get_connection()
    cur = conn.cursor()

    # Check journal mode is WAL
    cur.execute("PRAGMA journal_mode;")
    journal_mode = cur.fetchone()[0].upper()
    assert journal_mode == "WAL", f"Expected WAL mode, got {journal_mode}"

    # Check foreign keys enabled
    cur.execute("PRAGMA foreign_keys;")
    foreign_keys = cur.fetchone()[0]
    assert foreign_keys == 1, "Foreign keys must be enabled"

    # Check required tables exist
    cur.execute("SELECT name FROM sqlite_master WHERE type IN ('table', 'view');")
    tables = {row[0] for row in cur.fetchall()}
    expected = {
        "memories",
        "memories_fts",
        "memory_embeddings",
        "conversation_summaries",
        "memory_conflicts",
        "memory_audit_log",
        "schema_migrations"
    }
    assert expected.issubset(tables), f"Missing tables. Found: {tables}"


# -----------------------------------------------------------------------------
# TEST 2: Restart persistence
# -----------------------------------------------------------------------------
def test_02_restart_persistence(tmp_path):
    db_file = str(tmp_path / "persist_test.db")
    
    # 1. Connect and write record
    mgr1 = DatabaseConnectionManager(db_path=db_file)
    mgr1.initialize_database()
    repo1 = SQLiteMemoryRepository(connection_manager=mgr1)

    rec = MemoryRecord(
        content="Antigravity architecture guarantees persistent AI memory",
        memory_type=MemoryType.INSIGHT,
        importance=8,
        confidence=0.95
    )
    saved, is_new = repo1.insert_memory(rec, actor="test_runner")
    assert is_new is True
    mgr1.close()

    # 2. Simulate complete application restart with a fresh connection manager
    mgr2 = DatabaseConnectionManager(db_path=db_file)
    mgr2.initialize_database()
    repo2 = SQLiteMemoryRepository(connection_manager=mgr2)

    loaded = repo2.get_memory(rec.id)
    assert loaded is not None
    assert loaded.id == rec.id
    assert loaded.content == rec.content
    assert loaded.importance == 8
    assert loaded.confidence == 0.95
    assert loaded.status == MemoryStatus.ACTIVE
    mgr2.close()


# -----------------------------------------------------------------------------
# TEST 3: Transaction rollback
# -----------------------------------------------------------------------------
def test_03_transaction_rollback(temp_db_mgr):
    conn = temp_db_mgr.get_connection()
    initial_count = conn.execute("SELECT COUNT(*) FROM memories;").fetchone()[0]

    # Deliberately raise inside a transaction block
    with pytest.raises(ValueError, match="Deliberate transaction failure"):
        with temp_db_mgr.transaction(conn):
            conn.execute(
                """
                INSERT INTO memories (
                    id, memory_type, content, canonical_hash, importance,
                    confidence, frequency, created_at, last_seen, status,
                    privacy_level, source_type, metadata_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    "rollback_id_123", "FACT", "This should never persist",
                    "dummy_hash", 5, 0.8, 1, time.time(), time.time(),
                    "ACTIVE", "PRIVATE", "CONVERSATION", "{}"
                )
            )
            raise ValueError("Deliberate transaction failure")

    # Assert that nothing was committed
    post_count = conn.execute("SELECT COUNT(*) FROM memories;").fetchone()[0]
    assert post_count == initial_count
    assert conn.execute("SELECT * FROM memories WHERE id = 'rollback_id_123';").fetchone() is None


# -----------------------------------------------------------------------------
# TEST 4: Duplicate insertion & canonical reinforcement
# -----------------------------------------------------------------------------
def test_04_duplicate_insertion_and_reinforcement(repo):
    content = "User prefers concise python solutions with type annotations"
    rec1 = MemoryRecord(content=content, memory_type=MemoryType.PREFERENCE, importance=7, confidence=0.8)
    inserted1, is_new1 = repo.insert_memory(rec1, actor="user")
    assert is_new1 is True
    assert inserted1.frequency == 1

    # Insert identical memory text with slight spacing/casing variation
    variant_text = "  user prefers CONCISE python solutions with type annotations.  "
    rec2 = MemoryRecord(content=variant_text, memory_type=MemoryType.PREFERENCE)
    inserted2, is_new2 = repo.insert_memory(rec2, actor="user")

    assert is_new2 is False
    assert inserted2.id == inserted1.id
    assert inserted2.frequency == 2
    assert inserted2.confidence > 0.8

    # Ensure total active rows in table is still exactly 1
    assert repo.count_memories() == 1


# -----------------------------------------------------------------------------
# TEST 5: Concurrent access
# -----------------------------------------------------------------------------
def test_05_concurrent_access(temp_db_mgr):
    errors = []
    num_threads = 5
    writes_per_thread = 10

    def worker(worker_id: int):
        try:
            # Each thread gets its own repository/connection
            thread_repo = SQLiteMemoryRepository(connection_manager=temp_db_mgr)
            for i in range(writes_per_thread):
                mem = MemoryRecord(
                    content=f"Worker {worker_id} note {i}: task processing stream",
                    memory_type=MemoryType.PATTERN,
                    importance=5
                )
                thread_repo.insert_memory(mem, actor=f"worker_{worker_id}")
                # Interleaved read
                res = thread_repo.search_lexical(MemorySearchFilter(query="task processing"))
                assert len(res) >= 1
        except Exception as e:
            errors.append(f"Worker {worker_id} failed: {e}")

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(num_threads)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert not errors, f"Concurrent workers encountered errors: {errors}"
    main_repo = SQLiteMemoryRepository(connection_manager=temp_db_mgr)
    assert main_repo.count_memories() == num_threads * writes_per_thread


# -----------------------------------------------------------------------------
# TEST 6: FTS5 retrieval & safe query sanitization
# -----------------------------------------------------------------------------
def test_06_fts5_lexical_retrieval_and_sanitization(repo):
    repo.insert_memory(MemoryRecord(
        content="Saki is a local-first companion built with Godot and FastAPI",
        memory_type=MemoryType.PROJECT,
        importance=10
    ))
    repo.insert_memory(MemoryRecord(
        content="Godot 4.3 handles character rendering, physics, and animation libraries",
        memory_type=MemoryType.FACT,
        importance=8
    ))
    repo.insert_memory(MemoryRecord(
        content="Ollama and Gemini provide intelligent reasoning capabilities",
        memory_type=MemoryType.SKILL,
        importance=9
    ))

    # Standard prefix/token search
    hits = repo.search_lexical(MemorySearchFilter(query="Godot animation"))
    assert len(hits) >= 1
    assert any("Godot 4.3" in h.content for h in hits)

    # Malicious / FTS syntax break injection attempt
    malicious_queries = [
        '"" OR 1=1 --',
        'NOT AND OR * ? ^',
        'NEAR(Godot, animation, 10)',
        '***"""[[[(((;;;',
        "Robert'); DROP TABLE memories;--"
    ]
    for bad_q in malicious_queries:
        # Must not throw sqlite3.OperationalError: fts5 syntax error
        safe_match = sanitize_fts5_query(bad_q)
        assert isinstance(safe_match, str)
        # Repository search must execute safely without raising
        results = repo.search_lexical(MemorySearchFilter(query=bad_q))
        assert isinstance(results, list)


# -----------------------------------------------------------------------------
# TEST 7: Foreign-key integrity & cascading deletion
# -----------------------------------------------------------------------------
def test_07_foreign_key_cascading_integrity(temp_db_mgr, repo):
    mem = MemoryRecord(content="Testing foreign key cascading embedding deletion", memory_type=MemoryType.FACT)
    repo.insert_memory(mem)

    conn = temp_db_mgr.get_connection()
    # Insert an embedding manually referencing this memory
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO memory_embeddings (
            memory_id, embedding, model_name, dimensions, created_at
        ) VALUES (?, ?, ?, ?, ?);
        """,
        (mem.id, b"\x00" * 32, "nomic-embed-text", 8, time.time())
    )
    conn.commit()

    # Verify embedding exists
    cur.execute("SELECT COUNT(*) FROM memory_embeddings WHERE memory_id = ?;", (mem.id,))
    assert cur.fetchone()[0] == 1

    # Delete parent memory permanently
    success = repo.permanent_delete_memory(mem.id)
    assert success is True

    # Verify cascading deletion removed child embedding
    cur.execute("SELECT COUNT(*) FROM memory_embeddings WHERE memory_id = ?;", (mem.id,))
    assert cur.fetchone()[0] == 0


# -----------------------------------------------------------------------------
# TEST 8: Soft deletion lifecycle (FORGOTTEN)
# -----------------------------------------------------------------------------
def test_08_soft_deletion_lifecycle(repo):
    mem = MemoryRecord(content="Temporary temporary reminder to calibrate microphones", memory_type=MemoryType.EVENT)
    repo.insert_memory(mem)

    # Search finds it while active
    hits = repo.search_lexical(MemorySearchFilter(query="calibrate microphones"))
    assert len(hits) == 1

    # Perform soft delete
    deleted = repo.soft_delete_memory(mem.id, reason="User requested forgetting")
    assert deleted is True

    # Active search should NOT find it
    active_hits = repo.search_lexical(MemorySearchFilter(query="calibrate microphones", status=[MemoryStatus.ACTIVE]))
    assert len(active_hits) == 0

    # Explicit search for FORGOTTEN memories finds it
    forgotten_hits = repo.search_lexical(MemorySearchFilter(query="calibrate microphones", status=[MemoryStatus.FORGOTTEN]))
    assert len(forgotten_hits) == 1
    assert forgotten_hits[0].id == mem.id

    # Audit trail verifies soft delete action
    audits = repo.get_audit_trail(mem.id)
    assert any(a.action == "SOFT_DELETE" for a in audits)


# -----------------------------------------------------------------------------
# TEST 9: Permanent deletion purge & FTS index cleanup
# -----------------------------------------------------------------------------
def test_09_permanent_delete_purges_fts(temp_db_mgr, repo):
    mem = MemoryRecord(content="Secret passphrase quantum_leopard_42", memory_type=MemoryType.FACT)
    repo.insert_memory(mem)

    # Confirm present in FTS index
    conn = temp_db_mgr.get_connection()
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM memories_fts WHERE memories_fts MATCH '\"quantum_leopard_42\"*';")
    assert cur.fetchone()[0] >= 1

    # Permanently delete
    repo.permanent_delete_memory(mem.id)

    # Must be gone from memories table
    assert repo.get_memory(mem.id) is None

    # Must be gone from FTS index
    cur.execute("SELECT COUNT(*) FROM memories_fts WHERE memories_fts MATCH '\"quantum_leopard_42\"*';")
    assert cur.fetchone()[0] == 0


# -----------------------------------------------------------------------------
# TEST 10: Privacy boundaries & cloud-safe filtering
# -----------------------------------------------------------------------------
def test_10_privacy_boundaries_filtering(repo):
    private_mem = MemoryRecord(
        content="Personal medical appointment on Friday morning",
        privacy_level=PrivacyLevel.PRIVATE
    )
    public_mem = MemoryRecord(
        content="General python tutorial regarding asyncio event loops",
        privacy_level=PrivacyLevel.PUBLIC
    )
    repo.insert_memory(private_mem)
    repo.insert_memory(public_mem)

    # 1. Local search returns both
    all_hits = repo.search_lexical(MemorySearchFilter(query="appointment OR asyncio"))
    assert len(all_hits) == 2

    # 2. Cloud-safe search (e.g. for Gemini escalation) MUST strictly filter out PRIVATE memories
    cloud_hits = repo.search_lexical(MemorySearchFilter(query="appointment OR asyncio", cloud_safe_only=True))
    assert len(cloud_hits) == 1
    assert cloud_hits[0].privacy_level != PrivacyLevel.PRIVATE
    assert cloud_hits[0].id == public_mem.id


# -----------------------------------------------------------------------------
# TEST 11: Migration dry-run & count reconciliation
# -----------------------------------------------------------------------------
def test_11_migration_dry_run_reconciliation():
    source_path = "data/memory.json"
    assert os.path.exists(source_path), "Source data/memory.json must exist"

    sha_before = compute_file_sha256(source_path)
    migrator = MemoryMigrator()
    report = migrator.run_dry_run(source_path)

    # Verification checks
    assert report.reconciliation_passed is True
    assert report.source_memory_count == 2
    assert report.migrated_memory_count == 2
    assert report.source_untouched is True
    assert report.source_sha256_pre == sha_before
    assert report.source_sha256_post == sha_before
    assert len(report.sample_checks) == 2
    for check in report.sample_checks:
        assert check.content_match is True
        assert check.fields_match is True


# -----------------------------------------------------------------------------
# TEST 12: Recovery from interrupted migration
# -----------------------------------------------------------------------------
def test_12_interrupted_migration_rollback():
    source_path = "data/memory.json"
    sha_before = compute_file_sha256(source_path)

    migrator = MemoryMigrator()
    rollback_ok, message = migrator.demonstrate_rollback(source_path)

    assert rollback_ok is True, f"Rollback demonstration failed: {message}"
    sha_after = compute_file_sha256(source_path)
    assert sha_before == sha_after, "Source memory.json must never be touched or corrupted"
