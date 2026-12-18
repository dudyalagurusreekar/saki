# SAKI JSON BACKEND DEPENDENCY & DUAL-WRITE DECOMMISSIONING AUDIT

> **Subject:** Forensic Analysis of Legacy JSON Memory (`data/memory.json` & `memory_service.py`)  
> **Directive:** DO NOT REMOVE JSON BACKEND (Archival Rollback Protection)  
> **Target Subsystems:** Chat Routes, Memory Routes, Brain Engine, Unified Knowledge, Voice Orchestrator  
> **Date:** 2026-11-11  

---

## 1. Forensic Call Site Inventory

A comprehensive code audit identified all call sites directly importing or depending on the legacy JSON backend:

```mermaid
graph LR
    subgraph "Legacy JSON Backend"
        JSON_FILE["data/memory.json"]
        JSON_SVC["backend/services/memory_service.py"]
    end

    subgraph "Dependent Components"
        CHAT["backend/routes/chat.py"]
        MEM_ROUTE["backend/routes/memory.py"]
        SYS_ROUTE["backend/routes/system.py"]
        BRAIN["backend/services/brain_engine.py"]
        KNOW["backend/services/unified_knowledge.py"]
        VOICE["backend/services/voice_orchestrator.py"]
        CANARY["backend/services/memory/canary_service.py"]
    end

    JSON_SVC --> CHAT
    JSON_SVC --> MEM_ROUTE
    JSON_SVC --> SYS_ROUTE
    JSON_SVC --> BRAIN
    JSON_SVC --> KNOW
    JSON_SVC --> VOICE
    JSON_SVC --> CANARY
    JSON_FILE --> JSON_SVC
```

### Detailed Call Sites:
1. `backend/routes/chat.py`: Calls `load_memory()`, `update_memory()`, and `build_memory_context()`.
2. `backend/routes/memory.py`: Exposes legacy `GET /api/memory` returning `user_profile` dictionary format.
3. `backend/routes/system.py`: Inspects memory health and recent mood.
4. `backend/services/brain_engine.py`: Uses `load_memory()` to prime persona state and awareness loops.
5. `backend/services/unified_knowledge.py`: Reads `data/memory.json` for offline semantic grounding.
6. `backend/services/voice_orchestrator.py`: Reads user name and preferred voice parameters.
7. `backend/services/memory/canary_service.py`: Employs `CanaryMemoryManager` to bridge JSON and SQLite.

---

## 2. Dual-Write Behavior & Idempotency Analysis

### Does Dual-Write Exist?
- **In Pure JSON Mode (`SAKI_MEMORY_BACKEND=json`, Default):**
  - **No dual-write occurs.** Writes update only `data/memory.json`. SQLite is not touched during live turns.
- **In Canary or SQLite Mode (`canary` or `sqlite`):**
  - `CanaryMemoryManager.update_turn_memory()` performs **coordinated mirroring**:
    1. Primary write updates `data/memory.json` (preserving rollback safety).
    2. Admitted facts passing the `MemoryAdmissionPolicy` are mirrored into SQLite with local embeddings.
  - This ensures that if the system is ever reverted to JSON mode, the JSON file is guaranteed to have the complete, up-to-date conversational state.

### Migration Idempotency
- When `backend/services/memory/migrator.py` runs, it computes canonical SHA-256 hashes for every memory item in `data/memory.json`.
- Running the migration 1 time or 100 times produces identical SQLite tables without duplicating records or corrupting foreign keys.

---

## 3. Archival Rollback Safety

The legacy JSON backend serves as an **invaluable archival rollback source**:
1. **Human-Readable:** `data/memory.json` can be inspected and edited directly with standard text tools.
2. **Deterministic Baseline:** The verified baseline hash `ae8220a32785de3200090aad33f3f94fed15a3e65cad1b498d415f6bdc908799` remains protected in backup checkpoints.
3. **Fail-Safe Guarantee:** If an unexpected SQLite filesystem issue or driver incompatibility arises on a user's machine, Saki instantly falls back to JSON without loss of personality, awareness, or dialogue capability.

---

## 4. Decommissioning Requirements (Future Phase Roadmap)

Before the legacy JSON backend could be safely removed in a future phase (e.g. Phase 3.0), the following steps would be mandatory:

1. **Adapter Facade:** Refactor `backend/services/memory_service.py` into a thin facade forwarding to `SQLiteMemoryRepository`.
2. **Unified Schema Support:** Ensure that non-memory metadata in `memory.json` (such as `awareness`, `recent_mood`, `social_energy`, and `user_model`) has a dedicated table or key-value store in SQLite.
3. **Frontend API Independence:** Transition any legacy frontend components calling `GET /api/memory` to the new `GET /api/memory/items` and `POST /api/memory/search` endpoints.
4. **Automated Cutover Verification:** Execute at least 30 days of canary production telemetry with zero fallbacks before removing `data/memory.json`.

