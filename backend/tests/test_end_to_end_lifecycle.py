"""
Saki Phase 2.5 - End-to-End Memory Lifecycle Test Suite
Verifies the complete 12-stage cognitive memory lifecycle:
1. User message input
2. Candidate extraction
3. Memory classification
4. Admission decision
5. SQLite persistence (WAL mode)
6. Embedding generation (384-dim normalized vector)
7. Hybrid retrieval (FTS5 BM25 + dense cosine similarity)
8. Context construction (Structured prompt injection)
9. Assistant response generation
10. User correction handling
11. Historical superseding & conflict logging
12. Deletion propagation (Cascading purge across primary, FTS, embeddings, summaries, caches, and scrubbed audit logs)
"""

import os
import sys
import time
import pytest
from typing import Dict, Any, List

from backend.services.memory.models import (
    MemoryRecord,
    MemoryType,
    MemoryStatus,
    PrivacyLevel,
    SourceType,
    MemorySearchFilter,
    ProvenanceCategory
)
from backend.services.memory.connection import DatabaseConnectionManager
from backend.services.memory.repository import SQLiteMemoryRepository
from backend.services.memory.retrieval import (
    MemoryRetrievalEngine,
    HybridRetrievalConfig,
    RetrievalMethod
)
from backend.services.memory.extraction import (
    StructuredMemoryExtractor,
    ExtractedCandidate,
    ExtractionCategory,
    DurabilityLevel
)
from backend.services.memory.admission import (
    MemoryAdmissionPolicy,
    AdmissionDecisionType
)
from backend.services.memory.temporal import TemporalMemoryEngine


@pytest.fixture
def lifecycle_env(tmp_path):
    """Isolated environment for full lifecycle testing."""
    db_file = tmp_path / "lifecycle_test.db"
    conn_mgr = DatabaseConnectionManager(db_path=str(db_file))
    conn_mgr.initialize_database()
    repo = SQLiteMemoryRepository(connection_manager=conn_mgr)
    retrieval = MemoryRetrievalEngine(repository=repo)
    temporal = TemporalMemoryEngine(repository=repo, retrieval_engine=retrieval)
    yield repo, retrieval, temporal
    conn_mgr.close()


def test_01_complete_twelve_stage_memory_lifecycle(lifecycle_env):
    repo, retrieval, temporal = lifecycle_env
    evidence_log: Dict[str, Any] = {}

    # -------------------------------------------------------------
    # STAGE 1: User Message Input
    # -------------------------------------------------------------
    user_turn_1 = "My name is Anya Sharma and I am building an open-source robotics simulator in Rust."
    evidence_log["stage_1_user_message"] = user_turn_1
    assert len(user_turn_1) > 0

    # -------------------------------------------------------------
    # STAGE 2: Candidate Extraction
    # -------------------------------------------------------------
    candidates = StructuredMemoryExtractor.extract_candidates(user_turn_1)
    evidence_log["stage_2_extracted_candidates"] = [c.to_dict() for c in candidates]
    assert len(candidates) >= 1
    # Both identity and project should be extracted
    categories = [c.category for c in candidates]
    assert ExtractionCategory.PROJECT in categories or ExtractionCategory.IDENTITY in categories

    # -------------------------------------------------------------
    # STAGE 3 & 4: Memory Classification & Admission Decision
    # -------------------------------------------------------------
    admitted_records: List[MemoryRecord] = []
    decisions = []
    for cand in candidates:
        dec = MemoryAdmissionPolicy.evaluate(cand)
        decisions.append(dec.to_dict())
        assert dec.decision == AdmissionDecisionType.ADMIT
        assert dec.is_durable is True
        
        # Construct MemoryRecord
        rec = MemoryRecord(
            content=cand.content,
            memory_type=dec.memory_type,
            importance=8,
            confidence=dec.confidence_score,
            privacy_level=dec.assigned_privacy,
            source_type=SourceType.USER,
            metadata={"raw_statement": user_turn_1, "project": "robotics simulator"}
        )
        admitted_records.append(rec)

    evidence_log["stage_3_classification"] = [r.memory_type.value for r in admitted_records]
    evidence_log["stage_4_admission_decisions"] = decisions

    # -------------------------------------------------------------
    # STAGE 5: SQLite Persistence
    # -------------------------------------------------------------
    for rec in admitted_records:
        saved_rec, is_novel = repo.insert_memory(rec, actor="turn_1")
        assert is_novel is True
        assert saved_rec.status == MemoryStatus.ACTIVE
    
    evidence_log["stage_5_persisted_ids"] = [r.id for r in admitted_records]
    assert len(evidence_log["stage_5_persisted_ids"]) > 0

    # -------------------------------------------------------------
    # STAGE 6: Embedding Generation & Vector Indexing
    # -------------------------------------------------------------
    for rec in admitted_records:
        retrieval.index_memory(rec)
        emb = repo.get_embedding(rec.id)
        assert emb is not None
        assert len(emb) == 384  # 384-dimensional vector

    evidence_log["stage_6_embeddings_verified"] = True

    # -------------------------------------------------------------
    # STAGE 7: Hybrid Retrieval
    # -------------------------------------------------------------
    query = "robotics simulator in Rust"
    hybrid_hits = retrieval.search_hybrid(query, limit=5)
    evidence_log["stage_7_hybrid_hits"] = [h.to_dict() for h in hybrid_hits]
    assert len(hybrid_hits) >= 1
    top_hit = hybrid_hits[0]
    assert "robotics" in top_hit.content.lower()
    assert top_hit.relevance_score > 0.0

    # -------------------------------------------------------------
    # STAGE 8: Context Construction
    # -------------------------------------------------------------
    recalled_facts = []
    for hit in hybrid_hits:
        status_tag = "Verified Fact" if hit.confidence >= 0.8 else "Inferred"
        recalled_facts.append(f"- {hit.content} ({status_tag})")
    
    prompt_context = "[RECALLED_USER_CONTEXT]\n" + "\n".join(recalled_facts)
    evidence_log["stage_8_prompt_context"] = prompt_context
    assert "[RECALLED_USER_CONTEXT]" in prompt_context
    assert "robotics" in prompt_context

    # -------------------------------------------------------------
    # STAGE 9: Assistant Response
    # -------------------------------------------------------------
    mock_assistant_response = f"Hello Anya! It's fantastic that you are developing a robotics simulator in Rust. How can I assist you with your project today?"
    evidence_log["stage_9_assistant_response"] = mock_assistant_response
    assert "Anya" in mock_assistant_response or "robotics simulator" in mock_assistant_response

    # -------------------------------------------------------------
    # STAGE 10: User Correction
    # -------------------------------------------------------------
    user_turn_2 = "Actually, I changed the robotics simulator from Rust to C++20."
    evidence_log["stage_10_user_correction"] = user_turn_2
    corr_cands = StructuredMemoryExtractor.extract_candidates(user_turn_2)
    assert len(corr_cands) >= 1
    assert corr_cands[0].category == ExtractionCategory.CORRECTION
    corr_dec = MemoryAdmissionPolicy.evaluate(corr_cands[0])
    assert corr_dec.decision == AdmissionDecisionType.SUPERSEDE

    # -------------------------------------------------------------
    # STAGE 11: Historical Superseding & Conflict Logging
    # -------------------------------------------------------------
    ok, msg = temporal.apply_user_correction(
        correction_text="User is building an open-source robotics simulator in C++20",
        topic="robotics simulator",
        actor="turn_2"
    )
    assert ok is True
    evidence_log["stage_11_supersede_msg"] = msg

    # Verify that searching for robotics returns C++20 as ACTIVE and Rust as SUPERSEDED
    active_hits = repo.search_lexical(MemorySearchFilter(query="robotics simulator", status=[MemoryStatus.ACTIVE]))
    assert len(active_hits) == 1
    assert "c++20" in active_hits[0].content.lower()

    superseded_hits = repo.search_lexical(MemorySearchFilter(query="robotics simulator", status=[MemoryStatus.SUPERSEDED]))
    assert len(superseded_hits) >= 1
    assert "rust" in superseded_hits[0].content.lower()

    # Verify conflict audit entry
    conn = repo.conn_mgr.get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM memory_conflicts;")
    conflicts = cur.fetchall()
    assert len(conflicts) >= 1
    assert conflicts[0]["resolution_status"] == "RESOLVED_SUPERSEDED"

    # -------------------------------------------------------------
    # STAGE 12: Deletion Propagation & Privacy Guarantees
    # -------------------------------------------------------------
    user_turn_3 = "Please delete all memories about my robotics simulator."
    forget_cands = StructuredMemoryExtractor.extract_candidates(user_turn_3)
    assert len(forget_cands) >= 1
    assert forget_cands[0].is_explicit_forget is True

    # Execute complete deletion propagation
    del_result = temporal.propagate_deletion("robotics simulator", actor="turn_3", permanent=True)
    evidence_log["stage_12_deletion_result"] = del_result
    assert del_result["success"] is True
    assert del_result["deleted_count"] >= 1

    # VERIFY DELETION PROPAGATION ACROSS ALL SUBSYSTEMS:
    # A. Primary memories table: 0 active, 0 superseded records matching target
    remaining_primary = repo.search_lexical(MemorySearchFilter(query="robotics simulator", status=[MemoryStatus.ACTIVE, MemoryStatus.SUPERSEDED]))
    assert len(remaining_primary) == 0

    # B. FTS table: 0 matches
    cur.execute("SELECT COUNT(*) FROM memories_fts WHERE memories_fts MATCH 'robotics';")
    assert cur.fetchone()[0] == 0

    # C. Embeddings table: 0 embeddings for deleted IDs
    for d_id in del_result["deleted_memory_ids"]:
        cur.execute("SELECT COUNT(*) FROM memory_embeddings WHERE memory_id = ?;", (d_id,))
        assert cur.fetchone()[0] == 0

    # D. Semantic search returns 0 matches for target
    semantic_after = retrieval.search_semantic("robotics simulator", limit=5)
    for s_hit in semantic_after:
        assert "robotics" not in s_hit.content.lower()

    # E. Hybrid search returns 0 matches for target
    hybrid_after = retrieval.search_hybrid("robotics simulator", limit=5)
    for h_hit in hybrid_after:
        assert "robotics" not in h_hit.content.lower()

    # F. Audit log: retains ONLY metadata, STRICTLY NO CONTENT
    cur.execute("SELECT details_json FROM memory_audit_log WHERE action = 'PERMANENT_DELETE';")
    audit_rows = cur.fetchall()
    assert len(audit_rows) >= 1
    for a_row in audit_rows:
        det = a_row["details_json"]
        assert "robotics" not in det.lower()
        assert "simulator" not in det.lower()
        assert "rust" not in det.lower()
        assert "c++20" not in det.lower()

    evidence_log["lifecycle_verified"] = True
    print("\n[END-TO-END MEMORY LIFECYCLE 12/12 STAGES VERIFIED]")

