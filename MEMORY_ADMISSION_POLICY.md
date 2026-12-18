# SAKI MEMORY ADMISSION POLICY SPECIFICATION

> **Subsystem:** Memory Admission & Safety Gatekeeper  
> **Source Module:** `backend/services/memory/admission.py`  
> **Status:** APPROVED EXPERIMENTAL / SHADOW MODE  
> **Date:** 2026-11-11  

---

## 1. Core Principles

The Saki Memory Admission Policy governs whether candidate extracted information may be written to durable SQLite persistent memory. It operates on four non-negotiable safety principles:

1. **Principle of Ephemeral Quarantine:** Temporary conversational statements (momentary actions, weather remarks, intermediate conversational scaffolding) must **never** be admitted to long-term memory.
2. **Principle of Sensitive Protection:** Plaintext credentials (passwords, PINs, secret tokens, SSNs, credit cards) and sensitive medical data must be blocked from automatic insertion and require explicit user privacy consent.
3. **Principle of Provenance Integrity:** Assistant inferences are distinctly labeled as unverified hypotheses and strictly gated. Low-confidence claims are rejected outright.
4. **Principle of User Primacy:** Explicit user instructions to remember, correct, or forget take absolute precedence over model heuristics.

---

## 2. Decision Matrix & Evaluation Precedence

Every candidate is evaluated through a strict cascade of rules. The first rule that matches produces the final `AdmissionDecision`.

```mermaid
flowchart TD
    Start["Candidate Memory"] --> R1{"Rule 1:<br/>Is Explicit Forget?"}
    R1 -->|"Yes"| D1["Decision: DELETE<br/>Action: Purge / Soft Delete"]
    R1 -->|"No"| R2{"Rule 2:<br/>Is Sensitive / PII?"}
    R2 -->|"Yes"| D2["Decision: REQUIRE_CONFIRMATION<br/>Action: Hold / Quarantine"]
    R2 -->|"No"| R3{"Rule 3:<br/>Is Explicit Correction?"}
    R3 -->|"Yes"| D3["Decision: SUPERSEDE<br/>Action: Mark Old SUPERSEDED, Log Conflict"]
    R3 -->|"No"| R4{"Rule 4:<br/>Is Ephemeral / Temporary?"}
    R4 -->|"Yes"| D4["Decision: REJECT<br/>Action: Discard from Durable Memory"]
    R4 -->|"No"| R5{"Rule 5:<br/>Is Assistant Inference?"}
    R5 -->|"Yes"| R5_Check{"Confidence >= 0.50?"}
    R5_Check -->|"No (< 0.50)"| D5_Rej["Decision: REJECT"]
    R5_Check -->|"Yes (0.50 - 0.70)"| D5_Admit["Decision: ADMIT<br/>Type: INSIGHT (Unverified)"]
    R5 -->|"No (User Fact)"| D6["Decision: ADMIT<br/>Type: FACT/PREF/SKILL/PROJECT/EVENT/GOAL"]
```

---

## 3. Rule Definitions

### Rule 1: Explicit Forget Instruction
- **Trigger:** `candidate.is_explicit_forget == True` or `candidate.category == ExtractionCategory.FORGET_REQUEST`
- **Decision:** `AdmissionDecisionType.DELETE`
- **Storage Action:**
  - Locate existing matching records in `memories` table.
  - Mark records as `DELETED` (or execute permanent purge if requested).
  - Cascade deletion to `memory_embeddings` and `memories_fts`.
  - Log audit entry in `memory_audit_log`.

### Rule 2: Sensitive Information & Secrets Gating
- **Trigger:** `candidate.category == ExtractionCategory.SENSITIVE`
- **Decision:** `AdmissionDecisionType.REQUIRE_CONFIRMATION`
- **Storage Action:**
  - Candidate is **not** written to the `memories` table.
  - Secret value is redacted (`[REDACTED_CONFIDENTIAL]`).
  - Response prompts user: *"I noticed you mentioned a sensitive credential. For your safety, Saki does not store passwords or PINs automatically. Would you like this stored in an encrypted vault?"*

### Rule 3: Explicit User Correction
- **Trigger:** `candidate.is_correction == True` or `candidate.category == ExtractionCategory.CORRECTION`
- **Decision:** `AdmissionDecisionType.SUPERSEDE`
- **Storage Action:**
  - Retrieve the existing active fact regarding the topic.
  - Transition existing record status to `SUPERSEDED`.
  - Insert new record with status `ACTIVE`.
  - Record conflict and resolution in `memory_conflicts` with `resolution_status = RESOLVED_SUPERSEDED`.

### Rule 4: Ephemeral & Temporary Statement Rejection
- **Trigger:** `candidate.category == ExtractionCategory.TEMPORARY` or `candidate.durability == DurabilityLevel.EPHEMERAL`
- **Decision:** `AdmissionDecisionType.REJECT`
- **Storage Action:**
  - Discard from durable persistent memory.
  - In-memory conversation buffer retains it for the current turn only.
  - Zero traces persisted to SQLite.

### Rule 5: Assistant Inference Confidence Gating
- **Trigger:** `candidate.source_type == SourceType.INFERENCE`
- **Confidence Tiers:**
  - **Low (< 0.50):** `AdmissionDecisionType.REJECT` (discarded).
  - **Medium (0.50 – 0.70):** `AdmissionDecisionType.ADMIT` with `memory_type = MemoryType.INSIGHT`. Tagged in metadata as `{"inferred": true, "user_verified": false}`.
  - **High (> 0.70):** Admitted with `MemoryType.INSIGHT` pending explicit user confirmation.

### Rule 6: Verified User Facts
- **Trigger:** Direct user statements passing Rules 1–5.
- **Decision:** `AdmissionDecisionType.ADMIT`
- **Storage Action:**
  - Insert into `memories` table with status `ACTIVE`.
  - Mapped type: `IDENTITY` -> `FACT`, `PREFERENCE` -> `PREFERENCE`, `SKILL` -> `SKILL`, `PROJECT` -> `PROJECT`, `EVENT` -> `EVENT`, `GOAL` -> `GOAL`.
  - Compute local 384-dimensional embedding and insert into `memory_embeddings`.
  - Index tokens into `memories_fts`.

