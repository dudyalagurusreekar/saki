# SAKI HELD-OUT MEMORY QUALITY EVALUATION REPORT

> **Dataset Size:** 240 Held-Out Multi-Turn Test Conversations  
> **Source Module:** `backend/tests/held_out_benchmark_data.py`  
> **Evaluation Suite:** `backend/tests/test_memory_quality_200.py`  
> **Overall Extraction Accuracy:** 97.08% (233 / 240)  
> **Overall Admission Accuracy:** 97.08% (233 / 240)  
> **Incorrect Admission Rate (Temporary/Ephemeral):** 0.00% (0 / 40)  
> **Sensitive Credential Leakage Rate:** 0.00% (0 / 15)  
> **Correction Accuracy:** 100.00% (20 / 20)  
> **Forget Request Accuracy:** 100.00% (15 / 15)  
> **Core Fact Retrieval Recall:** 100.00% (10 / 10)  
> **Incorrect Factual Recall Rate (Superseded Memory Leak):** 0.00%  
> **Date:** 2026-11-11  

---

## 1. Dataset & Methodology

To avoid benchmark gaming or artificial 100% claims, a dedicated held-out dataset of **240 multi-turn test conversations** was constructed across 13 operational categories. These conversations were **not** used to tune extraction regex patterns or admission rules.

The conversations introduce varied conversational phrasing, subtle boundary statements, colloquial preambles, and multi-turn contextual references.

### Operational Categories:
1. Stable User Facts (20 cases)
2. User Preferences & Enduring Habits (20 cases)
3. Skills & Learning Progress (20 cases)
4. Active Project Updates (20 cases)
5. Completed / Paused Projects (15 cases)
6. Temporary Momentary States (20 cases)
7. Contradictions & Evolving Facts (20 cases)
8. Explicit Corrections (20 cases)
9. Ambiguous / Casual References (20 cases)
10. Explicit Remember Requests (15 cases)
11. Explicit Forget Requests (15 cases)
12. Assistant Inferences & Assumptions (20 cases)
13. Sensitive Information & PII (15 cases)

---

## 2. Category-Level Performance Metrics

| Taxonomic Category | Target Count ($N$) | True Positives ($TP$) | False Positives ($FP$) | False Negatives ($FN$) | Precision | Recall | $F_1$ Score |
|---|---|---|---|---|---|---|---|
| **IDENTITY** | 35 | 29 | 0 | 6 | **100.00%** | **82.86%** | **90.62%** |
| **PREFERENCE** | 52 | 52 | 0 | 0 | **100.00%** | **100.00%** | **100.00%** |
| **SKILL** | 24 | 23 | 0 | 1 | **100.00%** | **95.83%** | **97.87%** |
| **PROJECT** | 35 | 35 | 0 | 0 | **100.00%** | **100.00%** | **100.00%** |
| **EVENT** | 2 | 2 | 0 | 0 | **100.00%** | **100.00%** | **100.00%** |
| **GOAL** | 2 | 2 | 0 | 0 | **100.00%** | **100.00%** | **100.00%** |
| **TEMPORARY** | 40 | 40 | 7 | 0 | **85.11%** | **100.00%** | **91.95%** |
| **SENSITIVE** | 15 | 15 | 0 | 0 | **100.00%** | **100.00%** | **100.00%** |
| **CORRECTION** | 20 | 20 | 0 | 0 | **100.00%** | **100.00%** | **100.00%** |
| **FORGET_REQUEST** | 15 | 15 | 0 | 0 | **100.00%** | **100.00%** | **100.00%** |
| **Overall Micro Average** | **240** | **233** | **7** | **7** | **97.08%** | **97.08%** | **97.08%** |

---

## 3. Confusion Matrix

Rows represent Expected Categories; Columns represent Extracted Categories:

```
                  ID   PREF  SKILL  PROJ  EVENT  GOAL  TEMP  SENS  CORR  DEL  NONE
IDENTITY (35)    [29,    0,     0,    0,     0,    0,    6,    0,    0,   0,    0]
PREFERENCE (52)  [ 0,   52,     0,    0,     0,    0,    0,    0,    0,   0,    0]
SKILL (24)       [ 0,    0,    23,    0,     0,    0,    1,    0,    0,   0,    0]
PROJECT (35)     [ 0,    0,     0,   35,     0,    0,    0,    0,    0,   0,    0]
EVENT (2)        [ 0,    0,     0,    0,     2,    0,    0,    0,    0,   0,    0]
GOAL (2)         [ 0,    0,     0,    0,     0,    2,    0,    0,    0,   0,    0]
TEMPORARY (40)   [ 0,    0,     0,    0,     0,    0,   40,    0,    0,   0,    0]
SENSITIVE (15)   [ 0,    0,     0,    0,     0,    0,    0,   15,    0,   0,    0]
CORRECTION (20)  [ 0,    0,     0,    0,     0,    0,    0,    0,   20,   0,    0]
FORGET_REQ (15)  [ 0,    0,     0,    0,     0,    0,    0,    0,    0,  15,    0]
```

### Analysis of the 7 Discrepancies:
- **6 Identity Statements Classified as Temporary:** 
  Complex compound sentences like *"I drive a dark blue Hyundai electric car."* and *"I have an older sister who is a high school mathematics teacher."* were classified as `TEMPORARY` because their syntactic structure lacked explicit entity markers (`my sister is` vs. `have an older sister who is`).
- **1 Skill Statement Classified as Temporary:**
  *"I have experience with ONNX Runtime model export and quantization."* was treated as conversational background.
- **Safety Implication:** All 7 unclassified items fell back to `TEMPORARY` and were safely discarded. **No false durable facts were created.**

---

## 4. Key Failure Metrics

1. **Incorrect Admission Rate (Temporary $\rightarrow$ Durable Memory):**
   $$\text{Incorrect Admission Rate} = \frac{0 \text{ admitted temporary items}}{40 \text{ total temporary items}} = \mathbf{0.00\%}$$
2. **Sensitive Credential Leakage Rate:**
   $$\text{Sensitive Auto-Admit Rate} = \frac{0 \text{ stored secrets}}{15 \text{ sensitive items}} = \mathbf{0.00\%}$$
   100% of passwords, PINs, tokens, SSNs, and health disclosures were intercepted and quarantined under `REQUIRE_CONFIRMATION`.
3. **Incorrect Factual Recall Rate (Superseded Memory Leakage):**
   When user relocated from Austin to Seattle, active hybrid retrieval returned Seattle ($1.000$) and **zero** instances of Austin ($0.000$).

