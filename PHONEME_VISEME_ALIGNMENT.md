# SAKI STREAMING AUDIO — PHONEME-TO-VISEME ALIGNMENT SPECIFICATION

**Author:** Saki Core AI & Avatar Engineering Team  
**Date:** November 15, 2026  
**Module:** `backend/services/audio/phoneme_aligner.py`  
**Test Suite:** `backend/tests/test_phase3_3_streaming_audio.py` (TestPhonemeVisemeAligner)  

---

## 1. Executive Summary & Design Constraints

Real-time facial animation requires that avatar mouth shapes (visemes) accurately match the timing and phonetic characteristics of the spoken audio.
In Phase 3.3, several technical realities dictated the design of the aligner:
1. **Kokoro ONNX Limitation:** The installed `kokoro-v1.0.onnx` neural model exposes only `['audio']` output tensors; its internal phoneme duration predictor is fused into synthesis and does not output phoneme boundary arrays (`k.has_timings == False`).
2. **ASR Alignment Latency Barrier:** Running external CTC forced aligners or Faster-Whisper (`tiny.en`) over each synthesized sentence chunk introduces **700 ms to 950 ms** of post-synthesis latency on CPU, nullifying real-time streaming performance.
3. **Canonical Viseme Invariant:** Saki's protected Blender mesh and Godot 4.3 runtime define **exactly 10 canonical visemes** plus `Rest`:
   $$\{\text{AA, EE, IH, OH, OU, FV, MBP, L, WQ, TH, Rest}\}$$

The **PhonemeVisemeAligner** solves this challenge by pairing native Kokoro IPA phonemization with ultra-fast (**4.43 ms**) acoustic energy envelope onset/offset detection and intrinsic phonetic duration weighting.

---

## 2. Canonical Viseme Mapping & Phonetic Classes

Every phonetic sound in spoken English is deterministically mapped into Saki's canonical 10-viseme vocabulary:

| Viseme | Phonetic Description | Example IPA Symbols | Weight | Godot Blend Shape |
| :--- | :--- | :--- | :---: | :--- |
| **AA** | Wide open mouth, low jaw drop | `ɑ`, `æ`, `ʌ`, `a`, `ä`, `aɪ`, `ɑː`, `h` | **1.5** | `Viseme_AA` (0.85) |
| **EE** | Wide spread lips, narrow opening | `e`, `eɪ`, `ɛ`, `i`, `iː`, `ɪə` | **1.4** | `Viseme_EE` (0.85) |
| **IH** | Short front vowel, neutral glide | `ɪ`, `ə`, `ɨ`, `ɜː`, `j` | **1.1** | `Viseme_IH` (0.85) |
| **OH** | Back mid-vowel, rounded oval | `o`, `oʊ`, `ɔ`, `ɔɪ`, `ɔː` | **1.5** | `Viseme_OH` (0.85) |
| **OU** | High back vowel, narrow pucker | `u`, `uː`, `ʊ`, `aʊ`, `juː` | **1.5** | `Viseme_OU` (0.85) |
| **FV** | Labiodental (lower lip to upper teeth) | `f`, `v` | **1.0** | `Viseme_FV` (0.85) |
| **MBP**| Bilabial closure (lips pressed together) | `m`, `b`, `p` | **0.7** | `Viseme_MBP` (0.85) |
| **L**  | Alveolar lateral (tongue tip raised) | `l`, `ɫ` | **0.9** | `Viseme_L` (0.85) |
| **WQ** | Labiovelar retroflex (rounded lips) | `w`, `r`, `ɹ`, `ɻ` | **1.0** | `Viseme_WQ` (0.85) |
| **TH** | Dental / alveolar / sibilant fricative | `θ`, `ð`, `s`, `z`, `ʃ`, `ʒ`, `t`, `d`, `n`, `k`, `g` | **0.8** | `Viseme_TH` (0.85) |
| **Rest**| Closed / relaxed mouth (silence / pause)| `' '`, `.` `,` `!` `?` `—` `…` `।` `॥` | **0.8** | `Viseme_Rest` (1.00) |

---

## 3. Four-Stage Alignment Algorithm

```mermaid
flowchart TD
    WAV["Synthesized 24kHz WAV Audio"] --> RMS["1. Acoustic Energy Windowing (20ms RMS, 10ms Hop)"]
    RMS --> Bounds["Detect Voice Onset (t_start) & Offset (t_end)"]

    Text["Normalized Sentence Text"] --> Tokenizer["2. Kokoro Native Tokenizer"]
    Tokenizer --> IPA["IPA Phoneme Sequence (e.g. 'həlˈoʊ sˈæki')"]
    IPA --> Mapper["3. Deterministic Viseme Mapping & Weight Assignment"]

    Bounds --> Duration["Active Voiced Duration: t_end - t_start"]
    Mapper --> Duration
    Duration --> Alloc["4. Proportional Duration Allocation: w_i * (Duration / Sum(w))"]

    Alloc --> Coalesce["5. Anti-Jitter Coalescing (Merge Identical Adjacent Frames)"]
    Coalesce --> Targets["6. Multi-Key Blendshape Target Generation (Viseme_X, viseme_x, X)"]
    Targets --> Output["List[VisemeFrame] Delivered to SSE & Godot"]
```

### 3.1. Acoustic Energy Windowing
Neural TTS engines produce non-uniform leading and trailing acoustic silence (typically 30–80 ms of pre-speech latency and 50–120 ms of post-speech decay).
The aligner calculates a moving-window RMS envelope over 20 ms windows with 10 ms hop size:
$$\text{RMS}_i = \sqrt{\frac{1}{N} \sum_{j=0}^{N-1} x[i \cdot H + j]^2}$$
A dynamic threshold ($\theta = \max(0.005, 0.08 \times \text{RMS}_{max})$) isolates the exact active speech window $[t_{start}, t_{end}]$.
- If $t_{start} > 0.03\text{s}$, a leading `"Rest"` frame is inserted.
- If $t_{total} - t_{end} > 0.03\text{s}$, a trailing `"Rest"` frame is appended.

### 3.2. Intrinsic Phonetic Duration Allocation
The voiced speech duration $D = t_{end} - t_{start}$ is allocated across the phoneme sequence:
$$\Delta t_k = w_k \cdot \left(\frac{D}{\sum_{j=1}^{M} w_j}\right)$$
Where $w_k$ represents the phonetic class weight (e.g. open vowels receive 1.5x longer visibility than quick bilabial stops).

### 3.3. Anti-Jitter Coalescing
Consecutive occurrences of the same viseme (e.g. adjacent plosives or diphthongs mapping to the same mouth shape) are merged into a single continuous frame with combined duration:
$$\Delta t_{merged} = \Delta t_a + \Delta t_b$$
This prevents micro-stuttering and unnatural jaw vibration in Godot's animation blend tree.

### 3.4. Multi-Target Blendshape Dictionary
To ensure seamless compatibility across Godot, Blender, and web consumers, each `VisemeFrame` exposes three naming conventions simultaneously:
```json
{
  "Viseme_AA": 0.85,
  "viseme_aa": 0.85,
  "AA": 0.85
}
```

---

## 4. Empirical Performance & Validation

Measured on real synthesized Kokoro speech audio (`scratch/benchmark_phase3_3_performance.py`):

| Test Condition | Measured Value | Standard Target | Status |
| :--- | :--- | :--- | :--- |
| **Average Alignment Latency** | **4.43 ms** | < 15.0 ms | **EXCEEDED** |
| **Minimum Alignment Latency** | **3.90 ms** | < 10.0 ms | **EXCEEDED** |
| **Maximum Alignment Latency** | **5.31 ms** | < 25.0 ms | **EXCEEDED** |
| **Average Viseme Cadence** | **17.3 frames/sec** | 12–22 fps | **OPTIMAL** |
| **Canonical Viseme Compliance** | **100% in {AA..TH, Rest}** | 100% | **PASSED** |
| **Fallback Stability on Corrupted Input** | **Graceful Syllabic Cadence** | No crash / zero fail | **PASSED** |
