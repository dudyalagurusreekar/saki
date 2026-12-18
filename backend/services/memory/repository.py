"""
Saki Phase 2.1 - SQLite Persistent Memory Repository
Implements the complete memory lifecycle: insert, read, update, supersede,
soft delete, permanent delete, safe FTS5 lexical search, metadata filtering,
provenance tracking, conflict recording, and privacy boundary enforcement.
"""

import json
import re
import sqlite3
import time
import uuid
from typing import Dict, Any, List, Optional, Tuple

from backend.services.memory.connection import DatabaseConnectionManager, db_manager
from backend.services.memory.models import (
    MemoryRecord,
    MemoryType,
    MemoryStatus,
    PrivacyLevel,
    SourceType,
    MemorySearchFilter,
    MemoryConflictRecord,
    MemoryAuditRecord,
    ConversationSummaryRecord,
    compute_canonical_hash
)


def sanitize_fts5_query(query: str, match_all: bool = False) -> str:
    """
    Sanitizes raw user queries into safe FTS5 match expressions.
    Strips dangerous characters, boolean operators, and quotes,
    formatting each term as a safe prefix token (e.g. '"saki"* OR "companion"*').
    By default joins terms with OR so multi-word queries match documents
    ranked by BM25 relevance score.
    """
    has_explicit_or = " OR " in query
    raw_tokens = re.findall(r"[^\s\.,!?:;\"'()\[\]{}<>/\\#*`~_+\-=]+", query.lower())
    tokens = [tok for tok in raw_tokens if len(tok) > 1 and tok not in ("or", "and")]
    if not tokens:
        return '""'
    safe_terms = [f'"{tok}"*' for tok in tokens]
    delimiter = " AND " if (match_all and not has_explicit_or) else " OR "
    return delimiter.join(safe_terms)


class SQLiteMemoryRepository:
    """
    Production-grade SQLite Memory Repository.
    Executes all persistent memory operations with ACID transactions,
    WAL concurrency, FTS5 sync, and privacy enforcement.
    """

    def __init__(self, connection_manager: Optional[DatabaseConnectionManager] = None):
        self.conn_mgr = connection_manager or db_manager
        # Ensure database and schema are initialized
        self.conn_mgr.initialize_database()

    # -------------------------------------------------------------
    # 1. LIFECYCLE: INSERT & DUPLICATE HANDLING
    # -------------------------------------------------------------
    def insert_memory(
        self,
        record: MemoryRecord,
        actor: str = "system"
    ) -> Tuple[MemoryRecord, bool]:
        """
        Inserts a new memory record or updates frequency if duplicate.
        Returns (MemoryRecord, is_new: bool).
        """
        conn = self.conn_mgr.get_connection()
        if not record.canonical_hash:
            record.canonical_hash = compute_canonical_hash(record.content)

        with conn:
            # Check for existing duplicate by canonical hash
            cur = conn.cursor()
            cur.execute(
                "SELECT * FROM memories WHERE canonical_hash = ? AND status = 'ACTIVE' LIMIT 1;",
                (record.canonical_hash,)
            )
            existing = cur.fetchone()

            if existing:
                # Existing duplicate found: reinforce frequency and recency
                new_freq = existing["frequency"] + 1
                new_conf = min(1.0, existing["confidence"] + 0.05)
                now = time.time()

                cur.execute(
                    """
                    UPDATE memories 
                    SET frequency = ?, confidence = ?, last_seen = ?
                    WHERE id = ?;
                    """,
                    (new_freq, new_conf, now, existing["id"])
                )

                # Record reinforcement in audit log
                self._record_audit(
                    conn,
                    memory_id=existing["id"],
                    action="REINFORCE_DUPLICATE",
                    actor=actor,
                    details={"old_frequency": existing["frequency"], "new_frequency": new_freq}
                )

                updated = MemoryRecord(
                    id=existing["id"],
                    memory_type=existing["memory_type"],
                    content=existing["content"],
                    canonical_hash=existing["canonical_hash"],
                    importance=existing["importance"],
                    confidence=new_conf,
                    frequency=new_freq,
                    created_at=existing["created_at"],
                    last_seen=now,
                    status=MemoryStatus(existing["status"]),
                    privacy_level=PrivacyLevel(existing["privacy_level"]),
                    source_type=SourceType(existing["source_type"]),
                    source_id=existing["source_id"],
                    metadata=json.loads(existing["metadata_json"] or "{}")
                )
                return updated, False

            # Insert novel memory
            cur.execute(
                """
                INSERT INTO memories (
                    id, memory_type, content, canonical_hash, importance,
                    confidence, frequency, created_at, last_seen, status,
                    privacy_level, source_type, source_id, metadata_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    record.id,
                    record.memory_type.value,
                    record.content,
                    record.canonical_hash,
                    record.importance,
                    record.confidence,
                    record.frequency,
                    record.created_at,
                    record.last_seen,
                    record.status.value,
                    record.privacy_level.value,
                    record.source_type.value,
                    record.source_id,
                    json.dumps(record.metadata or {})
                )
            )

            # Record insert in audit log
            self._record_audit(
                conn,
                memory_id=record.id,
                action="INSERT",
                actor=actor,
                details={"content": record.content, "type": record.memory_type.value}
            )

        return record, True

    # -------------------------------------------------------------
    # 2. LIFECYCLE: READ & RETRIEVE BY ID
    # -------------------------------------------------------------
    def get_memory(self, memory_id: str) -> Optional[MemoryRecord]:
        """Retrieves a single memory record by primary ID."""
        conn = self.conn_mgr.get_connection()
        cur = conn.cursor()
        cur.execute("SELECT * FROM memories WHERE id = ?;", (memory_id,))
        row = cur.fetchone()
        if not row:
            return None
        return self._row_to_record(row)

    # -------------------------------------------------------------
    # 3. LIFECYCLE: UPDATE
    # -------------------------------------------------------------
    def update_memory(
        self,
        record: MemoryRecord,
        actor: str = "system"
    ) -> bool:
        """Updates content, importance, confidence, or metadata of an existing memory."""
        conn = self.conn_mgr.get_connection()
        record.canonical_hash = compute_canonical_hash(record.content)
        with conn:
            cur = conn.cursor()
            cur.execute(
                """
                UPDATE memories SET
                    content = ?,
                    canonical_hash = ?,
                    importance = ?,
                    confidence = ?,
                    privacy_level = ?,
                    status = ?,
                    last_seen = ?,
                    metadata_json = ?
                WHERE id = ?;
                """,
                (
                    record.content,
                    record.canonical_hash,
                    record.importance,
                    record.confidence,
                    record.privacy_level.value,
                    record.status.value,
                    time.time(),
                    json.dumps(record.metadata or {}),
                    record.id
                )
            )
            updated = cur.rowcount > 0
            if updated:
                self._record_audit(
                    conn,
                    memory_id=record.id,
                    action="UPDATE",
                    actor=actor,
                    details={"new_content": record.content, "importance": record.importance}
                )
            return updated

    # -------------------------------------------------------------
    # 4. LIFECYCLE: SUPERSEDE & CONTRADICTION HANDLING
    # -------------------------------------------------------------
    def supersede_memory(
        self,
        old_memory_id: str,
        new_record: MemoryRecord,
        reason: str = "contradictory_update",
        actor: str = "system"
    ) -> Tuple[bool, MemoryRecord]:
        """
        Atomically supersedes an older memory with a newer conflicting fact.
        Never silently discards contradictory historical facts.
        """
        conn = self.conn_mgr.get_connection()
        with conn:
            cur = conn.cursor()
            # 1. Fetch old record
            cur.execute("SELECT * FROM memories WHERE id = ?;", (old_memory_id,))
            old_row = cur.fetchone()
            if not old_row:
                raise ValueError(f"Target memory {old_memory_id} does not exist for supersession.")

            # 2. Mark old record as SUPERSEDED
            now = time.time()
            cur.execute(
                "UPDATE memories SET status = 'SUPERSEDED', last_seen = ? WHERE id = ?;",
                (now, old_memory_id)
            )

            # 3. Insert new record as ACTIVE
            new_record.status = MemoryStatus.ACTIVE
            if not new_record.canonical_hash:
                new_record.canonical_hash = compute_canonical_hash(new_record.content)

            cur.execute(
                """
                INSERT INTO memories (
                    id, memory_type, content, canonical_hash, importance,
                    confidence, frequency, created_at, last_seen, status,
                    privacy_level, source_type, source_id, metadata_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    new_record.id,
                    new_record.memory_type.value,
                    new_record.content,
                    new_record.canonical_hash,
                    new_record.importance,
                    new_record.confidence,
                    new_record.frequency,
                    new_record.created_at,
                    new_record.last_seen,
                    new_record.status.value,
                    new_record.privacy_level.value,
                    new_record.source_type.value,
                    new_record.source_id,
                    json.dumps(new_record.metadata or {})
                )
            )

            # 4. Record conflict and resolution ledger
            conflict_id = f"cfl_{uuid.uuid4().hex[:12]}"
            cur.execute(
                """
                INSERT INTO memory_conflicts (
                    id, existing_memory_id, conflicting_content, new_source_type,
                    new_source_id, detected_at, resolution_status, resolution_notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    conflict_id,
                    old_memory_id,
                    new_record.content,
                    new_record.source_type.value,
                    new_record.source_id,
                    now,
                    "RESOLVED_SUPERSEDED",
                    f"Superseded by {new_record.id}: {reason}"
                )
            )

            # 5. Audit logs for both records
            self._record_audit(
                conn,
                memory_id=old_memory_id,
                action="SUPERSEDE",
                actor=actor,
                details={"superseded_by": new_record.id, "reason": reason}
            )
            self._record_audit(
                conn,
                memory_id=new_record.id,
                action="INSERT_SUPERSEDING",
                actor=actor,
                details={"supersedes": old_memory_id, "reason": reason}
            )

        return True, new_record

    # -------------------------------------------------------------
    # 5. LIFECYCLE: SOFT DELETE & PERMANENT DELETE
    # -------------------------------------------------------------
    def soft_delete_memory(
        self,
        memory_id: str,
        reason: str = "user_forget_request",
        actor: str = "system"
    ) -> bool:
        """
        Soft-deletes a memory by marking status as FORGOTTEN.
        Retains audit history while removing it from normal active search.
        """
        conn = self.conn_mgr.get_connection()
        with conn:
            cur = conn.cursor()
            cur.execute(
                "UPDATE memories SET status = 'FORGOTTEN', last_seen = ? WHERE id = ?;",
                (time.time(), memory_id)
            )
            success = cur.rowcount > 0
            if success:
                self._record_audit(
                    conn,
                    memory_id=memory_id,
                    action="SOFT_DELETE",
                    actor=actor,
                    details={"reason": reason}
                )
            return success

    def permanent_delete_memory(
        self,
        memory_id: str,
        actor: str = "system"
    ) -> bool:
        """
        Permanently purges a memory record, its embeddings, and FTS5 entries.
        Also purges derived records where source_id = memory_id.
        Cascading foreign keys handle dependent tables (embeddings, conflicts).
        Strict privacy: audit log retains MINIMAL metadata without retaining deleted content.
        """
        conn = self.conn_mgr.get_connection()
        with conn:
            cur = conn.cursor()
            # 1. Purge any derived records pointing to this memory
            cur.execute("DELETE FROM memories WHERE source_id = ?;", (memory_id,))
            # 2. Purge the target memory record
            cur.execute("DELETE FROM memories WHERE id = ?;", (memory_id,))
            success = cur.rowcount > 0
            if success:
                self._record_audit(
                    conn,
                    memory_id=memory_id,
                    action="PERMANENT_DELETE",
                    actor=actor,
                    details={"timestamp": time.time(), "purged": True}
                )
            return success

    # -------------------------------------------------------------
    # 6. RETRIEVAL: SAFE FTS5 LEXICAL SEARCH WITH METADATA FILTERING
    # -------------------------------------------------------------
    def search_lexical(self, search_filter: MemorySearchFilter) -> List[MemoryRecord]:
        """
        Executes exact lexical and prefix search using SQLite FTS5.
        Guarantees query injection safety, metadata filtering, and privacy boundaries.
        """
        conn = self.conn_mgr.get_connection()
        safe_match = sanitize_fts5_query(search_filter.query)

        # Build dynamic SQL query
        where_clauses: List[str] = ["memories_fts MATCH ?"]
        params: List[Any] = [safe_match]

        # Status filter
        if search_filter.status:
            placeholders = ",".join(["?"] * len(search_filter.status))
            where_clauses.append(f"m.status IN ({placeholders})")
            params.extend([s.value if isinstance(s, MemoryStatus) else str(s) for s in search_filter.status])

        # Memory types filter
        if search_filter.memory_types:
            placeholders = ",".join(["?"] * len(search_filter.memory_types))
            where_clauses.append(f"m.memory_type IN ({placeholders})")
            params.extend([t.value if isinstance(t, MemoryType) else str(t) for t in search_filter.memory_types])

        # Privacy boundary filter
        if search_filter.cloud_safe_only:
            where_clauses.append("m.privacy_level != 'PRIVATE'")
        elif search_filter.privacy_levels:
            placeholders = ",".join(["?"] * len(search_filter.privacy_levels))
            where_clauses.append(f"m.privacy_level IN ({placeholders})")
            params.extend([p.value if isinstance(p, PrivacyLevel) else str(p) for p in search_filter.privacy_levels])

        # Confidence and importance thresholds
        if search_filter.min_confidence > 0.0:
            where_clauses.append("m.confidence >= ?")
            params.append(search_filter.min_confidence)
        if search_filter.min_importance > 1:
            where_clauses.append("m.importance >= ?")
            params.append(search_filter.min_importance)

        # Date boundaries
        if search_filter.created_after:
            where_clauses.append("m.created_at >= ?")
            params.append(search_filter.created_after)
        if search_filter.created_before:
            where_clauses.append("m.created_at <= ?")
            params.append(search_filter.created_before)

        # Multi-user tenant and conversation session isolation
        if search_filter.user_id:
            where_clauses.append("(json_extract(m.metadata_json, '$.user_id') = ? OR m.source_id = ?)")
            params.extend([search_filter.user_id, search_filter.user_id])
        if search_filter.conversation_id:
            where_clauses.append("(json_extract(m.metadata_json, '$.conversation_id') = ? OR m.source_id = ?)")
            params.extend([search_filter.conversation_id, search_filter.conversation_id])

        query_sql = f"""
        SELECT 
            m.*, 
            bm25(memories_fts) AS fts_score
        FROM memories_fts
        JOIN memories m ON memories_fts.memory_id = m.id
        WHERE {" AND ".join(where_clauses)}
        ORDER BY fts_score ASC, m.importance DESC, m.last_seen DESC
        LIMIT ?;
        """
        params.append(search_filter.max_results)

        cur = conn.cursor()
        cur.execute(query_sql, params)
        rows = cur.fetchall()

        results: List[MemoryRecord] = []
        for r in rows:
            rec = self._row_to_record(r)
            # Invert BM25 for ranking presentation (lower is better in sqlite bm25)
            bm25_val = float(r["fts_score"])
            rec.score = round(1.0 / (1.0 + max(0.0, -bm25_val)), 4)
            results.append(rec)

        # Optional project filter on metadata
        if search_filter.project_filter:
            p_low = search_filter.project_filter.lower()
            results = [
                rec for rec in results
                if p_low in rec.content.lower() or rec.metadata.get("project", "").lower() == p_low
            ]

        return results

    # -------------------------------------------------------------
    # 7. CONVERSATION SUMMARIES
    # -------------------------------------------------------------
    def save_conversation_summary(self, summary: ConversationSummaryRecord) -> str:
        """Persists a rolling conversation summary."""
        conn = self.conn_mgr.get_connection()
        with conn:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO conversation_summaries (
                    id, conversation_id, start_turn_id, end_turn_id,
                    summary_text, key_topics_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    summary.id,
                    summary.conversation_id,
                    summary.start_turn_id,
                    summary.end_turn_id,
                    summary.summary_text,
                    json.dumps(summary.key_topics or []),
                    summary.created_at
                )
            )
        return summary.id

    def get_conversation_summaries(self, conversation_id: str) -> List[ConversationSummaryRecord]:
        """Retrieves episodic summaries for a conversation session."""
        conn = self.conn_mgr.get_connection()
        cur = conn.cursor()
        cur.execute(
            "SELECT * FROM conversation_summaries WHERE conversation_id = ? ORDER BY created_at ASC;",
            (conversation_id,)
        )
        rows = cur.fetchall()
        return [
            ConversationSummaryRecord(
                id=r["id"],
                conversation_id=r["conversation_id"],
                start_turn_id=r["start_turn_id"],
                end_turn_id=r["end_turn_id"],
                summary_text=r["summary_text"],
                key_topics=json.loads(r["key_topics_json"] or "[]"),
                created_at=r["created_at"]
            )
            for r in rows
        ]

    def purge_summaries_referencing(self, text_snippet: str) -> int:
        """Removes or scrubs conversation summaries mentioning a deleted concept."""
        conn = self.conn_mgr.get_connection()
        with conn:
            cur = conn.cursor()
            cur.execute(
                "DELETE FROM conversation_summaries WHERE summary_text LIKE ? OR key_topics_json LIKE ?;",
                (f"%{text_snippet}%", f"%{text_snippet}%")
            )
            return cur.rowcount

    # -------------------------------------------------------------
    # 8. AUDIT & CONFLICT INSPECTION
    # -------------------------------------------------------------
    def get_audit_trail(self, memory_id: str) -> List[MemoryAuditRecord]:
        """Retrieves full audit log history for a memory record."""
        conn = self.conn_mgr.get_connection()
        cur = conn.cursor()
        cur.execute(
            "SELECT * FROM memory_audit_log WHERE memory_id = ? ORDER BY timestamp ASC;",
            (memory_id,)
        )
        rows = cur.fetchall()
        return [
            MemoryAuditRecord(
                id=r["id"],
                memory_id=r["memory_id"],
                action=r["action"],
                actor=r["actor"],
                details=json.loads(r["details_json"] or "{}"),
                timestamp=r["timestamp"]
            )
            for r in rows
        ]

    def get_conflicts(self, memory_id: Optional[str] = None) -> List[MemoryConflictRecord]:
        """Returns detected historical contradictions and their resolutions."""
        conn = self.conn_mgr.get_connection()
        cur = conn.cursor()
        if memory_id:
            cur.execute(
                "SELECT * FROM memory_conflicts WHERE existing_memory_id = ? ORDER BY detected_at DESC;",
                (memory_id,)
            )
        else:
            cur.execute("SELECT * FROM memory_conflicts ORDER BY detected_at DESC;")
        rows = cur.fetchall()
        return [
            MemoryConflictRecord(
                id=r["id"],
                existing_memory_id=r["existing_memory_id"],
                conflicting_content=r["conflicting_content"],
                new_source_type=SourceType(r["new_source_type"]),
                new_source_id=r["new_source_id"],
                detected_at=r["detected_at"],
                resolution_status=r["resolution_status"],
                resolution_notes=r["resolution_notes"]
            )
            for r in rows
        ]

    def record_conflict(self, conflict: MemoryConflictRecord) -> bool:
        """Records a conflict audit entry into memory_conflicts table."""
        conn = self.conn_mgr.get_connection()
        with conn:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO memory_conflicts (
                    id, existing_memory_id, conflicting_content, new_source_type,
                    new_source_id, detected_at, resolution_status, resolution_notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    conflict.id,
                    conflict.existing_memory_id,
                    conflict.conflicting_content,
                    conflict.new_source_type.value if hasattr(conflict.new_source_type, "value") else str(conflict.new_source_type),
                    conflict.new_source_id,
                    conflict.detected_at,
                    conflict.resolution_status,
                    conflict.resolution_notes
                )
            )
            return cur.rowcount > 0

    def count_memories(self, status: Optional[MemoryStatus] = None) -> int:
        """Returns the total number of memories by status."""
        conn = self.conn_mgr.get_connection()
        cur = conn.cursor()
        if status:
            cur.execute("SELECT COUNT(*) FROM memories WHERE status = ?;", (status.value,))
        else:
            cur.execute("SELECT COUNT(*) FROM memories;")
        row = cur.fetchone()
        return row[0] if row else 0

    # -------------------------------------------------------------
    # 9. EMBEDDING PERSISTENCE & DENSE VECTOR RETRIEVAL
    # -------------------------------------------------------------
    def save_embedding(
        self,
        memory_id: str,
        vector: Any,
        model_name: str,
        status: str = "VALID"
    ) -> None:
        """
        Persists a float32 vector embedding for a memory.
        Validates dimensions and finiteness before atomic commit.
        """
        import numpy as np
        vec = np.asarray(vector, dtype=np.float32)
        if not np.all(np.isfinite(vec)):
            raise ValueError("Embedding vector contains NaN or Inf values.")
        blob = vec.tobytes()
        dims = len(vec)
        now = time.time()

        conn = self.conn_mgr.get_connection()
        with conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO memory_embeddings (
                    memory_id, embedding, dimensions, model_name, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?);
                """,
                (memory_id, blob, dims, model_name, status, now)
            )

    def get_embedding(self, memory_id: str) -> Optional[Any]:
        """Retrieves and deserializes the float32 vector embedding for a memory ID."""
        import numpy as np
        conn = self.conn_mgr.get_connection()
        cur = conn.cursor()
        cur.execute(
            "SELECT embedding, dimensions FROM memory_embeddings WHERE memory_id = ? AND status = 'VALID';",
            (memory_id,)
        )
        row = cur.fetchone()
        if not row:
            return None
        blob, dims = row[0], row[1]
        vec = np.frombuffer(blob, dtype=np.float32)
        if len(vec) != dims:
            raise ValueError(f"Vector byte length mismatch for memory {memory_id}")
        return vec

    def get_memories_with_embeddings(
        self,
        cloud_safe_only: bool = False,
        status: Optional[MemoryStatus] = MemoryStatus.ACTIVE,
        privacy_levels: Optional[List[PrivacyLevel]] = None
    ) -> List[Tuple[MemoryRecord, Any]]:
        """
        Retrieves active memories joined with their deserialized float32 embeddings.
        Applies privacy boundary filtering at the SQL layer.
        """
        import numpy as np
        conn = self.conn_mgr.get_connection()
        where_clauses = ["e.status = 'VALID'"]
        params: List[Any] = []

        if status:
            where_clauses.append("m.status = ?")
            params.append(status.value if isinstance(status, MemoryStatus) else str(status))

        if cloud_safe_only:
            where_clauses.append("m.privacy_level != 'PRIVATE'")
        elif privacy_levels:
            placeholders = ",".join(["?"] * len(privacy_levels))
            where_clauses.append(f"m.privacy_level IN ({placeholders})")
            params.extend([p.value if isinstance(p, PrivacyLevel) else str(p) for p in privacy_levels])

        query = f"""
        SELECT m.*, e.embedding, e.dimensions
        FROM memories m
        JOIN memory_embeddings e ON m.id = e.memory_id
        WHERE {" AND ".join(where_clauses)};
        """

        cur = conn.cursor()
        cur.execute(query, params)
        rows = cur.fetchall()

        results = []
        for r in rows:
            rec = self._row_to_record(r)
            blob = r["embedding"]
            dims = r["dimensions"]
            vec = np.frombuffer(blob, dtype=np.float32)
            results.append((rec, vec))
        return results

    # -------------------------------------------------------------
    # INTERNAL HELPERS
    # -------------------------------------------------------------
    def _record_audit(
        self,
        conn: sqlite3.Connection,
        memory_id: str,
        action: str,
        actor: str,
        details: Dict[str, Any]
    ) -> None:
        """Internal helper to insert audit trail records within an active transaction."""
        audit_id = f"aud_{uuid.uuid4().hex[:12]}"
        conn.execute(
            """
            INSERT INTO memory_audit_log (id, memory_id, action, actor, details_json, timestamp)
            VALUES (?, ?, ?, ?, ?, ?);
            """,
            (audit_id, memory_id, action, actor, json.dumps(details), time.time())
        )

    def _row_to_record(self, row: sqlite3.Row) -> MemoryRecord:
        """Converts an SQLite row into a clean MemoryRecord dataclass instance."""
        return MemoryRecord(
            id=row["id"],
            memory_type=MemoryType(row["memory_type"]),
            content=row["content"],
            canonical_hash=row["canonical_hash"],
            importance=row["importance"],
            confidence=row["confidence"],
            frequency=row["frequency"],
            created_at=row["created_at"],
            last_seen=row["last_seen"],
            status=MemoryStatus(row["status"]),
            privacy_level=PrivacyLevel(row["privacy_level"]),
            source_type=SourceType(row["source_type"]),
            source_id=row["source_id"],
            metadata=json.loads(row["metadata_json"] or "{}")
        )
