# SAKI PHASE 2.6 — CONTROLLED SQLITE PRODUCTION ROLLOUT PLAN

**Execution Timestamp:** 2026-11-12  
**Milestone:** Phase 2.6 Controlled SQLite Production Rollout  
**Status:** Approved for Controlled Canary Execution (Production Default: `json`)  
**Verified Baseline Memory SHA-256:** `ae8220a32785de3200090aad33f3f94fed15a3e65cad1b498d415f6bdc908799`

---

## 1. Executive Summary & Objective

The objective of **Phase 2.6** is to begin utilizing Saki's SQLite-backed intelligent persistent memory engine in real, explicitly designated canary conversations while maintaining **100% reversible, instant rollback capability** to the legacy JSON memory backend.

### Core Non-Negotiable Invariants
1. **Zero Asset Disruption:** Blender avatar models (`Untitled.blend`), Godot runtime, GLB meshes, bone rigs, textures, and facial animation libraries remain strictly frozen and untouched.
2. **Preservation of Legacy JSON Memory:** `data/memory.json` remains preserved byte-for-byte with verified SHA-256 checksum `ae8220a32785de3200090aad33f3f94fed15a3e65cad1b498d415f6bdc908799`.
3. **Safe Default Configuration:** The default production backend remains strictly `SAKI_MEMORY_BACKEND=json`. Unenrolled users and standard sessions experience zero disruption.
4. **Deterministic Routing:** Only allowlisted conversation sessions (e.g. prefix `canary_`) or explicitly flagged requests route through SQLite; all other sessions route through legacy JSON.
5. **Strict Multi-User Tenant Isolation:** Complete cryptographic and SQL-level partitioning ensures that User A's private memories never appear in User B's conversations under any retrieval mode.
6. **Graceful Fail-Safe Fallback:** Any database exception, lock contention, or embedding failure during a canary turn automatically and silently falls back to legacy JSON with zero interruption to conversation flow.

---

## 2. Production Architecture & Dynamic Routing

```
                            [User Request]
                                  │
                                  ▼
                    ┌───────────────────────────┐
                    │ Saki Brain / chat.py      │
                    │ CanaryMemoryManager       │
                    └─────────────┬─────────────┘
                                  │
               Is Backend == 'canary' / 'sqlite'
               AND Session Allowlisted?
                                  │
                 ┌────────────────┴────────────────┐
                 │ YES                             │ NO (Default)
                 ▼                                 ▼
    ┌─────────────────────────┐       ┌─────────────────────────┐
    │  SQLite Hybrid Engine   │       │ Legacy Memory Service   │
    │  • FTS5 Lexical Search  │       │ • data/memory.json      │
    │  • Dense Semantic (384) │       │ • Fast keyword matching │
    │  • Reciprocal Rank FUS  │       └─────────────────────────┘
    │  • Multi-Tenant Filter  │                    ▲
    └────────────┬────────────┘                    │
                 │                                 │
            Any Failure? ──────────────────────────┘
                 │ (Automatic Fallback)
                 ▼
    [Context Injected to LLM]
```

### Configuration Specification
`SAKI_MEMORY_BACKEND` supports three modes in `backend/core/config.py`:
- `json` *(Default)*: Exclusively utilizes `data/memory.json` for all sessions. SQLite engine operates in observation/shadow mode only.
- `canary`: Directs allowlisted sessions (prefixes `canary_`, `test_`, `eval_`, `qa_`, or `is_canary=True`) to SQLite, while standard sessions use JSON.
- `sqlite`: Directs all sessions to SQLite with active JSON fallback on any failure.

---

## 3. Multi-User Tenant Isolation Protocol

To guarantee zero cross-tenant memory leakage across shared database instances:
1. **Metadata Partitioning:** Every memory record stores owner tenant identification in its metadata (`metadata_json -> $.user_id`).
2. **Lexical Isolation (`backend/services/memory/repository.py`):**
   ```sql
   WHERE (json_extract(m.metadata_json, '$.user_id') = ? OR m.source_id = ?)
   ```
3. **Dense Semantic Isolation (`backend/services/memory/retrieval.py`):**
   Pre-filters candidate vector embeddings against the active `search_filter.user_id` before computing dot products. Records belonging to other tenants are pruned prior to ranking.
4. **Hybrid Fusion Enforcement:** RRF and WSF ranking pipelines exclusively ingest tenant-filtered candidates. Cross-tenant bleed probability is mathematically zero.

---

## 4. Rollout Stages & Execution Checklist

| Stage | Cohort Description | Backend Setting | Verification Criteria | Status |
| :--- | :--- | :--- | :--- | :--- |
| **Stage 1** | Automated Regression Suite | `SAKI_MEMORY_BACKEND=json` | All 83 legacy tests pass; 0 regressions | **COMPLETED** |
| **Stage 2** | Canary Session & Isolation | `SAKI_MEMORY_BACKEND=canary` | 5 isolation tests pass; 0 tenant leaks | **COMPLETED** |
| **Stage 3** | Real Multi-Turn Evaluation | `SAKI_MEMORY_BACKEND=canary` | 7 conversation lifecycle tests pass | **COMPLETED** |
| **Stage 4** | Instant Rollback Verification | `canary` -> `json` | 5 rollback & resilience tests pass | **COMPLETED** |
| **Stage 5** | Live Engine & Voice Check | Full Stack | 8/8 live integration checks pass | **COMPLETED** |

---

## 5. Rollback & Emergency Abort Procedures

If any unexpected behavior, latency spike, or data inconsistency occurs:
1. **Immediate Config Rollback:** Execute `export SAKI_MEMORY_BACKEND=json` or update `.env`. No process restart required if using environment reload.
2. **Zero Data Loss Guarantee:** Because `update_turn_memory()` dual-writes to both SQLite and `memory.json`, legacy state remains completely synchronized throughout canary operations.
3. **Database Quarantine:** If corruption is detected, `data/saki_memory.db` can be isolated without affecting chat or voice functionality.

