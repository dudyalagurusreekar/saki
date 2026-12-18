# SAKI PHASE 2.4 — MEMORY INTELLIGENCE & ADMISSION ARCHITECTURE

> **Status:** APPROVED EXPERIMENTAL / SHADOW MODE  
> **Production Memory Backend:** `json` (Strictly Preserved Baseline)  
> **Milestone:** Phase 2.4 - Memory Intelligence, Admission Policy, and Temporal Engine  
> **Timestamp:** 2026-11-11  

---

## 1. Executive Summary

Phase 2.4 introduces the **Memory Intelligence Subsystem** for Saki. Previous phases established the transactional SQLite foundation (Phase 2.1), semantic hybrid retrieval (Phase 2.2), and dual-backend canary routing (Phase 2.3). Phase 2.4 elevates memory from raw key-value storage into an intelligent, schema-validated cognitive layer capable of:
1. **Taxonomic Candidate Extraction:** Identifying durable user facts, preferences, skills, projects, goals, and events while filtering out ephemeral noise.
2. **Deterministic Admission Policy:** Enforcing zero false admissions of temporary conversational statements and strictly gating sensitive credentials.
3. **Temporal State Modeling:** Tracking project lifecycles (e.g., active vs. completed) and explicit user corrections without destructive overwriting.
4. **Transparent User Governance:** Providing REST APIs for reviewing, searching, editing, deleting, and auditing the complete provenance of memories.

All changes adhere to the non-destructive canary paradigm: `SAKI_MEMORY_BACKEND=json` remains the production default, and `data/memory.json` remains byte-for-byte identical to baseline.

---

## 2. Architectural Blueprint

```mermaid
flowchart TD
    A["User / Assistant Turn Input"] --> B["StructuredMemoryExtractor"]
    
    subgraph "Extraction & Parsing"
        B --> C{"Origin Check"}
        C -->|"Assistant Origin"| D["Flag Source: INFERENCE<br/>Confidence: 0.55"]
        C -->|"User Origin"| E["Taxonomic Pattern & Regex Engine"]
        E --> F["Extract Categories:<br/>IDENTITY, PREFERENCE, SKILL,<br/>PROJECT, EVENT, GOAL, TEMPORARY,<br/>SENSITIVE, CORRECTION, FORGET"]
    end
    
    subgraph "Admission Policy Subsystem"
        D --> G["MemoryAdmissionPolicy"]
        F --> G
        G --> H{"Rule Evaluation"}
        H -->|"Rule 1: FORGET_REQUEST"| I["Decision: DELETE"]
        H -->|"Rule 2: SENSITIVE"| J["Decision: REQUIRE_CONFIRMATION"]
        H -->|"Rule 3: CORRECTION"| K["Decision: SUPERSEDE"]
        H -->|"Rule 4: TEMPORARY / EPHEMERAL"| L["Decision: REJECT"]
        H -->|"Rule 5: INFERENCE (< 0.70)"| M["Decision: ADMIT (Type: INSIGHT, Unverified)"]
        H -->|"Rule 6: Durable User Fact"| N["Decision: ADMIT (Type: FACT/PREF/SKILL/...)"]
    end
    
    subgraph "Persistence & Temporal Engine"
        I --> O["Purge / Soft Delete"]
        K --> P["TemporalMemoryEngine<br/>Supersede Old Record<br/>Log Conflict Audit"]
        N --> Q["SQLiteMemoryRepository<br/>Insert MemoryRecord & Index"]
        M --> Q
    end
    
    subgraph "Transparency REST APIs"
        Q --> R["GET /api/memory/items"]
        Q --> S["POST /api/memory/search"]
        Q --> T["GET /api/memory/inferred"]
        P --> U["GET /api/memory/items/{id}/provenance"]
    end
```

---

## 3. Core Subsystems

### 3.1 Structured Memory Extractor (`backend/services/memory/extraction.py`)
- **Extraction Schema (`ExtractedCandidate`):**
  - `content`: Extracted normalized fact text.
  - `category`: `IDENTITY`, `PREFERENCE`, `SKILL`, `PROJECT`, `EVENT`, `GOAL`, `TEMPORARY`, `SENSITIVE`, `CORRECTION`, `FORGET_REQUEST`.
  - `durability`: `EPHEMERAL`, `SHORT_TERM`, `LONG_TERM`, `PERMANENT`.
  - `confidence`: Calibrated float score (`0.0` - `1.0`).
  - `privacy_level`: `PUBLIC`, `INTERNAL`, `PRIVATE`, `CONFIDENTIAL`.
  - `source_type`: `USER`, `INFERENCE`, `SYSTEM`, `IMPORT`.
  - `temporal_anchor`: Lifecycle state tag (`active`, `completed`, `paused`).
  - `is_explicit_remember`, `is_explicit_forget`, `is_correction`.
- **Discourse Marker Handling:** Preambles like *"As I mentioned before,"*, *"Like we talked about earlier,"*, and *"Going back to my previous point about"* are normalized before taxonomic classification.

### 3.2 Admission Policy Engine (`backend/services/memory/admission.py`)
- **Strict Precedence Evaluation:**
  1. **Explicit Forget Requests:** Immediate trigger for memory purge (`DELETE`).
  2. **Sensitive Credentials:** Any passwords, PINs, API keys, SSNs, credit cards, or private medical details require explicit user confirmation (`REQUIRE_CONFIRMATION`).
  3. **Corrections:** Direct user corrections trigger superseding of historical records (`SUPERSEDE`).
  4. **Ephemeral Rejection:** Momentary actions ("I'm eating soup", "hold on a minute", "it's raining outside") are rejected from durable memory (`REJECT`).
  5. **Inference Gating:** Low-confidence inferences (< 0.50) are rejected; medium-confidence inferences (0.50 - 0.70) are admitted exclusively as unverified `INSIGHT` records.
  6. **Durable Facts:** Admitted to durable storage with appropriate `MemoryType`.

### 3.3 Temporal & Contradiction Engine (`backend/services/memory/temporal.py`)
- **Non-Destructive Superseding:** Historical records are never silently erased or overwritten. When a fact changes (e.g., location changes from Mumbai to Bangalore), the existing record status transitions from `ACTIVE` to `SUPERSEDED`, and a linked entry is logged in `memory_conflicts`.
- **Project Lifecycle Transitions:** State changes from `ACTIVE` to `COMPLETED` or `PAUSED` transition the metadata and active search indexes cleanly.

### 3.4 Transparency REST API (`backend/routes/memory.py`)
- **User Control Endpoints:**
  - `GET /api/memory/items`: Paginated search and status inspection.
  - `POST /api/memory/search`: Combined lexical and semantic querying.
  - `GET /api/memory/inferred`: Audit list of assistant hypotheses.
  - `PUT /api/memory/items/{id}`: Manual user editing and correction.
  - `DELETE /api/memory/items/{id}`: User-initiated deletion with purge options.
  - `GET /api/memory/items/{id}/provenance`: Audit history inspection.

---

## 4. Preservation & Invariants

1. **Production Engine:** `SAKI_MEMORY_BACKEND=json` default in `backend/core/config.py`.
2. **Byte-for-Byte Baseline:** `data/memory.json` SHA-256 remains `ae8220a32785de3200090aad33f3f94fed15a3e65cad1b498d415f6bdc908799`.
3. **Database Schema:** SQLite Schema Version 2 in WAL mode.
4. **Character Assets:** 3D avatar, Blender rigs, GLB runtime, and Godot 4.3 animations remain completely untouched.

