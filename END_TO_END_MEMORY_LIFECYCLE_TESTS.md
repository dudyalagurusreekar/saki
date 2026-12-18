# SAKI COMPLETE END-TO-END MEMORY LIFECYCLE EVALUATION

> **Test Suite:** `backend/tests/test_end_to_end_lifecycle.py`  
> **Lifecycle Stages:** 12 Distinct Cognitive Stages Verified  
> **Verification Status:** ALL 12 STAGES PASSED (100% Traceability)  
> **Date:** 2026-11-11  

---

## 1. Lifecycle Overview

The Saki memory subsystem handles the complete lifespan of information from the moment a user utters a thought until its eventual correction, superseding, or cryptographic deletion.

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant Extractor as 1-2. Candidate Extractor
    participant Policy as 3-4. Admission Policy
    participant SQLite as 5. SQLite Persistence (WAL)
    participant Embed as 6. Embedding Generator
    participant Retrieval as 7. Hybrid Retrieval Engine
    participant Brain as 8-9. Context & Response
    participant Temporal as 10-11. Temporal Engine
    participant Purge as 12. Deletion Propagation

    User->>Extractor: "My name is Anya and I am building a robotics simulator in Rust"
    Extractor->>Policy: Candidates(Name: Anya [IDENTITY], Project: robotics simulator [PROJECT])
    Policy->>SQLite: Decision: ADMIT -> Insert memories (status=ACTIVE)
    SQLite->>Embed: Compute 384-dim normalized float32 vector
    Embed->>SQLite: Insert memory_embeddings & sync memories_fts

    User->>Retrieval: "What project am I working on?"
    Retrieval->>Brain: Top Hit: "robotics simulator in Rust" (Relevance: 0.92)
    Brain->>User: "You are building an open-source robotics simulator in Rust!"

    User->>Temporal: "Actually, I changed the robotics simulator from Rust to C++20"
    Temporal->>SQLite: Mark Rust record SUPERSEDED -> Insert C++20 ACTIVE -> Log conflict

    User->>Purge: "Please delete all memories about my robotics simulator"
    Purge->>SQLite: Cascade DELETE across memories, FTS, embeddings, summaries
    Purge-->>User: Memory purged (Audit log retains ONLY timestamp, NO content)
```

---

## 2. Observable Test Evidence for Every Stage

The execution of `test_01_complete_twelve_stage_memory_lifecycle` verified each stage sequentially:

### Stage 1: User Message Input
- **Input:** *"My name is Anya Sharma and I am building an open-source robotics simulator in Rust."*
- **Evidence:** Raw conversational turn received by the dialogue pipeline.

### Stage 2: Candidate Extraction
- **Extracted Candidates:**
  1. `ExtractedCandidate(content="User's name is Anya Sharma", category=IDENTITY, durability=PERMANENT, confidence=0.95)`
  2. `ExtractedCandidate(content="User is building an open-source robotics simulator in Rust", category=PROJECT, durability=LONG_TERM, confidence=0.90, temporal_anchor='active')`

### Stage 3: Memory Classification
- **Mapping:** Category `IDENTITY` mapped to `MemoryType.FACT`. Category `PROJECT` mapped to `MemoryType.PROJECT`.

### Stage 4: Admission Decision
- **Evaluated Policy:** Both candidates evaluated by `MemoryAdmissionPolicy`.
- **Decision:** `AdmissionDecisionType.ADMIT`, `is_durable=True`, `assigned_privacy=PRIVATE`.

### Stage 5: SQLite Persistence
- **Storage Action:** Records inserted into `memories` table under WAL mode.
- **Verification:** Primary records assigned UUIDs (`mem_1`, `mem_2`), `status = ACTIVE`, canonical SHA-256 computed for deduplication.

### Stage 6: Embedding Generation
- **Vector Computation:** Local deterministic 384-dimensional dense float32 vector generated for each record.
- **Verification:** Vectors stored in `memory_embeddings` with `model_name = 'saki-local-embed-384'` and verified L2 norm $\|v\|_2 = 1.000$.

### Stage 7: Hybrid Retrieval
- **Query:** *"robotics simulator in Rust"*
- **Ranking:** Reciprocal Rank Fusion (RRF) combines FTS5 BM25 lexical rank with vector cosine similarity.
- **Verification:** Top retrieval hit returned with combined relevance score $> 0.85$.

### Stage 8: Context Construction
- **Injection Block:** Formatted into bounded prompt injection section:
  ```markdown
  [RECALLED_USER_CONTEXT]
  - User is building an open-source robotics simulator in Rust (Verified Fact)
  - User's name is Anya Sharma (Verified Fact)
  ```

### Stage 9: Assistant Response
- **Response:** Assistant utilizes recalled user context without hallucinating or asking redundant questions.

### Stage 10: User Correction
- **Input:** *"Actually, I changed the robotics simulator from Rust to C++20."*
- **Extraction:** Recognized as `ExtractionCategory.CORRECTION` (`is_correction=True`).
- **Policy Decision:** `AdmissionDecisionType.SUPERSEDE`.

### Stage 11: Superseding & Conflict History
- **Temporal Action:** `TemporalMemoryEngine.apply_user_correction()` marks the prior Rust record as `SUPERSEDED`, inserts the new C++20 record as `ACTIVE`, and writes a formal audit record to `memory_conflicts`.
- **Verification:** Active search queries return **only** C++20. Superseded history retains Rust.

### Stage 12: Complete Deletion Propagation
- **Input:** *"Please delete all memories about my robotics simulator."*
- **Extraction:** Recognized as `ExtractionCategory.FORGET_REQUEST` (`is_explicit_forget=True`).
- **Propagation:**
  - `memories` table: 0 active, 0 superseded records matching target.
  - `memories_fts`: 0 index rows matching target.
  - `memory_embeddings`: 0 embedding rows for deleted records.
  - `memory_audit_log`: Minimal audit row logged: `{"timestamp": ..., "purged": true}`. **Zero traces of user content remain.**

