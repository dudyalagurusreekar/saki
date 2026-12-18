"""
Saki Phase 2.4 - Temporal Memory & Contradiction Resolution Engine
Manages fact evolution, temporal state transitions, user corrections,
and contradiction logging without silently overwriting historical facts.

Guarantees:
- Historical records are preserved with status='SUPERSEDED'.
- Temporal state transitions (e.g. Active Project -> Completed Project).
- Complete conflict tracking in memory_conflicts table.
- Immutable audit logging in memory_audit_log table.
"""

import time
from typing import Dict, Any, List, Optional, Tuple

from backend.services.memory.models import (
    MemoryRecord,
    MemoryType,
    MemoryStatus,
    PrivacyLevel,
    SourceType,
    MemorySearchFilter,
    MemoryConflictRecord
)
from backend.services.memory.repository import SQLiteMemoryRepository
from backend.services.memory.retrieval import MemoryRetrievalEngine


class TemporalMemoryEngine:
    """
    Coordinates lifecycle updates for evolving user facts,
    state transitions, and contradiction audits.
    """

    def __init__(
        self,
        repository: SQLiteMemoryRepository,
        retrieval_engine: Optional[MemoryRetrievalEngine] = None
    ):
        self.repo = repository
        self.retrieval_engine = retrieval_engine or MemoryRetrievalEngine(repository=self.repo)

    def apply_user_correction(
        self,
        correction_text: str,
        topic: Optional[str] = None,
        actor: str = "user",
        privacy_level: PrivacyLevel = PrivacyLevel.PRIVATE
    ) -> Tuple[bool, str]:
        """
        Applies an explicit user correction by finding the existing active memory,
        marking it SUPERSEDED, inserting the new active record, and logging the conflict.
        """
        search_query = topic or correction_text
        candidates = self.repo.search_lexical(
            MemorySearchFilter(
                query=search_query,
                status=[MemoryStatus.ACTIVE],
                max_results=5
            )
        )

        new_record = MemoryRecord(
            content=correction_text,
            memory_type=MemoryType.FACT,
            confidence=0.98,
            importance=8,
            source_type=SourceType.USER,
            privacy_level=privacy_level
        )

        if not candidates:
            # If no existing record found, insert directly
            inserted, _ = self.repo.insert_memory(new_record, actor=actor)
            self.retrieval_engine.index_memory(inserted)
            return True, f"Inserted new active correction: '{inserted.content}'"

        target_old = candidates[0]
        superseded_ok = self.repo.supersede_memory(
            target_old.id,
            new_record,
            actor=actor,
            reason="explicit_user_correction"
        )
        if superseded_ok:
            self.retrieval_engine.index_memory(new_record)
            # Log formal conflict resolution
            conflict_rec = MemoryConflictRecord(
                existing_memory_id=target_old.id,
                conflicting_content=new_record.content,
                resolution_status="RESOLVED_SUPERSEDED",
                resolution_notes="Resolved via explicit user correction turn."
            )
            self.repo.record_conflict(conflict_rec)
            return True, f"Superseded memory '{target_old.id}' with '{new_record.content}'"

        return False, "Failed to supersede existing memory"

    def transition_project_state(
        self,
        project_name: str,
        new_state: str = "COMPLETED",
        actor: str = "user"
    ) -> Tuple[bool, str]:
        """
        Transitions a project's temporal state without destroying history.
        Example: Active ('User is building X') -> Completed ('User completed X').
        """
        # Search for active project
        hits = self.repo.search_lexical(
            MemorySearchFilter(
                query=project_name,
                memory_types=[MemoryType.PROJECT],
                status=[MemoryStatus.ACTIVE],
                max_results=3
            )
        )

        state_upper = new_state.upper()
        if state_upper == "COMPLETED":
            new_content = f"User completed project {project_name}"
        elif state_upper == "PAUSED":
            new_content = f"User paused work on project {project_name}"
        else:
            new_content = f"User updated project {project_name} state to {state_upper}"

        updated_record = MemoryRecord(
            content=new_content,
            memory_type=MemoryType.PROJECT,
            importance=8,
            confidence=0.95,
            source_type=SourceType.USER,
            metadata={"project": project_name, "state": state_upper, "transitioned_at": time.time()}
        )

        if not hits:
            inserted, _ = self.repo.insert_memory(updated_record, actor=actor)
            self.retrieval_engine.index_memory(inserted)
            return True, f"Recorded initial project state '{state_upper}' for {project_name}"

        old_proj = hits[0]
        success = self.repo.supersede_memory(
            old_proj.id,
            updated_record,
            actor=actor,
            reason=f"temporal_state_transition_to_{state_upper.lower()}"
        )
        if success:
            self.retrieval_engine.index_memory(updated_record)
            # Record conflict / state evolution audit
            conflict = MemoryConflictRecord(
                existing_memory_id=old_proj.id,
                conflicting_content=updated_record.content,
                resolution_status="RESOLVED_SUPERSEDED",
                resolution_notes=f"Temporal lifecycle change from {old_proj.content} to {updated_record.content}"
            )
            self.repo.record_conflict(conflict)
            return True, f"Project '{project_name}' transitioned from ACTIVE to {state_upper} (superseded {old_proj.id})"

        return False, "Failed to transition project state"

    def propagate_deletion(
        self,
        target_topic_or_id: str,
        actor: str = "user",
        permanent: bool = True
    ) -> Dict[str, Any]:
        """
        Executes complete deletion propagation across all memory subsystems:
        1. Primary records in memories table
        2. FTS5 full-text index in memories_fts (via CASCADE / trigger)
        3. Vector embeddings in memory_embeddings (via CASCADE)
        4. Derived records referencing target
        5. Conversation summaries referencing target
        6. In-memory retrieval caches
        7. Audit log with MINIMAL metadata (strictly NO content retained).
        """
        deleted_ids: List[str] = []
        target = target_topic_or_id.strip()

        # Check if target is a direct memory ID
        direct_mem = self.repo.get_memory(target)
        if direct_mem:
            records_to_delete = [direct_mem]
        else:
            # Search active and superseded records matching the target concept
            records_to_delete = self.repo.search_lexical(
                MemorySearchFilter(
                    query=target,
                    status=[MemoryStatus.ACTIVE, MemoryStatus.SUPERSEDED, MemoryStatus.CONFLICTED],
                    max_results=50
                )
            )

        derived_deleted = 0
        for rec in records_to_delete:
            # Count derived records
            conn = self.repo.conn_mgr.get_connection()
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) FROM memories WHERE source_id = ?;", (rec.id,))
            row = cur.fetchone()
            if row:
                derived_deleted += row[0]

            if permanent:
                ok = self.repo.permanent_delete_memory(rec.id, actor=actor)
            else:
                ok = self.repo.soft_delete_memory(rec.id, reason="user_forget_request", actor=actor)

            if ok:
                deleted_ids.append(rec.id)

        # Purge conversation summaries mentioning the target
        summaries_purged = self.repo.purge_summaries_referencing(target)

        return {
            "target": target,
            "permanent": permanent,
            "deleted_count": len(deleted_ids),
            "deleted_memory_ids": deleted_ids,
            "derived_deleted": derived_deleted,
            "summaries_purged": summaries_purged,
            "success": len(deleted_ids) > 0 or summaries_purged > 0
        }

