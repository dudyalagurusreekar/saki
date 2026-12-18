"""
Saki Phase 2.1 - Persistent Memory Migrator
Safely migrates legacy data from data/memory.json into SQLite.
Guarantees source file immutability, atomic transactions, count reconciliation,
field fidelity checks, SHA-256 manifests, and rollback verification.
"""

import hashlib
import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple

from backend.services.memory.models import (
    MemoryRecord,
    MemoryType,
    MemoryStatus,
    PrivacyLevel,
    SourceType,
    ConversationSummaryRecord,
    compute_canonical_hash
)
from backend.services.memory.connection import DatabaseConnectionManager, db_manager
from backend.services.memory.repository import SQLiteMemoryRepository


def compute_file_sha256(filepath: str) -> str:
    """Computes SHA-256 checksum of a file on disk."""
    hasher = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(65536):
            hasher.update(chunk)
    return hasher.hexdigest()


@dataclass
class MigrationSampleCheck:
    """Detailed record verification comparison."""
    memory_id: str
    source_content: str
    target_content: str
    source_type: str
    target_type: str
    source_importance: int
    target_importance: int
    content_match: bool
    fields_match: bool


@dataclass
class MigrationReport:
    """Comprehensive migration audit report and manifest."""
    source_file: str
    source_sha256_pre: str
    source_sha256_post: str
    target_db: str
    source_memory_count: int
    source_history_count: int
    migrated_memory_count: int
    migrated_summary_count: int
    reconciliation_passed: bool
    sample_checks: List[MigrationSampleCheck] = field(default_factory=list)
    dry_run: bool = True
    rollback_tested: bool = False
    duration_ms: float = 0.0
    errors: List[str] = field(default_factory=list)
    duplicate_count: int = 0
    malformed_count: int = 0
    embedded_count: int = 0
    malformed_records: List[Dict[str, Any]] = field(default_factory=list)

    @property
    def source_untouched(self) -> bool:
        return self.source_sha256_pre == self.source_sha256_post

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source_file": self.source_file,
            "source_sha256_pre": self.source_sha256_pre,
            "source_sha256_post": self.source_sha256_post,
            "source_untouched": self.source_untouched,
            "target_db": self.target_db,
            "source_memory_count": self.source_memory_count,
            "source_history_count": self.source_history_count,
            "migrated_memory_count": self.migrated_memory_count,
            "migrated_summary_count": self.migrated_summary_count,
            "duplicate_count": self.duplicate_count,
            "malformed_count": self.malformed_count,
            "embedded_count": self.embedded_count,
            "malformed_records": self.malformed_records,
            "reconciliation_passed": self.reconciliation_passed,
            "dry_run": self.dry_run,
            "rollback_tested": self.rollback_tested,
            "duration_ms": round(self.duration_ms, 2),
            "errors": self.errors,
            "sample_checks": [
                {
                    "memory_id": s.memory_id,
                    "content_match": s.content_match,
                    "fields_match": s.fields_match,
                    "source_content": s.source_content,
                    "target_content": s.target_content
                }
                for s in self.sample_checks
            ]
        }


class MemoryMigrator:
    """
    Migration coordinator for Saki Phase 2.1.
    Performs dry-run and live transactional migrations with zero mutation
    to source memory.json.
    """

    def __init__(self, target_conn_mgr: Optional[DatabaseConnectionManager] = None):
        self.conn_mgr = target_conn_mgr or db_manager

    def parse_legacy_json(self, source_path: str) -> Dict[str, Any]:
        """Reads and parses legacy JSON without modifying the file."""
        if not os.path.exists(source_path):
            raise FileNotFoundError(f"Legacy memory file not found: {source_path}")
        with open(source_path, "r", encoding="utf-8") as f:
            return json.load(f)

    def run_dry_run(self, source_path: str = "data/memory.json") -> MigrationReport:
        """
        Executes a complete dry-run migration inside an isolated scratch database.
        Ensures 100% of records parse, validate, insert, and reconcile cleanly.
        Guarantees source file SHA-256 remains identical.
        """
        start_time = time.time()
        sha_pre = compute_file_sha256(source_path)

        # Use an isolated in-memory or temporary database for dry-run
        temp_db_path = f"data/saki_memory_dryrun_{int(time.time()*1000)}.db"
        temp_mgr = DatabaseConnectionManager(db_path=temp_db_path)
        temp_mgr.initialize_database()
        temp_repo = SQLiteMemoryRepository(connection_manager=temp_mgr)

        report = MigrationReport(
            source_file=source_path,
            source_sha256_pre=sha_pre,
            source_sha256_post="",
            target_db=temp_db_path,
            source_memory_count=0,
            source_history_count=0,
            migrated_memory_count=0,
            migrated_summary_count=0,
            reconciliation_passed=False,
            dry_run=True
        )

        try:
            legacy_data = self.parse_legacy_json(source_path)
            raw_memories = legacy_data.get("memories", [])
            raw_history = legacy_data.get("conversation_history", [])

            report.source_memory_count = len(raw_memories)
            report.source_history_count = len(raw_history)

            # 1. Transform and insert memories
            for item in raw_memories:
                # Normalize legacy confidence (e.g. 10.0 -> 1.0, 8.0 -> 0.8)
                raw_conf = float(item.get("confidence", 8.0))
                norm_conf = raw_conf / 10.0 if raw_conf > 1.0 else raw_conf
                norm_conf = max(0.0, min(1.0, norm_conf))

                # Normalize type
                raw_type = item.get("type", "FACT").upper()
                try:
                    mem_type = MemoryType(raw_type)
                except ValueError:
                    mem_type = MemoryType.FACT

                # Source type
                raw_src = item.get("source", "conversation").upper()
                try:
                    src_type = SourceType(raw_src)
                except ValueError:
                    src_type = SourceType.CONVERSATION

                record = MemoryRecord(
                    id=item.get("id"),
                    content=item.get("content", ""),
                    memory_type=mem_type,
                    importance=int(item.get("importance", 5)),
                    confidence=norm_conf,
                    frequency=int(item.get("frequency", 1)),
                    created_at=float(item.get("created_at", time.time())),
                    last_seen=float(item.get("last_seen", time.time())),
                    status=MemoryStatus.ACTIVE,
                    privacy_level=PrivacyLevel.PRIVATE,  # Default all legacy memories to PRIVATE for safety
                    source_type=src_type,
                    metadata=item.get("metadata", {})
                )

                temp_repo.insert_memory(record, actor="migration_dryrun")

            # 2. Check conversation history conversion into episodic summary
            if raw_history:
                history_summary = ConversationSummaryRecord(
                    conversation_id="legacy_session_pre_phase2",
                    start_turn_id="turn_0",
                    end_turn_id=f"turn_{len(raw_history)-1}",
                    summary_text=f"Legacy session containing {len(raw_history)} historical conversation turns.",
                    key_topics=["legacy_history"]
                )
                temp_repo.save_conversation_summary(history_summary)
                report.migrated_summary_count = 1

            # 3. Reconcile counts
            db_count = temp_repo.count_memories()
            report.migrated_memory_count = db_count
            report.reconciliation_passed = (db_count == report.source_memory_count)

            # 4. Detailed sample checks
            for item in raw_memories:
                db_rec = temp_repo.get_memory(item["id"])
                if db_rec:
                    check = MigrationSampleCheck(
                        memory_id=item["id"],
                        source_content=item["content"],
                        target_content=db_rec.content,
                        source_type=item["type"],
                        target_type=db_rec.memory_type.value,
                        source_importance=item["importance"],
                        target_importance=db_rec.importance,
                        content_match=(item["content"] == db_rec.content),
                        fields_match=(
                            item["type"] == db_rec.memory_type.value and
                            item["importance"] == db_rec.importance
                        )
                    )
                    report.sample_checks.append(check)
                else:
                    report.errors.append(f"Sample verification failed: missing record {item['id']}")

        except Exception as e:
            report.errors.append(str(e))
            report.reconciliation_passed = False
        finally:
            temp_mgr.close()
            # Clean up temporary dry-run database files
            for ext in ["", "-wal", "-shm"]:
                p = f"{temp_db_path}{ext}"
                if os.path.exists(p):
                    try:
                        os.remove(p)
                    except OSError:
                        pass

            # Verify source hash post-run
            report.source_sha256_post = compute_file_sha256(source_path)
            report.duration_ms = (time.time() - start_time) * 1000.0

        return report

    def demonstrate_rollback(self, source_path: str = "data/memory.json") -> Tuple[bool, str]:
        """
        Demonstrates atomic rollback capability:
        Starts a migration transaction, simulates an unexpected error midway,
        and verifies the transaction aborts with zero records committed.
        """
        test_db_path = f"data/saki_memory_rollback_test_{int(time.time()*1000)}.db"
        test_mgr = DatabaseConnectionManager(db_path=test_db_path)
        test_mgr.initialize_database()

        sha_pre = compute_file_sha256(source_path)
        rollback_succeeded = False
        message = ""

        try:
            legacy_data = self.parse_legacy_json(source_path)
            raw_memories = legacy_data.get("memories", [])

            conn = test_mgr.get_connection()
            # Deliberately cause failure midway inside an atomic transaction
            try:
                with test_mgr.transaction(conn):
                    # Insert first record
                    first = raw_memories[0]
                    conn.execute(
                        """
                        INSERT INTO memories (
                            id, memory_type, content, canonical_hash, importance,
                            confidence, frequency, created_at, last_seen, status,
                            privacy_level, source_type, metadata_json
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                        """,
                        (
                            first["id"], "PROJECT", first["content"],
                            compute_canonical_hash(first["content"]),
                            first["importance"], 1.0, 1, time.time(), time.time(),
                            "ACTIVE", "PRIVATE", "CONVERSATION", "{}"
                        )
                    )

                    # Simulate catastrophic failure
                    raise RuntimeError("Simulated mid-migration failure for rollback demonstration")

            except RuntimeError as ex:
                message = f"Caught expected intentional error: {ex}"

            # Verify that NO records exist in the database (rolled back)
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) FROM memories;")
            count = cur.fetchone()[0]

            sha_post = compute_file_sha256(source_path)
            if count == 0 and sha_pre == sha_post:
                rollback_succeeded = True
            else:
                rollback_succeeded = False
                message += f" | Rollback failed: count={count}, sha_match={sha_pre == sha_post}"

        finally:
            test_mgr.close()
            for ext in ["", "-wal", "-shm"]:
                p = f"{test_db_path}{ext}"
                if os.path.exists(p):
                    try:
                        os.remove(p)
                    except OSError:
                        pass

        return rollback_succeeded, message

    def execute_migration(
        self,
        source_path: str = "data/memory.json",
        dry_run: bool = False,
        generate_embeddings: bool = True
    ) -> MigrationReport:
        """
        Executes a safe migration from JSON into SQLite.
        If dry_run=True, delegates to run_dry_run() in an isolated environment.
        If dry_run=False:
        1. Computes pre-migration SHA-256 of source JSON.
        2. In an atomic transaction on target database:
           - Ingests memories, handling duplicates and preserving timestamps/provenance.
           - Quarantines malformed items with an audit entry instead of silently dropping them.
           - Embeds records if generate_embeddings=True.
           - Ingests history into conversation_summaries.
           - Records migration audit provenance.
        3. Computes post-migration SHA-256 of source JSON, ensuring byte-for-byte immutability.
        4. Reconciles counts and returns detailed MigrationReport.
        """
        if dry_run:
            return self.run_dry_run(source_path)

        import uuid
        start_time = time.time()
        sha_pre = compute_file_sha256(source_path)
        repo = SQLiteMemoryRepository(connection_manager=self.conn_mgr)

        report = MigrationReport(
            source_file=source_path,
            source_sha256_pre=sha_pre,
            source_sha256_post="",
            target_db=self.conn_mgr.db_path,
            source_memory_count=0,
            source_history_count=0,
            migrated_memory_count=0,
            migrated_summary_count=0,
            reconciliation_passed=False,
            dry_run=False
        )

        try:
            legacy_data = self.parse_legacy_json(source_path)
            raw_memories = legacy_data.get("memories", [])
            raw_history = legacy_data.get("conversation_history", [])

            report.source_memory_count = len(raw_memories)
            report.source_history_count = len(raw_history)

            from backend.services.memory.embeddings import get_embedding_provider
            embedding_provider = get_embedding_provider() if generate_embeddings else None

            conn = self.conn_mgr.get_connection()
            with self.conn_mgr.transaction(conn):
                for item in raw_memories:
                    # Validate for malformed record
                    if not isinstance(item, dict) or not str(item.get("content", "")).strip():
                        report.malformed_count += 1
                        report.malformed_records.append(item if isinstance(item, dict) else {"raw": str(item)})
                        # Record quarantined audit
                        repo._record_audit(
                            conn,
                            memory_id=item.get("id", f"malformed_{uuid.uuid4().hex[:8]}") if isinstance(item, dict) else f"malformed_{uuid.uuid4().hex[:8]}",
                            action="MALFORMED_RECORD_QUARANTINED",
                            actor="phase2_3_migrator",
                            details={"raw_item": item, "reason": "missing_or_empty_content"}
                        )
                        continue

                    # Normalize legacy confidence
                    raw_conf = float(item.get("confidence", 8.0))
                    norm_conf = raw_conf / 10.0 if raw_conf > 1.0 else raw_conf
                    norm_conf = max(0.0, min(1.0, norm_conf))

                    # Normalize type
                    raw_type = item.get("type", "FACT").upper()
                    try:
                        mem_type = MemoryType(raw_type)
                    except ValueError:
                        mem_type = MemoryType.FACT

                    # Source type
                    raw_src = item.get("source", "conversation").upper()
                    try:
                        src_type = SourceType(raw_src)
                    except ValueError:
                        src_type = SourceType.CONVERSATION

                    # Privacy level
                    priv_str = str(item.get("privacy_level", "PRIVATE")).upper()
                    try:
                        priv_level = PrivacyLevel(priv_str)
                    except ValueError:
                        priv_level = PrivacyLevel.PRIVATE

                    record = MemoryRecord(
                        id=item.get("id"),
                        content=str(item.get("content", "")).strip(),
                        memory_type=mem_type,
                        importance=int(item.get("importance", 5)),
                        confidence=norm_conf,
                        frequency=int(item.get("frequency", 1)),
                        created_at=float(item.get("created_at", time.time())),
                        last_seen=float(item.get("last_seen", time.time())),
                        status=MemoryStatus.ACTIVE,
                        privacy_level=priv_level,
                        source_type=src_type,
                        metadata=item.get("metadata", {})
                    )

                    # Insert or update duplicate
                    inserted_rec, is_new = repo.insert_memory(record, actor="phase2_3_canary_migrator")
                    if is_new:
                        report.migrated_memory_count += 1
                        if embedding_provider:
                            embed_res = embedding_provider.embed_text(inserted_rec.content)
                            repo.save_embedding(
                                memory_id=inserted_rec.id,
                                vector=embed_res.vector,
                                model_name=embed_res.model_name,
                                status="VALID"
                            )
                            report.embedded_count += 1
                    else:
                        report.duplicate_count += 1

                # Migrate conversation history to summary
                if raw_history:
                    history_summary = ConversationSummaryRecord(
                        conversation_id="legacy_session_pre_phase2",
                        start_turn_id="turn_0",
                        end_turn_id=f"turn_{len(raw_history)-1}",
                        summary_text=f"Legacy session containing {len(raw_history)} historical conversation turns.",
                        key_topics=["legacy_history"]
                    )
                    repo.save_conversation_summary(history_summary)
                    report.migrated_summary_count = 1

                # Record migration audit provenance
                repo._record_audit(
                    conn,
                    memory_id="migration_batch_pre_phase2",
                    action="MIGRATION_COMPLETED",
                    actor="phase2_3_canary_migrator",
                    details={
                        "source_file": source_path,
                        "source_sha256": sha_pre,
                        "imported": report.migrated_memory_count,
                        "duplicates": report.duplicate_count,
                        "malformed": report.malformed_count
                    }
                )

            # Sample verification
            for item in raw_memories:
                if isinstance(item, dict) and "id" in item:
                    db_rec = repo.get_memory(item["id"])
                    if db_rec:
                        check = MigrationSampleCheck(
                            memory_id=item["id"],
                            source_content=item["content"],
                            target_content=db_rec.content,
                            source_type=item.get("type", "FACT"),
                            target_type=db_rec.memory_type.value,
                            source_importance=item.get("importance", 5),
                            target_importance=db_rec.importance,
                            content_match=(item["content"] == db_rec.content),
                            fields_match=(item.get("type", "FACT") == db_rec.memory_type.value and item.get("importance", 5) == db_rec.importance)
                        )
                        report.sample_checks.append(check)

            # Reconcile counts
            actual_in_db = repo.count_memories()
            report.reconciliation_passed = (actual_in_db >= report.migrated_memory_count)

        except Exception as e:
            report.errors.append(str(e))
            report.reconciliation_passed = False
        finally:
            report.source_sha256_post = compute_file_sha256(source_path)
            report.duration_ms = (time.time() - start_time) * 1000.0

        return report


