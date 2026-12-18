# Phase 13 — Saki Real-Time Lip Sync Audit Report

**Date:** 2026-09-13  
**Status:** **PASS / LOCKED**  
**Character:** Saki (165 cm, Stylized Rigged & Skinned Deform Mesh)  
**Standard Framerate:** 30.0 FPS  
**Target File:** `Untitled.blend`  
**Pre-Execution Backup:** `Untitled_phase13_pre_lipsync_backup.blend` (1,098,370 bytes)  
**Locked Production Backup:** `Untitled_phase13_locked_backup.blend` (1,143,180 bytes)  

---

## 1. Executive Summary

Phase 13 establishes and validates Saki's speech-driven real-time lip-sync system, built upon the canonical 10-viseme library (`AA`, `EE`, `IH`, `OH`, `OU`, `FV`, `MBP`, `L`, `WQ`, `TH`, and `Rest`). The system features a modular phonetic input abstraction layer (`LipSyncInput`), deterministic phoneme-to-viseme mapping, continuous cubic Hermite coarticulation with priority closure suppression, automatic silence reset, and high-performance execution exceeding 700 FPS.

Automated verification confirmed zero mesh regression, zero facial shape-key drift, smooth non-popping phonetic transitions, deterministic action generation for 7 diagnostic phrases, and verified coexistence with jaw motion, expressions, and head turns.

---

## 2. Regression & Topology Verification

A comparative audit was conducted between the live production mesh (`Saki_Body_Final`) and the donor reference (`Untitled_phase7_locked_backup.blend`):

| Metric | Required Specification | Measured Value | Result |
| :--- | :--- | :--- | :--- |
| **Facial Basis Vertex Count** | 772 vertices (indices 0..771) | 772 vertices | **PASS** |
| **Facial Basis Max Delta** | $< 1.0 \times 10^{-7}\text{ m}$ | `0.0000000000 m` | **PASS** |
| **Facial Shape Key Count** | 34 keys | 34 keys | **PASS** |
| **Facial Shape Key Max Delta** | $< 1.0 \times 10^{-7}\text{ m}$ | `0.0000000000 m` | **PASS** |
| **Body Connected Components** | 1 (Single continuous mesh) | 1 | **PASS** |
| **Degenerate Faces** | 0 | 0 | **PASS** |
| **Loose Geometry** | 0 vertices / edges | 0 | **PASS** |
| **SAKI_RIG DEF Bone Count** | 70 deform bones | 70 deform bones | **PASS** |
| **Shape Key Drivers Count** | 33 drivers | 33 drivers | **PASS** |
| **Driver Validity** | All drivers valid (`is_valid = True`) | 33 / 33 valid | **PASS** |
| **Phase 12 Actions Intact** | All 25 Phase 12 actions preserved | 25 / 25 intact | **PASS** |

---

## 3. Canonical Phoneme $\to$ Viseme Mapping

The system provides a deterministic lookup table mapping standard phonetic alphabets (ARPAbet 39 phonemes, IPA, and speech tokens) into the 10 canonical Saki visemes + `Rest`:

| Phonetic Category | Input Phonemes | Target Viseme | Anatomical Motion & Mouth Profile |
| :--- | :--- | :--- | :--- |
| **Open Vowels** | `AA`, `AE`, `AH`, `AO`, `AW`, `AY`, `HH` | `AA` | Open jaw drop, unrounded lips, neutral throat cavity |
| **Spread High Vowels** | `EH`, `EY`, `IY` | `EE` | Lateral lip corner retraction, exposed teeth line |
| **Short Lax Vowels** | `IH`, `AX`, `Y` | `IH` | Moderate jaw opening, slight lateral spread |
| **Mid Back Rounded** | `OW`, `OY` | `OH` | Rounded lip aperture, moderate jaw lowering |
| **High Back Rounded** | `UH`, `UW` | `OU` | Tight circular puckered protrusion |
| **Labiodentals** | `F`, `V` | `FV` | Lower lip retracted against upper incisors |
| **Bilabial Closures** | `M`, `B`, `P` | `MBP` | Complete upper and lower lip hermetic compression |
| **Alveolar Lateral** | `L`, `EL` | `L` | Tongue tip raised to alveolar ridge, open oral passage |
| **Labiovelar Retroflex** | `W`, `R`, `ER` | `WQ` | Rounded lip funnel with retroflex tongue constriction |
| **Dental / Sibilant / Stop**| `TH`, `DH`, `S`, `Z`, `SH`, `ZH`, `CH`, `JH`, `T`, `D`, `N`, `NG`, `K`, `G` | `TH` | Tongue blade near incisors, narrow dental aperture |
| **Silence / Pauses** | `SIL`, `SP`, `PAUSE`, `REST`, `""`, `" "` | `Rest` | All viseme weights = 0.0; mouth returns to neutral |

---

## 4. Coarticulation & Priority Blending Policy

### 4.1 Temporal Smoothing & Envelopes
Each phonetic token is evaluated using continuous cubic Hermite smoothstep envelopes:
- **Attack Time**: $0.050\text{ s}$ (~1.5 frames at 30 FPS) for responsive onset without snapping.
- **Release Time**: $0.070\text{ s}$ (~2.1 frames at 30 FPS) for smooth decay.
- **Minimum Hold Time**: $0.045\text{ s}$ to guarantee audible/visual intelligibility.
- **Blend Overlap**: $0.035\text{ s}$ across consecutive phonetic boundaries.

Continuous sampling at 120 Hz yielded a maximum derivative step delta of **`0.30926`**, confirming smooth continuous velocity with zero discontinuous popping or jitter.

### 4.2 Anatomical Priority Hierarchy & Closure Suppression
When conflicting phonemes overlap, physical anatomy dictates that closures override open vowels:
$$\text{Priority: } \text{MBP} > \text{FV} > \text{TH} > \text{L} > \text{WQ} > \text{AA} > \text{EE} > \text{IH} > \text{OH} > \text{OU}$$

1. **Bilabial Suppression (`MBP`)**:
   $$w_{\text{vowel}} \leftarrow w_{\text{vowel}} \times \max(0.0, 1.0 - 1.25 \times w_{\text{MBP}})$$
   Guarantees that the lips seal tightly during $m/b/p$ phonemes even amidst loud open vowel transitions.
2. **Labiodental Suppression (`FV`)**:
   $$w_{\text{vowel}} \leftarrow w_{\text{vowel}} \times \max(0.0, 1.0 - 0.85 \times w_{\text{FV}})$$
3. **Sum Normalization Constraint**:
   $$\sum_{v \in \text{visemes}} w_v \le 1.05$$
   Soft normalization prevents mesh over-extension and distortion.

---

## 5. Silence & Confidence Handling

- **Silence Recovery**: Evaluated during extended phonetic silence ($t=0.50\text{ s} \dots 0.90\text{ s}$); all weights decay to $\le 10^{-4}$ (`Rest`), returning mouth to neutral.
- **Confidence Scaling**:
  - High confidence ($c = 1.0$): Full activation ($w = 1.000$).
  - Medium confidence ($c = 0.5$): Conservative scaling ($w = 0.500$).
  - Low confidence ($c = 0.2$): Subdued activation ($w = 0.100$).

---

## 6. Diagnostic Speech Sample Action Catalog

All 7 required diagnostic speech phrases were converted into Blender actions with `use_fake_user = True` and 10 animated F-curves:

| Action Name | Phrase | Frame Range | Frame Count | Primary Phonemes | Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `LIPSYNC_Hello` | "hello" | 1 .. 27 | 27 frames | `HH` $\to$ `EH` $\to$ `L` $\to$ `OW` | **PASS** |
| `LIPSYNC_Good_Morning` | "good morning" | 1 .. 35 | 35 frames | `G` $\to$ `UH` $\to$ `D` $\to$ `M` $\to$ `AO` $\to$ `R` $\to$ `N` $\to$ `IH` $\to$ `NG` | **PASS** |
| `LIPSYNC_How_Are_You` | "how are you" | 1 .. 31 | 31 frames | `HH` $\to$ `AW` $\to$ `AA` $\to$ `R` $\to$ `Y` $\to$ `UW` | **PASS** |
| `LIPSYNC_Thank_You` | "thank you" | 1 .. 30 | 30 frames | `TH` $\to$ `AE` $\to$ `NG` $\to$ `K` $\to$ `Y` $\to$ `UW` | **PASS** |
| `LIPSYNC_I_Am_Saki` | "I am Saki" | 1 .. 38 | 38 frames | `AY` $\to$ `AE` $\to$ `M` $\to$ `S` $\to$ `AA` $\to$ `K` $\to$ `IY` | **PASS** |
| `LIPSYNC_What_Are_You_Doing` | "what are you doing" | 1 .. 38 | 38 frames | `W` $\to$ `AH` $\to$ `T` $\to$ `AA` $\to$ `R` $\to$ `Y` $\to$ `UW` $\to$ `D` $\to$ `UW` $\to$ `IH` $\to$ `NG` | **PASS** |
| `LIPSYNC_Nice_To_Meet_You` | "nice to meet you" | 1 .. 39 | 39 frames | `N` $\to$ `AY` $\to$ `S` $\to$ `T` $\to$ `UW` $\to$ `M` $\to$ `IY` $\to$ `T` $\to$ `Y` $\to$ `UW` | **PASS** |

---

## 7. Real-Time Latency Micro-Benchmark

Measured over **1,000 continuous sequential evaluation cycles** including phonetic evaluation, coarticulation filtering, rig bone transform update, and dependency graph update:

| Metric | Target Specification | Measured Value | Result |
| :--- | :--- | :--- | :--- |
| **Minimum Latency** | $< 10.0\text{ ms}$ | **`0.870 ms`** | **PASS** |
| **Average Latency** | $< 20.0\text{ ms}$ | **`1.381 ms`** | **PASS** |
| **Maximum Latency** | $< 33.3\text{ ms}$ | **`3.866 ms`** | **PASS** |
| **Throughput Equivalent** | $> 30.0\text{ FPS}$ | **`724.2 FPS`** | **PASS** |

The system executes at ~1.38 ms per frame, utilizing less than 4.5% of the 33.3 ms frame budget at 30 FPS.

---

## 8. Compatibility Verifications

1. **Jaw Compatibility**: `CTRL_JAW` driving skeletal `DEF_jaw` and `MouthOpen_Wide` was evaluated simultaneously with visemes (`AA`, `EE`, `IH`, `OH`, `OU`). Evaluated mesh had 0 NaN, 0 Inf, and natural combined oral volume.
2. **Expression Compatibility**: Speech visemes were evaluated simultaneously with `Smile`, `Frown`, `Surprise`, `BrowUp`, and `Blink`. Drivers operate on independent channels without mutual cancellation.
3. **Head / Eye Compatibility**: Evaluated speech with $30^\circ$ cervical yaw, $16^\circ$ lateral roll, and dynamic eye aim tracking. 0 boundary tearing or vertex displacement.

---

## 9. 18 Visual QA Validation Renders

All 18 validation images were rendered at 1024x1024 with EEVEE:
1. `phase13_01_rest.png`: Neutral Rest mouth shape (all viseme weights = 0.0)
2. `phase13_02_viseme_AA.png`: Canonical `AA` viseme (weight = 1.0)
3. `phase13_03_viseme_EE.png`: Canonical `EE` viseme (weight = 1.0)
4. `phase13_04_viseme_IH.png`: Canonical `IH` viseme (weight = 1.0)
5. `phase13_05_viseme_OH.png`: Canonical `OH` viseme (weight = 1.0)
6. `phase13_06_viseme_OU.png`: Canonical `OU` viseme (weight = 1.0)
7. `phase13_07_viseme_FV.png`: Canonical `FV` viseme (weight = 1.0)
8. `phase13_08_viseme_MBP.png`: Canonical `MBP` viseme (weight = 1.0)
9. `phase13_09_viseme_L.png`: Canonical `L` viseme (weight = 1.0)
10. `phase13_10_viseme_WQ.png`: Canonical `WQ` viseme (weight = 1.0)
11. `phase13_11_viseme_TH.png`: Canonical `TH` viseme (weight = 1.0)
12. `phase13_12_viseme_sequence.png`: Smooth coarticulated vowel-consonant sequence
13. `phase13_13_smile_speech.png`: Smile expression coexisting with speech (`Smile` + `Viseme_AA`)
14. `phase13_14_surprise_speech.png`: Surprise expression coexisting with speech (`Surprise` + `Viseme_OH`)
15. `phase13_15_blink_speech.png`: Natural eye blink during ongoing speech (`Blink` + `Viseme_EE`)
16. `phase13_16_head_turn_speech.png`: Head turn ($30^\circ$ yaw) during speech (`Viseme_AA`)
17. `phase13_17_head_tilt_speech.png`: Head tilt ($16^\circ$ roll) during speech (`Viseme_OU`)
18. `phase13_18_full_speech_test.png`: Full conversational diagnostic test ("I am Saki") with subtle smile and eye gaze

---

## 10. Baseline Neutrality & State Verification

After executing the test and audit suite, `reset_character()` returned the character to:
- Pose bones: all transforms at `(0, 0, 0)`.
- Shape keys: all weights at `0.0`.
- Active action: `ANIM_Reset` at frame 1.
- Exact copy saved to `Untitled_phase13_locked_backup.blend`.
