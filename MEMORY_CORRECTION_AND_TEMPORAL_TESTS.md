# SAKI MEMORY CORRECTION & TEMPORAL LIFECYCLE EVALUATION

> **Module:** `backend/services/memory/temporal.py`  
> **Test Suite:** `backend/tests/test_memory_intelligence.py`  
> **Status:** ALL TESTS VERIFIED & PASSING  
> **Date:** 2026-11-11  

---

## 1. Objective

This document evaluates the behavior of the Saki Memory Engine during temporal state changes and explicit user corrections.

Traditional chat assistants suffer from:
1. **Silent Overwrite:** Updating a user's location or job destroys previous records, erasing conversational history.
2. **Contradiction Halting:** Retaining contradictory statements causes hallucinations during LLM generation.
3. **Static Stagnation:** Ongoing tasks remain marked "active" forever even after the user announces their completion.

The Saki Temporal Engine solves this via **Immutable Audit History with Non-Destructive State Transitions**.

---

## 2. Test Scenarios & Evidence

### Test Scenario A: Project Lifecycle State Transition (`test_05`)
- **Initial State:** User states: *"I am building Saki, a local-first companion"*.
  - `MemoryRecord` created with `memory_type = PROJECT`, `status = ACTIVE`, and `metadata = {"project": "Saki", "state": "ACTIVE"}`.
  - Active lexical and semantic queries for "Saki" return 1 active record describing the active build.
- **Transition Event:** Later turn: *"I completed project Saki Phase 2.3 canary evaluation"*.
  - Temporal engine detects state transition trigger for project "Saki".
  - Existing record is transitioned to `status = SUPERSEDED`.
  - New record is created: *"User completed project Saki Phase 2.3 canary evaluation"* with `status = ACTIVE` and `metadata = {"project": "Saki", "state": "COMPLETED"}`.
- **Verification:**
  - Active search returns **only** the completed state.
  - Historical query retains the old record intact (`status = SUPERSEDED`).
  - No database records were destroyed.

### Test Scenario B: User Correction & Conflict Logging (`test_06`)
- **Initial State:** User states: *"I live in Mumbai"*.
  - Persisted in SQLite with `id = rec_1`, `status = ACTIVE`.
- **Correction Event:** User states: *"User relocated and now resides in Bangalore"*, correcting the topic "Mumbai".
  - Temporal engine calls `temporal.apply_user_correction()`.
  - Record `rec_1` status changes from `ACTIVE` to `SUPERSEDED`.
  - New record `rec_2` created with content *"User relocated and now resides in Bangalore"*, status `ACTIVE`.
  - Row added to `memory_conflicts` table:
    - `existing_memory_id = rec_1.id`
    - `new_memory_id = rec_2.id`
    - `conflict_type = FACTUAL_CONTRADICTION`
    - `resolution_status = RESOLVED_SUPERSEDED`
    - `resolution_reason = "User explicit correction superseded prior record."`
- **Verification:**
  - Lexical query `Bangalore OR Mumbai` with `status = ACTIVE` returns exactly 1 record ("Bangalore").
  - Querying `memory_conflicts` confirms the audit log entry is preserved.

### Test Scenario C: Assistant Inference Gating (`test_07`)
- **Hypothesis:** Assistant generates an inference: *"You probably enjoy dark chocolate because you like black coffee"*.
  - Source classified as `SourceType.INFERENCE`.
  - Extracted candidate assigned `confidence = 0.55`.
  - Policy evaluates candidate: since confidence is below factual threshold (`0.70`), it is admitted **only** as `MemoryType.INSIGHT` with metadata `{"inferred": true}`.
  - Inferences do not pollute verified core `MemoryType.FACT` records.

---

## 3. Summary of Temporal Guarantees

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant Extractor as StructuredMemoryExtractor
    participant Policy as MemoryAdmissionPolicy
    participant Temporal as TemporalMemoryEngine
    participant Repo as SQLiteMemoryRepository
    participant DB as SQLite (WAL)

    User->>Extractor: "Correction: I moved to Bangalore"
    Extractor->>Policy: Candidate(category=CORRECTION, is_correction=True)
    Policy-->>Temporal: AdmissionDecision(SUPERSEDE)
    Temporal->>Repo: search_lexical("Mumbai", status=[ACTIVE])
    Repo-->>Temporal: [Record_Old(id=rec_1)]
    Temporal->>Repo: supersede_memory(old_id=rec_1, new_record=Record_New(rec_2))
    Repo->>DB: UPDATE memories SET status='SUPERSEDED' WHERE id=rec_1
    Repo->>DB: INSERT INTO memories (rec_2, status='ACTIVE')
    Repo->>DB: INSERT INTO memory_conflicts (rec_1, rec_2, 'RESOLVED_SUPERSEDED')
    Repo-->>User: Correction Applied (Full Audit Log Preserved)
```

