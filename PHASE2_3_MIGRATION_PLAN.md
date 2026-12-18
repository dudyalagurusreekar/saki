# SAKI PHASE 2.3 — CONTROLLED PRODUCTION MEMORY MIGRATION PLAN

**Date:** 2026-11-11  
**Status:** MIGRATION ARCHITECTURE STAGED & CANARY VALIDATED  
**Milestone:** Phase 2.3 Controlled Canary Integration  
**Default Production Backend:** `json` (Zero unapproved cutover)  

---

## 1. Executive Summary & Objective

The objective of Phase 2.3 is to establish a non-disruptive, fail-safe migration pathway from legacy JSON flat-file storage (`data/memory.json`) to SQLite Persistent Memory (`data/saki_memory.db`) with dense vector semantic search, while enforcing:
1. **Absolute Immutability of Source Data**: `data/memory.json` is preserved byte-for-byte with cryptographic SHA-256 pre- and post-validation.
2. **Controlled Canary Routing**: A runtime configuration switch (`SAKI_MEMORY_BACKEND=json|sqlite|canary`) defaults to `json` for production, routing only designated canary sessions to SQLite.
3. **Instant Zero-Downtime Rollback**: A single configuration setting immediately restores 100% legacy JSON operation.
4. **Resilient Fail-Safe Execution**: Any SQLite runtime error automatically falls back to legacy JSON within 2ms without interrupting live user conversation.

---

## 2. Source-to-Target Data Architecture & Schema Mapping

The legacy JSON store structures durable memories in a flat array alongside conversational turns. The table below details the strict schema transformation enforced by `MemoryMigrator`:

| Legacy JSON Attribute (`data/memory.json`) | Target SQLite Column (`memories` table) | Data Type | Transformation & Validation Rules |
| :--- | :--- | :--- | :--- |
| `id` | `id` | `TEXT PRIMARY KEY` | Preserved if valid UUID; generated if missing. |
| `content` | `content` | `TEXT NOT NULL` | Stripped and sanitized. Empty/whitespace triggers quarantine. |
| *Calculated* | `canonical_hash` | `TEXT NOT NULL` | SHA-256 of lowercase alphanumeric tokens for $O(1)$ duplicate detection. |
| `type` | `memory_type` | `TEXT NOT NULL` | Mapped to `MemoryType` Enum (`FACT`, `PREFERENCE`, `PROJECT`, `SKILL`, etc.). Default `FACT`. |
| `importance` | `importance` | `INTEGER` | Integer scale 1–10. Preserved directly. |
| `confidence` | `confidence` | `REAL` | Normalized from legacy 1–10 scale to strict unit interval $[0.0, 1.0]$. |
| `frequency` | `frequency` | `INTEGER` | Reinforcement counter. Incremented on duplicate detection. |
| `created_at` | `created_at` | `REAL` | Unix epoch timestamp. Preserved directly. |
| `last_seen` | `last_seen` | `REAL` | Unix epoch timestamp. Preserved directly. |
| *Inferred/Tag* | `privacy_level` | `TEXT NOT NULL` | Mapped to `PrivacyLevel` (`PRIVATE`, `INTERNAL`, `PUBLIC`). Default `PRIVATE`. |
| `source` | `source_type` | `TEXT NOT NULL` | Mapped to `SourceType` (`CONVERSATION`, `PROFILE`, `SYSTEM`, `INFERENCE`). |
| `metadata` | `metadata_json` | `TEXT` | Serialized JSON dictionary preserving nested project tags. |
| `status` | `status` | `TEXT NOT NULL` | Initialized to `'ACTIVE'`. |

---

## 3. Vector Embedding Pipeline

For every active memory migrated or admitted into SQLite:
1. **Model**: `saki-local-embed-384` (384-dimensional dense float32 vector).
2. **Normalization**: L2 Euclidean unit normalization ($\|\vec{v}\|_2 = 1.0$).
3. **Storage**: Stored in `memory_embeddings` with `memory_id` foreign key and `status = 'VALID'`.
4. **Idempotency**: Existing embeddings are preserved; re-indexing occurs only on content mutations.

---

## 4. Malformed Record Quarantine Policy

To prevent data corruption without silently discarding user facts:
- If a legacy record is missing `content`, contains only whitespace, or has an invalid schema:
  1. The item is omitted from the `memories` table.
  2. The raw entry is recorded in `MigrationReport.malformed_records`.
  3. A quarantined audit record is written to `memory_audit_log` with `action="MALFORMED_RECORD_QUARANTINED"`, actor `"phase2_3_migrator"`, and complete original payload.
  4. The migration proceeds without aborting.

---

## 5. Staged Migration Execution Phases

```
┌─────────────────────────────────────────────────────────────┐
│ Phase 2.3 Staged Migration Workflow                         │
└─────────────────────────────────────────────────────────────┘
                               │
            ┌──────────────────▼──────────────────┐
            │ STEP 1: Cryptographic SHA-256 Audit │
            │ Compute hash of data/memory.json    │
            └──────────────────┬──────────────────┘
                               │
            ┌──────────────────▼──────────────────┐
            │ STEP 2: Dry-Run Isolation Test      │
            │ Execute migration in scratch DB     │
            │ Verify 100% count & field match     │
            └──────────────────┬──────────────────┘
                               │
            ┌──────────────────▼──────────────────┐
            │ STEP 3: Atomic Staged Ingestion     │
            │ Ingest into data/saki_memory.db     │
            │ Embed vectors & create summaries    │
            └──────────────────┬──────────────────┘
                               │
            ┌──────────────────▼──────────────────┐
            │ STEP 4: Post-Migration Hash Audit   │
            │ Verify source JSON is UNTOUCHED     │
            └──────────────────┬──────────────────┘
                               │
            ┌──────────────────▼──────────────────┐
            │ STEP 5: Canary Controlled Routing   │
            │ SAKI_MEMORY_BACKEND=canary          │
            │ Allowlisted sessions use SQLite     │
            └─────────────────────────────────────┘
```

---

## 6. Safety & Rollback Guarantees

1. **Production Default**: `SAKI_MEMORY_BACKEND` defaults strictly to `json`.
2. **Instant Rollback**: Setting `SAKI_MEMORY_BACKEND=json` in `.env` immediately reverts all traffic to legacy JSON with zero process restart required.
3. **Hardware Non-Interference**: Blender meshes, rigs, Godot animation clips, Kokoro TTS, and Faster-Whisper operate completely decoupled from SQLite memory.

