"""
Saki Phase 2.4 - Memory Transparency & User Control API Routes
Provides full REST endpoints for:
- Backward-compatible legacy memory retrieval (GET /api/memory).
- Listing stored memories with pagination & status filters (GET /api/memory/items).
- Semantic & hybrid memory search (POST /api/memory/search).
- Reviewing unverified inferred memories (GET /api/memory/inferred).
- User corrections & updates (PUT /api/memory/items/{item_id}).
- Cascading deletion of individual memories (DELETE /api/memory/items/{item_id}).
- Provenance and conflict audit inspection (GET /api/memory/items/{item_id}/provenance).
"""

from typing import List, Dict, Any, Optional
from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, Field

from backend.models.schemas import MemoryResponse
from backend.services.memory_service import load_memory, delete_legacy_memory_item
from backend.services.memory.connection import db_manager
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

router = APIRouter()

# Global repository and engine references
repo = SQLiteMemoryRepository(connection_manager=db_manager)
retrieval_engine = MemoryRetrievalEngine(repository=repo)


# -------------------------
# REQUEST & RESPONSE MODELS
# -------------------------
class MemoryItemModel(BaseModel):
    id: str
    content: str
    type: str
    importance: int
    confidence: float
    status: str
    privacy_level: str
    source: str
    created_at: float
    last_seen: float
    metadata: Dict[str, Any] = Field(default_factory=dict)


class MemorySearchRequest(BaseModel):
    query: str
    limit: int = Field(default=10, ge=1, le=50)
    cloud_safe_only: bool = False
    project_filter: Optional[str] = None


class MemoryCorrectionRequest(BaseModel):
    new_content: str
    reason: str = "user_manual_correction"
    importance: Optional[int] = None
    confidence: Optional[float] = None
    privacy_level: Optional[str] = None


class ProvenanceResponse(BaseModel):
    memory_id: str
    content: str
    source_type: str
    status: str
    created_at: float
    conflicts: List[Dict[str, Any]] = Field(default_factory=list)
    audit_history: List[Dict[str, Any]] = Field(default_factory=list)


# -------------------------
# 1. LEGACY COMPATIBILITY
# -------------------------
@router.get("/memory", response_model=MemoryResponse)
def get_legacy_memory():
    """Backward-compatible endpoint returning data/memory.json structure."""
    return load_memory()


# -------------------------
# 2. VIEWING & LISTING MEMORIES
# -------------------------
@router.get("/memory/items", response_model=List[MemoryItemModel])
def list_memories(
    status_filter: str = Query("ACTIVE", description="ACTIVE, SUPERSEDED, DELETED, or ALL"),
    privacy_filter: Optional[str] = Query(None, description="PRIVATE, INTERNAL, or PUBLIC"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0)
):
    """Lists stored memories with filtering by status and privacy."""
    conn = repo.conn_mgr.get_connection()
    cur = conn.cursor()

    where_clauses = []
    params = []

    if status_filter.upper() != "ALL":
        where_clauses.append("status = ?")
        params.append(status_filter.upper())

    if privacy_filter:
        where_clauses.append("privacy_level = ?")
        params.append(privacy_filter.upper())

    where_str = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
    query = f"""
        SELECT * FROM memories
        {where_str}
        ORDER BY created_at DESC
        LIMIT ? OFFSET ?;
    """
    params.extend([limit, offset])

    cur.execute(query, params)
    rows = cur.fetchall()

    results = []
    for r in rows:
        rec = repo._row_to_record(r)
        results.append(
            MemoryItemModel(
                id=rec.id,
                content=rec.content,
                type=rec.memory_type.value,
                importance=rec.importance,
                confidence=round(rec.confidence, 2),
                status=rec.status.value,
                privacy_level=rec.privacy_level.value,
                source=rec.source_type.value,
                created_at=rec.created_at,
                last_seen=rec.last_seen,
                metadata=rec.metadata
            )
        )
    return results


# -------------------------
# 3. SEARCHING MEMORIES
# -------------------------
@router.post("/memory/search")
def search_memories(req: MemorySearchRequest):
    """Executes hybrid lexical/semantic search over stored memories."""
    sf = MemorySearchFilter(
        query=req.query,
        cloud_safe_only=req.cloud_safe_only,
        max_results=req.limit,
        project_filter=req.project_filter
    )
    hits = retrieval_engine.search_hybrid(req.query, search_filter=sf, limit=req.limit)
    return {"hits": [h.to_dict() for h in hits]}


# -------------------------
# 4. REVIEWING INFERRED MEMORIES
# -------------------------
@router.get("/memory/inferred", response_model=List[MemoryItemModel])
def list_inferred_memories():
    """Lists unverified inferred memories (confidence < 0.70 or source_type='INFERENCE') for user review."""
    conn = repo.conn_mgr.get_connection()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT * FROM memories
        WHERE status = 'ACTIVE' AND (confidence < 0.70 OR source_type = 'INFERENCE')
        ORDER BY confidence ASC;
        """
    )
    rows = cur.fetchall()
    return [
        MemoryItemModel(
            id=rec.id,
            content=rec.content,
            type=rec.memory_type.value,
            importance=rec.importance,
            confidence=round(rec.confidence, 2),
            status=rec.status.value,
            privacy_level=rec.privacy_level.value,
            source=rec.source_type.value,
            created_at=rec.created_at,
            last_seen=rec.last_seen,
            metadata=rec.metadata
        )
        for rec in (repo._row_to_record(r) for r in rows)
    ]


# -------------------------
# 5. USER CORRECTION API
# -------------------------
@router.put("/memory/items/{item_id}", response_model=MemoryItemModel)
def correct_memory(item_id: str, req: MemoryCorrectionRequest):
    """
    Corrects a memory record. Supersedes the outdated record
    and creates a new active version with linked conflict provenance.
    """
    existing = repo.get_memory(item_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Memory record not found")

    new_record = MemoryRecord(
        content=req.new_content,
        memory_type=existing.memory_type,
        importance=req.importance if req.importance is not None else existing.importance,
        confidence=req.confidence if req.confidence is not None else 1.0,
        privacy_level=PrivacyLevel(req.privacy_level.upper()) if req.privacy_level else existing.privacy_level,
        source_type=SourceType.USER,
        metadata={**existing.metadata, "corrected_from_id": item_id}
    )

    success = repo.supersede_memory(
        old_memory_id=item_id,
        new_record=new_record,
        actor="user_api",
        reason=req.reason
    )
    if not success:
        raise HTTPException(status_code=500, detail="Failed to apply memory correction")

    retrieval_engine.index_memory(new_record)
    return MemoryItemModel(
        id=new_record.id,
        content=new_record.content,
        type=new_record.memory_type.value,
        importance=new_record.importance,
        confidence=round(new_record.confidence, 2),
        status=new_record.status.value,
        privacy_level=new_record.privacy_level.value,
        source=new_record.source_type.value,
        created_at=new_record.created_at,
        last_seen=new_record.last_seen,
        metadata=new_record.metadata
    )


# -------------------------
# 6. MEMORY DELETION API
# -------------------------
@router.delete("/memory/items/{item_id}", status_code=status.HTTP_200_OK)
def delete_memory(
    item_id: str,
    permanent: bool = Query(True, description="True for cascading purge; False for soft-delete")
):
    """
    Deletes an individual memory.
    If permanent=True: cascading purge across memories, embeddings, and FTS5.
    If permanent=False: status updated to 'DELETED' (omitted from queries).
    """
    existing = repo.get_memory(item_id)
    if not existing:
        # Fall back cleanly to legacy JSON memory item deletion if item came from data/memory.json
        if delete_legacy_memory_item(item_id):
            return {
                "status": "deleted",
                "memory_id": item_id,
                "permanent": True,
                "purged_embeddings": False
            }
        raise HTTPException(status_code=404, detail="Memory record not found")

    if permanent:
        ok = repo.permanent_delete_memory(item_id, actor="user_api")
    else:
        ok = repo.soft_delete_memory(item_id, actor="user_api", reason="user_requested_soft_deletion")

    if not ok:
        raise HTTPException(status_code=500, detail="Failed to delete memory record")

    delete_legacy_memory_item(item_id)

    return {
        "status": "deleted",
        "memory_id": item_id,
        "permanent": permanent,
        "purged_embeddings": permanent
    }


# -------------------------
# 7. PROVENANCE & AUDIT API
# -------------------------
@router.get("/memory/items/{item_id}/provenance", response_model=ProvenanceResponse)
def get_memory_provenance(item_id: str):
    """Returns complete historical audit trail and conflict records for a memory."""
    rec = repo.get_memory(item_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Memory record not found")

    conn = repo.conn_mgr.get_connection()
    cur = conn.cursor()

    # Fetch conflicts
    cur.execute("SELECT * FROM memory_conflicts WHERE existing_memory_id = ?;", (item_id,))
    c_rows = cur.fetchall()
    conflicts = [
        {
            "id": r["id"],
            "conflicting_content": r["conflicting_content"],
            "detected_at": r["detected_at"],
            "resolution_status": r["resolution_status"],
            "resolution_notes": r["resolution_notes"]
        }
        for r in c_rows
    ]

    # Fetch audit log
    cur.execute("SELECT * FROM memory_audit_log WHERE memory_id = ? ORDER BY timestamp ASC;", (item_id,))
    a_rows = cur.fetchall()
    audit_history = [
        {
            "id": r["id"],
            "action": r["action"],
            "actor": r["actor"],
            "timestamp": r["timestamp"],
            "details": r["details_json"]
        }
        for r in a_rows
    ]

    return ProvenanceResponse(
        memory_id=rec.id,
        content=rec.content,
        source_type=rec.source_type.value,
        status=rec.status.value,
        created_at=rec.created_at,
        conflicts=conflicts,
        audit_history=audit_history
    )
