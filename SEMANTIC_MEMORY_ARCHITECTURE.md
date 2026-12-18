# SAKI PHASE 2.2 — SEMANTIC MEMORY ENGINE ARCHITECTURE

**Status**: Shadow Mode Only (Decoupled from Live Output)  
**Schema Version**: 2  
**Target Database**: `data/saki_memory.db`  
**Embedding Dimension**: 384 / 768 (Float32, L2-Normalized)  
**Retrieval Modes**: Lexical (FTS5 BM25), Dense Semantic (Cosine Similarity), Hybrid (RRF & WSF)

---

## 1. System Overview & Core Objectives

Phase 2.2 builds the semantic and hybrid memory retrieval subsystem on top of the Phase 2.1 SQLite foundation. It introduces dense vector embeddings, cosine similarity calculation, Reciprocal Rank Fusion (RRF), Weighted Score Fusion (WSF), and an isolated **shadow-mode evaluator** that benchmarks SQLite retrieval alongside legacy JSON retrieval without altering Saki's live conversational output.

### Architectural Invariants:
1. **Shadow Mode Only**: Saki's production conversational turns (`/api/chat`, `UnifiedBrainEngine`) continue to draw prompts and context from `data/memory.json` via `backend/services/memory_service.py`. SQLite retrieval runs strictly in shadow mode for telemetry, benchmarking, and latency evaluation.
2. **Local-First & Privacy Isolation**: Embeddings are generated exclusively locally (`DeterministicLocalEmbeddingProvider` / local Ollama). Embeddings are never sent to external cloud APIs, and `cloud_safe_only=True` strictly excludes private memories from any cloud-facing queries.
3. **Float32 Vector Durability**: Vectors are stored as raw 32-bit floating point binary blobs in SQLite, validated for finite values (no NaN/Inf), and L2-normalized so that inner product directly computes cosine similarity: $\cos(\mathbf{q}, \mathbf{m}) = \mathbf{q}_{\text{norm}} \cdot \mathbf{m}_{\text{norm}}$.
4. **Versioned Evolution**: The database was migrated from Schema Version 1 to Version 2 via incremental transactional DDL.

---

## 2. Subsystem Architecture

```mermaid
flowchart TD
    UserQuery[User Query / Input Turn] --> Engine[MemoryRetrievalEngine]
    
    subgraph Parallel Retrieval Modes
        Engine --> Lexical[Mode A: FTS5 Lexical Search]
        Engine --> Semantic[Mode B: Dense Semantic Search]
    end
    
    Lexical --> |FTS5 Match + BM25| LexCandidates[Lexical Ranked Candidates]
    Semantic --> |Local Embedding + Cosine Dot Product| SemCandidates[Semantic Ranked Candidates]
    
    LexCandidates --> Fusion[Hybrid Fusion Engine]
    SemCandidates --> Fusion
    
    subgraph Fusion Algorithms
        Fusion --> RRF[Reciprocal Rank Fusion RRF]
        Fusion --> WSF[Weighted Score Fusion WSF]
    end
    
    RRF --> Modifiers[Importance Multiplier + Recency Decay]
    WSF --> Modifiers
    Modifiers --> RankFilter[Noise Filter & Ranker]
    RankFilter --> FinalResults[Standardized RetrievalResultItems]
    
    subgraph Production Decoupling
        UserQuery --> ProdJSON[Existing JSON Memory Service]
        ProdJSON --> ProdResponse[Saki Production LLM Response]
        FinalResults -.-> ShadowEvaluator[Shadow Memory Evaluator]
        ProdJSON -.-> ShadowEvaluator
        ShadowEvaluator -.-> TelemetryLog[Privacy-Safe Comparison Telemetry]
    end
```

---

## 3. Storage Schema Evolution (Schema Version 2)

The database schema was upgraded via versioned migration from Version 1 to Version 2:

```sql
-- Schema Version 2 Migration
ALTER TABLE memory_embeddings ADD COLUMN status TEXT NOT NULL DEFAULT 'VALID';
CREATE INDEX IF NOT EXISTS idx_embeddings_status ON memory_embeddings(status);
```

### Complete `memory_embeddings` Table Definition:
```sql
CREATE TABLE IF NOT EXISTS memory_embeddings (
    memory_id TEXT PRIMARY KEY,
    embedding BLOB NOT NULL,
    dimensions INTEGER NOT NULL,
    model_name TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'VALID',
    created_at REAL NOT NULL,
    FOREIGN KEY(memory_id) REFERENCES memories(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_embeddings_model ON memory_embeddings(model_name);
CREATE INDEX IF NOT EXISTS idx_embeddings_status ON memory_embeddings(status);
```

#### Vector Serialization Format:
- **Type**: IEEE 754 32-bit floating point (`float32`).
- **Binary Size**: $\text{dimensions} \times 4$ bytes ($384 \times 4 = 1536$ bytes for 384-dim; $768 \times 4 = 3072$ bytes for 768-dim).
- **Integrity Constraints**: Verified during deserialization via byte-length checks and `np.all(np.isfinite(vec))`.
- **Synchronization**: Database foreign key constraints enforce `ON DELETE CASCADE`: deleting a record from `memories` immediately purges its vector representation.

---

## 4. Mathematics of Hybrid Retrieval

### 4.1 Dense Cosine Similarity
Both query vector $\mathbf{q}$ and stored memory vector $\mathbf{m}$ are unit-normalized ($L_2 = 1.0$):
$$\|\mathbf{q}\|_2 = 1.0, \quad \|\mathbf{m}\|_2 = 1.0$$
The cosine similarity simplifies to the vector dot product:
$$\cos(\mathbf{q}, \mathbf{m}) = \sum_{i=1}^{D} q_i \cdot m_i \in [-1.0, 1.0]$$
The normalized semantic relevance score is bounded to $[0.0, 1.0]$:
$$S_{\text{sem}} = \max(0.0, \cos(\mathbf{q}, \mathbf{m}))$$

### 4.2 Normalized Lexical BM25 Score
SQLite FTS5 `bm25(memories_fts)` returns a negative value $x \le 0$ (more negative indicates higher relevance):
$$S_{\text{lex}} = \frac{1.0}{1.0 + \max(0.0, -x)} \in (0.0, 1.0]$$

### 4.3 Recency Decay & Importance Multipliers
- **Recency Decay**: Given time elapsed $\Delta t = \text{now} - \text{last\_seen}$ (seconds) and half-life $\tau$ (default 30 days):
  $$S_{\text{rec}} = \exp\left(-\frac{\Delta t \cdot \ln 2}{\tau}\right) \in (0.0, 1.0]$$
- **Importance Scaling**: Given integer importance $I \in [1, 10]$:
  $$S_{\text{imp}} = \frac{I}{10.0} \in [0.1, 1.0]$$

### 4.4 Reciprocal Rank Fusion (RRF)
RRF combines ordinal rankings from lexical search ($r_{\text{lex}}$) and semantic search ($r_{\text{sem}}$):
$$RRF(d) = \frac{w_{\text{lex}}}{k + r_{\text{lex}}(d)} + \frac{w_{\text{sem}}}{k + r_{\text{sem}}(d)}$$
where $k = 60$ (Cormack constant), $w_{\text{lex}} = 0.45$, $w_{\text{sem}} = 0.55$.  
To prevent rank collapse, $RRF$ is normalized against the theoretical single-source maximum and gently scaled by importance and recency:
$$\text{Score}_{\text{RRF}}(d) = \frac{RRF(d)}{RRF_{\text{max}}} \times \left(1.0 + w_{\text{imp}} \cdot (S_{\text{imp}} - 0.5)\right) \times \left(1.0 + w_{\text{rec}} \cdot (S_{\text{rec}} - 0.5)\right)$$

### 4.5 Weighted Score Fusion (WSF)
Linear weighted combination of normalized scores:
$$\text{Score}_{\text{WSF}}(d) = \frac{w_{\text{lex}} \cdot S_{\text{lex}} + w_{\text{sem}} \cdot S_{\text{sem}} + w_{\text{imp}} \cdot S_{\text{imp}} + w_{\text{rec}} \cdot S_{\text{rec}}}{w_{\text{lex}} + w_{\text{sem}} + w_{\text{imp}} + w_{\text{rec}}}$$

---

## 5. Shadow-Mode Decoupling Specification

```
UnifiedBrainEngine.execute_turn()
  │
  ├── 1. Build Production Context from JSON (ACTIVE)
  │      memory_context = build_smart_memory_context(...) ──> Injected into Prompt
  │
  └── 2. Shadow-Mode Evaluation (ISOLATED)
         shadow_evaluator.evaluate_turn(query, raw_json_memories)
           ├── Execute SQLite Hybrid Search in parallel
           ├── Compute ID Overlap & Jaccard Similarity
           ├── Measure Sub-millisecond Execution Latencies
           └── Log Privacy-Masked Telemetry (Zero Production Mutations)
```

1. **Failure Tolerance**: The shadow evaluator runs inside a guarded `try/except` block. Any SQLite exception or timeout is swallowed safely and does not impact turn processing.
2. **Privacy Sanitization**: User query text is stripped and masked (`[2 chars]... [N words]`) in shadow logs to prevent PII retention.
3. **Immutability Guarantee**: Zero modifications are made to `data/memory.json` during shadow evaluations.

