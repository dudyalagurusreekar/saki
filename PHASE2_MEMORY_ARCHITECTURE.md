# SAKI AI — PHASE 2: INTELLIGENT PERSISTENT MEMORY ARCHITECTURE & IMPLEMENTATION DESIGN

## Executive Summary

Phase 2 replaces the legacy single-file JSON memory store (`data/memory.json`) with an enterprise-grade, hybrid-retrieval persistent memory engine backed by SQLite. The new engine combines:
1. **Full-Text Search (FTS5)** for lexical precision and exact keyword/phrase matching.
2. **Dense Vector Embeddings** for semantic, cross-lingual, and conceptual recall.
3. **Structured User Facts & Temporal Graphs** with confidence scoring, frequency decay, and provenance tracking.
4. **Automated Contradiction & Duplicate Detection** to prevent conflicting beliefs and memory bloat.
5. **Strict Local-First Privacy Protection** ensuring sensitive user memories are never transmitted to external cloud providers without explicit policy authorization.

In accordance with strict safety requirements:
- **Blender models, 3D character assets, rigs, and the 18-action Godot animation library remain completely frozen at `SAKI_RESTORED_KNOWN_GOOD`.**
- **Existing `data/memory.json` remains completely untouched** until multi-stage backup, reconciliation, and rollback recovery have been verified.

---

## 1. System Architecture

```mermaid
flowchart TD
    UserQuery([User Input / Audio STT]) --> QueryNormalizer["Query Normalizer & Intent Classifier"]
    
    subgraph Phase2_Memory_Subsystem ["Saki Hybrid Memory Subsystem (SQLite + FTS5 + Vectors)"]
        QueryNormalizer --> MemoryCoordinator["SakiMemoryCoordinator"]
        
        subgraph Hybrid_Retrieval_Engine ["Hybrid Retrieval Engine"]
            MemoryCoordinator --> FTS5Search["1. SQLite FTS5 (Lexical BM25)"]
            MemoryCoordinator --> VectorSearch["2. Local Vector Similarity (Cosine)"]
            MemoryCoordinator --> GraphFilter["3. Structured Fact & Temporal Filter"]
        end
        
        FTS5Search --> ScoreMerger["Reciprocal Rank Fusion (RRF) & Rescoring"]
        VectorSearch --> ScoreMerger
        GraphFilter --> ScoreMerger
        
        ScoreMerger --> PrivacyGate{"Cloud Privacy Gate"}
        PrivacyGate -- Allowed / Local --> SanitizedContext["Bounded Memory Context Block"]
        PrivacyGate -- Blocked Sensitive --> RedactedContext["Sanitized Context Block"]
    end

    subgraph Memory_Lifecycle_Pipeline ["Memory Ingestion & Maintenance Pipeline"]
        TurnResponse([Turn Output Text]) --> AdmissionGate["Memory Admission Evaluator"]
        AdmissionGate --> ContradictionDetector{"Contradiction & Duplicate Detector"}
        ContradictionDetector -- Duplicate --> FrequencyBoost["Increment Frequency & Recency"]
        ContradictionDetector -- Contradiction --> ConflictResolver["Conflict Resolution & Historical Superseding"]
        ContradictionDetector -- Novel Fact --> Embedder["Local Embedding Generator (Ollama / CPU)"]
        
        FrequencyBoost --> SQLiteDB[("SQLite Storage (saki_memory.db)")]
        ConflictResolver --> SQLiteDB
        Embedder --> SQLiteDB
    end

    SanitizedContext --> LLMProviderMgr["LLM Provider Manager (Ollama / Gemini)"]
```

---

## 2. Environment Compatibility & Dependency Evaluation

Prior to selecting dependencies, empirical compatibility probes were executed in Saki's Windows Python 3.12 environment (`venv`):

| Technology / Library | Status in Workstation | Compatibility & Evaluation | Recommendation |
| :--- | :---: | :--- | :--- |
| **SQLite Standard Library** | **v3.49.1 Available** | Built into Python 3.12. ACID compliant, supports multi-threaded connections with WAL mode. | **Primary Storage Engine** |
| **SQLite FTS5** | **Fully Operational** | Built into standard `sqlite3.dll` on Windows. Verified compiling virtual tables with BM25 ranking. | **Primary Lexical Search** |
| **NumPy** | **v2.5.2 Installed** | Highly optimized vector dot products and cosine similarity across thousands of embeddings in <1ms. | **In-Memory & Array Math** |
| **PyTorch (CPU)** | **v2.13.0 Installed** | Installed for Kokoro TTS and Faster-Whisper. Can run local embedding models on CPU without new packages. | **Fallback Embedding Runner** |
| **`sqlite-vec`** | **Available on PyPI** | Official Windows x64 wheel `sqlite_vec-0.1.9-py3-none-win_amd64.whl` exists. | **Optional Vector Index** |
| **Local Ollama Embeddings** | **Supported** | `/api/embeddings` or `/api/embed` using `nomic-embed-text` (768d) or `all-minilm` (384d). Zero cloud leakage. | **Default Embedding Provider** |

### Selected Architecture Strategy:
To maintain zero external runtime baggage and absolute stability on Windows:
1. **Database**: Standard Python `sqlite3` in WAL (Write-Ahead Logging) mode (`data/saki_memory.db`).
2. **Lexical Index**: Native `fts5` virtual table with BM25 scoring and Porter/Unicode61 tokenizers.
3. **Vector Index**: Store dense float embeddings as BLOBs (`numpy.ndarray.tobytes()`). Dense retrieval executed via vectorized NumPy cosine similarity, or `sqlite-vec` where loaded.
4. **Embeddings**: Local Ollama embedding endpoint (`nomic-embed-text` / `bge-small`) with zero external cloud transmission.

---

## 3. Database Schema Design (`saki_memory.db`)

### 3.1 Table `memories` (Canonical Memory Store)
```sql
CREATE TABLE IF NOT EXISTS memories (
    id TEXT PRIMARY KEY,
    memory_type TEXT NOT NULL,         -- PREFERENCE, FACT, PROJECT, GOAL, SKILL, PATTERN, DECISION, INSIGHT
    content TEXT NOT NULL,             -- Normalized human-readable statement
    canonical_hash TEXT NOT NULL,      -- Hash of normalized text for instant duplicate detection
    importance INTEGER NOT NULL,       -- 1 to 10
    confidence REAL NOT NULL,          -- 0.0 to 1.0 (source reliability * certainty)
    frequency INTEGER DEFAULT 1,       -- Occurrence count
    created_at REAL NOT NULL,          -- Epoch timestamp
    last_seen REAL NOT NULL,           -- Epoch timestamp
    status TEXT DEFAULT 'ACTIVE',      -- ACTIVE, SUPERSEDED, FORGOTTEN, CONFLICTED
    privacy_level TEXT DEFAULT 'PRIVATE', -- PRIVATE (Local only), INTERNAL, PUBLIC
    source_type TEXT NOT NULL,         -- USER, CONVERSATION, LOCAL_DOC, WEB
    source_id TEXT,                    -- Turn ID or document reference
    metadata_json TEXT DEFAULT '{}'    -- Structured attributes (e.g. project name, entities)
);

CREATE INDEX IF NOT EXISTS idx_memories_type ON memories(memory_type);
CREATE INDEX IF NOT EXISTS idx_memories_status ON memories(status);
CREATE INDEX IF NOT EXISTS idx_memories_hash ON memories(canonical_hash);
CREATE INDEX IF NOT EXISTS idx_memories_last_seen ON memories(last_seen);
```

### 3.2 Table `memory_embeddings` (Dense Vector Store)
```sql
CREATE TABLE IF NOT EXISTS memory_embeddings (
    memory_id TEXT PRIMARY KEY,
    embedding BLOB NOT NULL,           -- Packed float32 array
    dimensions INTEGER NOT NULL,       -- e.g. 768 or 384
    model_name TEXT NOT NULL,          -- e.g. "nomic-embed-text"
    created_at REAL NOT NULL,
    FOREIGN KEY(memory_id) REFERENCES memories(id) ON DELETE CASCADE
);
```

### 3.3 Virtual Table `memories_fts` (Full-Text Search)
```sql
CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(
    memory_id UNINDEXED,
    content,
    tokenize = 'unicode61 remove_diacritics 2'
);
```

### 3.4 Table `conversation_summaries` (Episodic Rolling Summary)
```sql
CREATE TABLE IF NOT EXISTS conversation_summaries (
    id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL,
    start_turn_id TEXT NOT NULL,
    end_turn_id TEXT NOT NULL,
    summary_text TEXT NOT NULL,
    key_topics TEXT NOT NULL,          -- Comma-separated or JSON array
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_summaries_conv ON conversation_summaries(conversation_id);
```

### 3.5 Table `memory_conflicts` (Provenance & Audit Ledger)
```sql
CREATE TABLE IF NOT EXISTS memory_conflicts (
    id TEXT PRIMARY KEY,
    existing_memory_id TEXT NOT NULL,
    conflicting_content TEXT NOT NULL,
    detected_at REAL NOT NULL,
    resolution_status TEXT DEFAULT 'PENDING', -- PENDING, RESOLVED_SUPERSEDED, REJECTED
    resolution_notes TEXT,
    FOREIGN KEY(existing_memory_id) REFERENCES memories(id)
);
```

---

## 4. Key Subsystem Designs

### 4.1 Structured User Facts & Entity Extraction
When the user states facts (e.g., *"My daughter's name is Ananya"* or *"I am migrating from PostgreSQL to SQLite"*):
1. **Rule-Based Extraction**: High-precision regex pattern matchers for common persona declarations (`my [relation] is [value]`, `i prefer [value]`, `i am building [value]`).
2. **Specialist Parsing**: Structured slots populated:
   - `entity_type`: `PERSON`, `TECHNOLOGY`, `PREFERENCE`, `PROJECT`.
   - `subject`: `user`.
   - `predicate`: `has_daughter`, `uses_db`, `prefers_language`.
   - `object`: `Ananya`, `SQLite`, `Python`.
3. **Canonical Hash**: Computed over `subject:predicate:object` to guarantee O(1) deduplication.

### 4.2 Semantic Embedding & Hybrid Reranking
When retrieving memories for an incoming turn query:
1. **Stage 1 — Lexical Retrieval (FTS5)**:
   - Evaluates BM25 relevance score over `memories_fts`:
     $$S_{\text{FTS}} = \text{rank}(query)$$
2. **Stage 2 — Semantic Vector Retrieval**:
   - Computes cosine similarity between query embedding and memory embeddings:
     $$S_{\text{Vector}} = \frac{v_{\text{query}} \cdot v_{\text{memory}}}{\|v_{\text{query}}\| \|v_{\text{memory}}\|}$$
3. **Stage 3 — Hybrid Reciprocal Rank Fusion (RRF) & Rescoring**:
   - Final composite score balances semantics, exact terms, importance, frequency, and recency:
     $$S_{\text{Final}} = 0.40 \cdot S_{\text{Vector}} + 0.30 \cdot S_{\text{FTS}} + 0.15 \cdot \frac{\text{Importance}}{10} + 0.10 \cdot \text{Recency} + 0.05 \cdot \log(1 + \text{Frequency})$$

### 4.3 Duplicate & Contradictory Memory Detection
- **Duplicate Detection**: If a new candidate has a cosine similarity $> 0.95$ and overlapping entity predicates with an existing memory, the existing record is updated:
  - `frequency` incremented by 1.
  - `last_seen` refreshed to current timestamp.
  - `confidence` boosted asymptotically ($c_{\text{new}} = c + (1 - c) \cdot 0.1$).
- **Contradiction Detection**:
  - Example: Existing memory = *"User's favorite color is green"*; new statement = *"My favorite color is deep saffron"*.
  - Subject and predicate match (`user:favorite_color`), but object conflicts (`green` vs `deep saffron`).
  - Old memory status transitions to `SUPERSEDED` with timestamp and pointer to the new memory ID.
  - A record is entered into `memory_conflicts` for full auditability.

### 4.4 Memory Correction & Deletion API
Saki supports explicit user instructions to forget or alter memories:
- *"Forget my project name"* / *"Delete all memories about Project X"*:
  - Evaluates matching records.
  - Marks status as `FORGOTTEN` or executes hard delete per user policy.
  - Removes from FTS5 index and vector tables.
- *"Actually, my name is spelt Gurunath, not Guru"*:
  - Automatically locates superseded record and executes in-place correction with audit log.

### 4.5 Privacy-Aware Retention Boundaries
- Every memory carries a `privacy_level`: `PRIVATE` (default), `INTERNAL`, `PUBLIC`.
- In `PRIVACY_MODE = HIGH` or `LOCAL_ONLY_MODE = True`:
  - Zero memory context is ever serialized into cloud payloads (e.g., Gemini fallback).
- When cloud fallback is permitted:
  - Only non-private, task-relevant memories are transmitted.
  - Sensitive personal identifiers (`name`, `email`, `credentials`, `financials`) are scrubbed before cloud transmission.

---

## 5. Migration Safety Plan (Zero Data Loss)

Existing records in `data/memory.json` will be migrated to `saki_memory.db` following a verified 6-gate safety protocol:

```mermaid
flowchart TD
    Start([Start Migration]) --> Gate1["Gate 1: Pre-Migration Snapshot (memory_backup_<timestamp>.json)"]
    Gate1 --> Gate2["Gate 2: Parse & Schema Validation of Every Record"]
    Gate2 --> Gate3["Gate 3: Atomic SQLite Transaction Insertion"]
    Gate3 --> Gate4["Gate 4: Count & Checksum Reconciliation (Source vs DB)"]
    Gate4 --> Gate5["Gate 5: Spot-Check Sample Records (Byte & Field Fidelity)"]
    Gate5 --> Gate6["Gate 6: Dry-Run Query & Recovery Test"]
    Gate6 -- All Passed --> Complete([Migration Approved & Active])
    Gate6 -- Any Failure --> Abort["Automatic Rollback: Restore memory.json, Drop DB"]
```

### Safety Guarantees:
1. `data/memory.json` is never overwritten, truncated, or removed during migration.
2. If any validation check fails at any gate, the entire SQLite transaction rolls back.
3. Both JSON and SQLite backends can run side-by-side in shadow mode before deprecating JSON.

---

## 6. Evaluation Test Suite Design (11 Verification Areas)

The Phase 2 automated test suite (`backend/tests/test_persistent_memory.py`) will evaluate:

1. **Exact Lexical Retrieval**: Query matches specific rare keywords via FTS5 index.
2. **Semantic Similarity Retrieval**: Query matches conceptually without sharing exact tokens.
3. **Historical Project Recall**: Retrieve multi-turn context and goals for a specific named project.
4. **Preference Recall**: System retrieves user preferences and adjusts persona accordingly.
5. **Contradictory Fact Resolution**: Verifies that new facts supersede older contradictory facts.
6. **Duplicate Deduplication**: Verifies repeated statements boost frequency without duplicate rows.
7. **Irrelevant Noise Rejection**: Low-scoring and unrelated facts are excluded from prompt context.
8. **Explicit Memory Correction**: User correction correctly rewrites existing belief.
9. **Explicit Memory Deletion**: User forget command purges target record across FTS and tables.
10. **Restart Persistence**: Data written in Session 1 is loaded identically in Session 2 after restart.
11. **Privacy Boundary Enforcement**: Confirms private memory records are blocked from external cloud calls.

---

## 7. Implementation Roadmap

- **Milestone 2.1**: Database schema creation, SQLite connection manager with WAL mode, FTS5 virtual table initialization.
- **Milestone 2.2**: Local embedding pipeline adapter with NumPy cosine similarity engine.
- **Milestone 2.3**: Migration script executing the 6-gate safety verification on `data/memory.json`.
- **Milestone 2.4**: Memory Admission integration (contradiction and duplicate detection).
- **Milestone 2.5**: Memory retrieval integration in `brain_engine.py` with hybrid reranking and privacy filters.
- **Milestone 2.6**: Automated test execution across all 11 test categories.

