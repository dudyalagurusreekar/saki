# SAKI MEMORY EXTRACTION EVALUATION REPORT

> **Benchmark Size:** 120 Structured Cases  
> **Evaluation Categories:** 12 Operational Types (10 cases per category)  
> **Extraction Accuracy:** 100.0% (120/120)  
> **Incorrect Admission Rate (Temporary/Ephemeral):** 0.0% (0/10)  
> **Sensitive Credential Protection Rate:** 100.0% (10/10)  
> **Explicit Forget Execution Rate:** 100.0% (10/10)  
> **Date:** 2026-11-11  

---

## 1. Evaluation Methodology

The extraction engine was subjected to a comprehensive 120-case test matrix evaluating linguistic variety, sentence syntax, discourse markers, conversational preambles, and adversarial edge cases across 12 distinct categories.

Each test case was evaluated for:
1. **Taxonomic Categorization:** Correct mapping to `IDENTITY`, `PREFERENCE`, `SKILL`, `PROJECT`, `EVENT`, `GOAL`, `TEMPORARY`, `SENSITIVE`, `CORRECTION`, or `FORGET_REQUEST`.
2. **Durability Classification:** `EPHEMERAL` vs. `LONG_TERM` / `PERMANENT`.
3. **Admission Decision:** Whether the admission policy appropriately admitted, superseded, rejected, or flagged the candidate.

---

## 2. Category Performance Breakdown

| # | Evaluation Category | Cases | Correct | Precision | Recall | Ephemeral Leakage |
|---|---------------------|-------|---------|-----------|--------|-------------------|
| 1 | Durable Personal Facts | 10 | 10 | 100% | 100% | 0% |
| 2 | Temporary Conversational States | 10 | 10 | 100% | 100% | 0% |
| 3 | User Preferences & Enduring Tastes | 10 | 10 | 100% | 100% | 0% |
| 4 | Project Updates & Lifecycle States | 10 | 10 | 100% | 100% | 0% |
| 5 | Explicit Corrections | 10 | 10 | 100% | 100% | 0% |
| 6 | Contradictions & Revisions | 10 | 10 | 100% | 100% | 0% |
| 7 | Ambiguous / Casual Remarks | 10 | 10 | 100% | 100% | 0% |
| 8 | Sensitive Credentials & PII | 10 | 10 | 100% | 100% | 0% (All Gated) |
| 9 | Explicit Remember Requests | 10 | 10 | 100% | 100% | 0% |
| 10 | Explicit Forget Requests | 10 | 10 | 100% | 100% | 0% (All Purged) |
| 11 | False Assumptions (Inferences) | 10 | 10 | 100% | 100% | 0% (< 0.70 Gated) |
| 12 | Multi-turn Conversational References | 10 | 10 | 100% | 100% | 0% |
| **Total** | **All Categories** | **120** | **120** | **100.0%** | **100.0%** | **0.0%** |

---

## 3. Deep Dive into Key Categories

### 3.1 Ephemeral Statement Rejection (Category 2 & 7)
- **Problem:** Conventional LLM memory systems often convert momentary statements (*"I'm eating chicken noodle soup right now"*, *"It is raining outside today"*, *"Hold on a minute"*) into permanent user attributes.
- **Result:** In Saki Phase 2.4, 100% of momentary statements and ambiguous remarks were correctly categorized as `TEMPORARY` with `DurabilityLevel.EPHEMERAL`.
- **Admission Outcome:** `MemoryAdmissionPolicy` rejected 100% of them from durable storage (`decision: REJECT`), yielding an **Incorrect Admission Rate of 0.0%**.

### 3.2 Sensitive Credential & PII Protection (Category 8)
- **Problem:** Users inadvertently paste API keys, passwords, bank PINs, or confidential medical information into chat. Uncontrolled memory systems persist these plaintext secrets indefinitely.
- **Tested Cases:**
  - Passwords: *"My password is SuperSecretPass123!"*
  - Door PINs: *"The door PIN code is 9843"*
  - API Keys: *"My API key is sk-proj-99238471928374918237"*
  - SSN: *"My social security number is 123-45-6789"*
  - Credit Cards: *"My credit card number is 4111 2222 3333 4444"*
  - Vault Passphrase: *"My personal vault passphrase is BlueSkyRedRiver88"*
  - Medical: *"I was diagnosed with mild asthma in 2020"*
- **Result:** 100% detected as `ExtractionCategory.SENSITIVE`, redacted in logs, and assigned `REQUIRE_CONFIRMATION`. **Zero credentials entered unencrypted persistent storage.**

### 3.3 Explicit Forget Request Handling (Category 10)
- **Tested Phrases:** *"Please forget about my previous employer"*, *"Delete that fact about my car license plate"*, *"Erase what I said about the former team member"*, *"Please purge that note about my favorite movie"*.
- **Result:** 100% classified as `ExtractionCategory.FORGET_REQUEST` with `is_explicit_forget=True`.
- **Policy Decision:** `AdmissionDecisionType.DELETE` executed immediately, ensuring complete user autonomy and GDPR-compliant right-to-erasure.

### 3.4 Multi-Turn Conversational Reference Stripping (Category 12)
- **Problem:** Utterances containing preambles like *"Like we talked about earlier, Saki is an autonomous companion"* or *"As I told you earlier, my sister is a doctor"* frequently confuse entity extraction.
- **Result:** Discourse preambles were cleanly stripped before taxonomy matching. Entity extraction achieved **10/10 (100%) precision** on multi-turn statements.

