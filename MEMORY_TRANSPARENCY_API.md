# SAKI MEMORY TRANSPARENCY & USER CONTROL API SPECIFICATION

> **Router Module:** `backend/routes/memory.py`  
> **Framework:** FastAPI  
> **Status:** IMPLEMENTED & OPERATIONAL  
> **Date:** 2026-11-11  

---

## 1. Overview

Saki provides an open, transparent API surface for user data governance. Users can view, query, edit, delete, inspect provenance, and review assistant inferences stored in the SQLite memory subsystem.

All endpoints are hosted under `/api/memory`.

---

## 2. API Endpoints

### 2.1 List Memory Items
- **Endpoint:** `GET /api/memory/items`
- **Query Parameters:**
  - `status` (string, optional): e.g. `ACTIVE`, `SUPERSEDED`, `DELETED`. Default `ACTIVE`.
  - `memory_type` (string, optional): e.g. `FACT`, `PREFERENCE`, `SKILL`, `PROJECT`, `GOAL`, `EVENT`, `INSIGHT`.
  - `privacy_level` (string, optional): e.g. `PUBLIC`, `INTERNAL`, `PRIVATE`.
  - `limit` (int, default `50`): Maximum records to return.
  - `offset` (int, default `0`): Pagination offset.
- **Response `200 OK`:**
```json
{
  "total": 42,
  "limit": 50,
  "offset": 0,
  "items": [
    {
      "id": "mem_01JCA...",
      "content": "User prefers dark mode UI in code editors",
      "memory_type": "PREFERENCE",
      "status": "ACTIVE",
      "privacy_level": "PRIVATE",
      "confidence": 0.95,
      "source_type": "USER",
      "created_at": 1731320000.0,
      "metadata": {}
    }
  ]
}
```

---

### 2.2 Search Memories
- **Endpoint:** `POST /api/memory/search`
- **Request Body:**
```json
{
  "query": "coding preferences",
  "search_type": "hybrid",
  "status": ["ACTIVE"],
  "memory_types": ["PREFERENCE", "SKILL"],
  "top_k": 5
}
```
- **Response `200 OK`:**
```json
{
  "query": "coding preferences",
  "search_type": "hybrid",
  "count": 2,
  "results": [
    {
      "id": "mem_01JCA...",
      "content": "User prefers dark mode UI in code editors",
      "memory_type": "PREFERENCE",
      "combined_score": 0.892,
      "lexical_score": 0.72,
      "semantic_score": 0.94
    }
  ]
}
```

---

### 2.3 Review Inferred Memories
- **Endpoint:** `GET /api/memory/inferred`
- **Description:** Returns all assistant-generated inferences (`source_type = INFERENCE` or `memory_type = INSIGHT`) that have not been explicitly confirmed by the user.
- **Response `200 OK`:**
```json
{
  "count": 1,
  "inferred_items": [
    {
      "id": "mem_01JCB...",
      "content": "You probably enjoy dark chocolate because you like black coffee",
      "memory_type": "INSIGHT",
      "confidence": 0.55,
      "user_verified": false
    }
  ]
}
```

---

### 2.4 Update / Correct Memory Item
- **Endpoint:** `PUT /api/memory/items/{item_id}`
- **Request Body:**
```json
{
  "content": "User prefers Neovim with Lua over VS Code",
  "memory_type": "PREFERENCE",
  "importance": 8,
  "privacy_level": "PRIVATE"
}
```
- **Response `200 OK`:** Returns the updated `MemoryRecord`.

---

### 2.5 Delete Memory Item (Right-to-Erasure)
- **Endpoint:** `DELETE /api/memory/items/{item_id}`
- **Query Parameters:**
  - `permanent` (bool, default `false`): If `false`, soft-deletes the record (`status = DELETED`). If `true`, executes a hard permanent deletion cascading to FTS and embeddings.
- **Response `200 OK`:**
```json
{
  "status": "success",
  "item_id": "mem_01JCA...",
  "permanent": false,
  "message": "Memory marked as DELETED"
}
```

---

### 2.6 Inspect Provenance & Audit History
- **Endpoint:** `GET /api/memory/items/{item_id}/provenance`
- **Description:** Returns the complete lineage of a memory record, including authoring source, creation timestamp, update history, and any superseding conflict records.
- **Response `200 OK`:**
```json
{
  "item_id": "mem_01JCA...",
  "record": { ... },
  "audit_trail": [
    {
      "action": "INSERT",
      "actor": "user_turn",
      "timestamp": 1731320000.0
    },
    {
      "action": "SUPERSEDE",
      "actor": "temporal_engine",
      "timestamp": 1731325000.0,
      "conflict_id": "conf_01...",
      "superseded_by": "mem_01JCB..."
    }
  ]
}
```

---

### 2.7 Backwards-Compatible Legacy Memory Endpoint
- **Endpoint:** `GET /api/memory`
- **Description:** Preserves the legacy Phase 1 response format (`{"user_profile": ...}`) for existing frontend components.

