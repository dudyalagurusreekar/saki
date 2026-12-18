# SAKI — Youthful Feminine TTS Voice Quality Evaluation Report

## 1. Executive Summary & Policy Compliance

This evaluation audits Saki's current local TTS configuration across **English**, **Telugu**, and **Kannada**, evaluates offline speaker candidates, acoustic/prosodic profiles, AI4Bharat Indic Parler-TTS status, and 60 FPS viseme lip-sync compatibility across **5 identical comparison sentences**.

- **Production Voice Unchanged**: Per instructions, no production `.env` voice defaults were modified (`SAKI_TTS_VOICE_EN=af_heart`, `SAKI_TTS_VOICE_TE=te_saki`, `SAKI_TTS_VOICE_KN=kn_saki` remain active).
- **100% Local**: Zero cloud TTS, zero Gemini speech calls, `0 MB` GPU VRAM consumed (`CPUExecutionProvider` via `onnxruntime`, leaving 100% of RTX 5060 `8,151 MiB` VRAM for Ollama/ASR).
- **Bug Fixed During Audit**: Identified and repaired a subtle issue in [tts_service.py](file:///c:/Users/gurus/work/saki/backend/services/tts_service.py#L1463-L1480) where `synthesize_response()` ignored explicit Indic voice IDs (overwriting `te_IN-padmavathi-medium` / candidate Kannada `speaker_id`s with `SAKI_TTS_VOICE_TE` / `SAKI_TTS_VOICE_KN`), and updated [streaming_synthesizer.py](file:///c:/Users/gurus/work/saki/backend/services/audio/streaming_synthesizer.py#L216-L223) to pass `indic_to_phonetic_latin()` to `phoneme_viseme_aligner` during streaming Indic chunks.

---

## 2. Audit of Existing Production TTS Configuration & Root Cause of "Mature" Sound

| Language | Current Provider & Model | Active Speaker Config | Sample Rate | Observed Acoustic Profile (`comparison_matrix.json`) | Why Current Voice Sounds Mature |
|---|---|---|---|---|---|
| **English (`en`)** | `Kokoro-82M` (`models/kokoro/kokoro-v1.0.onnx`) | `af_heart` (`speed=1.0`) | `24000 Hz` | Median `F0 = 193.5 Hz`, `F0_std = 36.7 Hz`, Spectral Centroid `4033.3 Hz`, `dur = 3.99 s` | Adult conversational warmth in the lower female register (`~193 Hz` vs typical young-adult `205–230 Hz`) and measured `1.0×` pacing give a calm, older 30s+ persona. |
| **Kannada (`kn`)** | `Piper VITS Indic ONNX` (`models/piper/kn_IN-google-medium.onnx`, 45 speakers) | `kn_saki` → `sid=1` (`knf_00254`, `speed=1.0`) | `22050 Hz` | `kn_native`: `F0 = 222.7 Hz`, Centroid `1199.5 Hz`; `kn_en_mixed`: `F0 = 212.0 Hz`, Centroid `1316.4 Hz` | Dark spectral tilt (`~1.2 kHz` centroid) and lower pitch (`212–223 Hz`) sound noticeably deeper/more formal and create an audible age mismatch compared to Telugu Maya (`~269–279 Hz`). |
| **Telugu (`te`)** | `Piper VITS Indic ONNX` (`models/piper/te_IN-maya-medium.onnx`, 1 speaker) | `te_saki` → `te_IN-maya-medium` (`speed=1.0`) | `22050 Hz` | `te_native`: `F0 = 279.1 Hz`, Centroid `2421.5 Hz`; `te_en_mixed`: `F0 = 247.8 Hz`, Centroid `2290.4 Hz` | Already sits in a genuinely bright youthful register (`~248–279 Hz`), well above alternative `te_IN-padmavathi-medium` (`214–221 Hz`). Only minor VITS cadence smoothness and speed (`1.0` → `1.04–1.05`) can be improved locally. |

---

## 3. Alternative Model Assessment: AI4Bharat `Indic Parler-TTS` vs Local Candidates

### A. AI4Bharat Indic Parler-TTS (`ai4bharat/indic-parler-tts`) — Blocked Offline
- **License & Access**: `apache-2.0`, `gated=auto` on HuggingFace (`Lalitha` for `te`, `Anu` for `kn`, `Mary` for `en`).
- **Status Audited**: Offline inspection confirmed `transformers`, `parler_tts`, `huggingface_hub`, and local cached snapshot (`~/.cache/huggingface/hub/models--ai4bharat--indic-parler-tts`) are **absent**, and unauthenticated HuggingFace API returns `HTTP 401: Unauthorized`.
- **Policy Compliance**: Gated access was not bypassed; descriptive prompt auditions for `Lalitha`, `Anu`, and `Mary` remain ready in `IndicParlerTTSProvider` ([tts_service.py](file:///c:/Users/gurus/work/saki/backend/services/tts_service.py#L667-L814)) if the user later supplies an `HF_TOKEN` and installs `parler-tts` + CUDA PyTorch. Note also that Parler-TTS (`~2.5+ GB`) would compete for RTX 5060 `8 GB` VRAM alongside `qwen3:8b` (`~5.2 GB`), whereas Kokoro + Piper ONNX run at **0 MB VRAM** and **<300 ms** warm latency.

### B. Full Offline Audition: Kokoro Female Voices & Kannada Multi-Speaker Selection
Screened all **15 Kokoro female voices** (`af_*`, `bf_*`), weighted **Kokoro style-vector blends**, **2 Telugu Piper models**, and all **20 Kannada Piper female speakers (`sid=0..19` in `kn_IN-google-medium`)**:
- In **Kannada (`kn_IN-google-medium`)**, screening all 20 female speakers revealed wide vocal age spread from deep/mature `knf_07901 (sid=11)` at `F0 = 193.4 Hz` up to light/youthful **`knf_01779 (sid=14)` at `F0 = 265.7–268.9 Hz`** and **`knf_06123 (sid=7)` at `F0 = 247.8–250.6 Hz`**.
- In **English (`Kokoro-82M`)**, single voices ranged from deep `af_alloy` (`143.7 Hz`) and `af_sky` (`154.8 Hz`) up to **`af_jessica` (`206.9 Hz`)** and **`bf_alice` (`210.5 Hz`)**. Blending style vectors (`0.40 * af_heart + 0.60 * af_jessica`) lifted F0 from `193.5 Hz` → `200.0 Hz` while tempering spectral sharpness (`4033 Hz` → `2608 Hz`).

---

## 4. Standardized 5-Sentence Comparison Matrix & Sample Paths

All comparison WAVs were generated locally under [`data/tts_audition_samples/comparison_matrix/`](file:///c:/Users/gurus/work/saki/data/tts_audition_samples/comparison_matrix/comparison_matrix.json) (measured process RSS `1516.5 MB`, `0 MB` VRAM) across these 5 identical sentences:
1. **`te_native`**: `"హాయ్! నేను సకి, నీ స్నేహితురాలిని. ఈరోజు నీకు ఎలా సహాయం చేయగలను?"`
2. **`kn_native`**: `"ಹಾಯ್! ನಾನು ಸಕಿ, ನಿನ್ನ ಸ್ನೇಹಿತೆ. ಇಂದು ನಿನಗೆ ಹೇಗೆ ಸಹಾಯ ಮಾಡಲಿ?"`
3. **`en_native`**: `"Hey there! I'm Saki, your companion. How can I brighten your day today?"`
4. **`te_en_mixed`**: `"నమస్కారం! Python లో function అంటే ఏమిటో చాలా సింపుల్ గా చెప్తాను."`
5. **`kn_en_mixed`**: `"ನಮಸ್ಕಾರ! Python ನಲ್ಲಿ function ಎಂದರೇನು ಎಂದು ತುಂಬಾ ಸಿಂಪಲ್ ಆಗಿ ಹೇಳುತ್ತೇನೆ."`

| Sentence Type | Candidate | Voice / Speaker ID | Speed | F0 Median | F0 Std | Centroid | Duration | Warm Latency | RTF | Viseme Frames | Sample File |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `en_native` | `baseline_af_heart` | `af_heart` | `1.00` | `193.5 Hz` | `36.7 Hz` | `4033 Hz` | `3.99 s` | `2144.5 ms` | `0.538` | `58` | [en_baseline_af_heart.wav](file:///c:/Users/gurus/work/saki/data/tts_audition_samples/comparison_matrix/en_baseline_af_heart.wav) |
| `en_native` | **`cand_af_jessica`** | `af_jessica` | `1.02` | **`206.9 Hz`** | `49.0 Hz` | `2283 Hz` | `3.48 s` | **`1218.0 ms`** | `0.350` | `58` | [en_cand_af_jessica.wav](file:///c:/Users/gurus/work/saki/data/tts_audition_samples/comparison_matrix/en_cand_af_jessica.wav) |
| `en_native` | **`cand_blend_heart40_jessica60`** | `0.4*af_heart+0.6*af_jessica` | `1.02` | **`200.0 Hz`** | `44.9 Hz` | `2608 Hz` | `3.54 s` | `1304.7 ms` | `0.368` | `58` | [en_cand_blend_heart40_jessica60.wav](file:///c:/Users/gurus/work/saki/data/tts_audition_samples/comparison_matrix/en_cand_blend_heart40_jessica60.wav) |
| `en_native` | `cand_af_bella` | `af_bella` | `1.02` | `198.3 Hz` | `36.3 Hz` | `3695 Hz` | `4.12 s` | `1620.4 ms` | `0.394` | `58` | [en_cand_af_bella.wav](file:///c:/Users/gurus/work/saki/data/tts_audition_samples/comparison_matrix/en_cand_af_bella.wav) |
| `en_native` | `cand_bf_alice` | `bf_alice` | `1.02` | `210.5 Hz` | `53.7 Hz` | `2397 Hz` | `3.86 s` | `1348.1 ms` | `0.349` | `58` | [en_cand_bf_alice.wav](file:///c:/Users/gurus/work/saki/data/tts_audition_samples/comparison_matrix/en_cand_bf_alice.wav) |
| `te_native` | **`baseline_maya_1.0`** | `te_IN-maya-medium` | `1.00` | **`279.1 Hz`** | `44.6 Hz` | `2422 Hz` | `5.67 s` | `252 ms` warm (`2752` cold) | `0.045` warm | `70` | [te_native_baseline_maya_1.0.wav](file:///c:/Users/gurus/work/saki/data/tts_audition_samples/comparison_matrix/te_native_baseline_maya_1.0.wav) |
| `te_native` | `cand_maya_1.05` | `te_IN-maya-medium` | `1.05` | `262.5 Hz` | `46.7 Hz` | `2301 Hz` | `5.56 s` | **`252.0 ms`** | `0.045` | `70` | [te_native_cand_maya_1.05.wav](file:///c:/Users/gurus/work/saki/data/tts_audition_samples/comparison_matrix/te_native_cand_maya_1.05.wav) |
| `te_native` | `alt_padmavathi_1.0` | `te_IN-padmavathi-medium` | `1.00` | `214.1 Hz` | `36.6 Hz` | `1280 Hz` | `6.57 s` | `3796 ms` cold | — | `70` | [te_native_alt_padmavathi_1.0.wav](file:///c:/Users/gurus/work/saki/data/tts_audition_samples/comparison_matrix/te_native_alt_padmavathi_1.0.wav) |
| `te_en_mixed` | `baseline_maya_1.0` / `1.05` | `te_IN-maya-medium` | `1.0` / `1.05` | `247.8` / `245.0 Hz` | `45.6` / `45.8 Hz` | `2290` / `2131 Hz` | `6.70` / `6.59 s` | `317–318 ms` | `0.048` | `64` | [te_en_mixed_cand_maya_1.05.wav](file:///c:/Users/gurus/work/saki/data/tts_audition_samples/comparison_matrix/te_en_mixed_cand_maya_1.05.wav) |
| `kn_native` | `baseline_knf_00254_sid1` | `kn_IN-google-medium` (`sid=1`) | `1.00` | `222.7 Hz` | `29.1 Hz` | `1200 Hz` | `4.68 s` | `3031` cold | — | `54` | [kn_native_baseline_knf_00254_sid1.wav](file:///c:/Users/gurus/work/saki/data/tts_audition_samples/comparison_matrix/kn_native_baseline_knf_00254_sid1.wav) |
| `kn_native` | **`cand_knf_01779_sid14`** | `kn_IN-google-medium` (`sid=14`) | `1.04` | **`268.9 Hz`** | `29.1 Hz` | `1600 Hz` | `4.82 s` | **`236.3 ms`** | `0.049` | `54` | [kn_native_cand_knf_01779_sid14.wav](file:///c:/Users/gurus/work/saki/data/tts_audition_samples/comparison_matrix/kn_native_cand_knf_01779_sid14.wav) |
| `kn_native` | **`cand_knf_06123_sid7`** | `kn_IN-google-medium` (`sid=7`) | `1.04` | **`250.6 Hz`** | `35.2 Hz` | `1903 Hz` | `4.18 s` | **`178.1 ms`** | **`0.043`** | `54` | [kn_native_cand_knf_06123_sid7.wav](file:///c:/Users/gurus/work/saki/data/tts_audition_samples/comparison_matrix/kn_native_cand_knf_06123_sid7.wav) |
| `kn_en_mixed` | **`cand_knf_01779_sid14`** | `kn_IN-google-medium` (`sid=14`) | `1.04` | **`262.5 Hz`** | `26.8 Hz` | `1572 Hz` | `6.04 s` | `275.4 ms` | `0.046` | `66` | [kn_en_mixed_cand_knf_01779_sid14.wav](file:///c:/Users/gurus/work/saki/data/tts_audition_samples/comparison_matrix/kn_en_mixed_cand_knf_01779_sid14.wav) |

---

## 5. Lip-Sync Compatibility & Final Recommendation

1. **Lip-Sync & Architecture Compatibility**:
   - All candidates emit standard 16-bit mono PCM WAV (`24000 Hz` Kokoro EN, `22050 Hz` Piper TE/KN) cleanly aligned into `54–70` discrete canonical viseme frames via `phoneme_viseme_aligner` with zero changes to streaming/interruption tokens or avatar WebSocket timing.
2. **Recommended Character-Matched Configuration (Without Engine Replacement)**:
   - **Kannada (`kn`)**: Switch `kn_saki` `speaker_id` in [tts_service.py](file:///c:/Users/gurus/work/saki/backend/services/tts_service.py#L830) from `1` (`knf_00254`, `212–223 Hz`) to **`14` (`knf_01779`, `262–269 Hz`)** at `speed=1.04` (or `sid=7 knf_06123` for slightly faster brighter cadence). This immediately aligns Kannada's perceived vocal age with Telugu Maya (`248–279 Hz`) using the existing on-disk `73 MB` ONNX model.
   - **Telugu (`te`)**: Keep **`te_IN-maya-medium`** (`248–279 Hz`, clearly younger & brighter than `padmavathi`'s `214–221 Hz`) with conversational `SAKI_TTS_SPEED_TE=1.04`.
   - **English (`en`)**: Switch `SAKI_TTS_VOICE_EN` from `af_heart` (`193.5 Hz`) to **`af_jessica`** (`206.9 Hz`, fastest `1.22 s`) or **`0.40 * af_heart + 0.60 * af_jessica`** blend (`200.0 Hz`, warmer timbre, `1.30 s`), pending user listening approval of the WAVs in `data/tts_audition_samples/comparison_matrix/`.
