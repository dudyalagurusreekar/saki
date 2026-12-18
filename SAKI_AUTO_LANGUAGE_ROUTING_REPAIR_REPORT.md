# SAKI — Automatic & Manual Multilingual Voice Routing Repair Report

## 1. Root Cause Summary

Before this repair, the voice conversation flow lost ASR telemetry between transcription and language classification:

1. **Dropped ASR Metadata**:
   - `backend/services/voice_orchestrator.py` passed `language_hint` into `UnifiedTurnRequest` and omitted raw `stt_res.language`, `stt_res.language_probability`, segment quality scores (`avg_logprob`, `no_speech_prob`), `detected_script`, and plausibility status from downstream routing.
   - `backend/services/brain_engine.py` mapped `UnifiedTurnRequest` to `TurnRequest` without copying `language_hint`, `stt_language`, `stt_language_confidence`, or `asr_metadata`.
   - `backend/services/conversation/types.py` (`TurnRequest` / `TurnResult`) did not store those ASR fields.
   - `backend/services/conversation/pipeline.py` classified only raw `user_input` text via `multilingual_service.classify_text(user_input)`, completely ignoring audio language and transcript plausibility.
2. **Corrupted Script Vulnerability at High Language Confidence**:
   - `faster-whisper-base` and `faster-whisper-small` can report `language_probability = 1.00` even while emitting non-target scripts (Arabic, Tamil, Devanagari), replacement characters (`\ufffd`), punctuation-only tokens, or syllable repetition loops on Telugu/Kannada audio.
3. **LLM Prompt & Per-Language Routing Gaps**:
   - `pipeline.py` previously updated `selected_model` for Indic turns without updating `decision.selected_model`, causing `format_prompt_for_model` to render another model's chat template, and blindly forced `gemma3:4b` for both `te` and `kn` even though empirical benchmarking showed `gemma3:4b` occasionally leaks Telugu characters into Kannada responses (`te_chars: 5..7` in Kannada turns).
   - Multi-turn `conversation_history` wasn't filtered across language switches, allowing Turn 3 (`en`) to bleed into broken Kannada output when preceded by Telugu/Kannada turns.
4. **Viseme & Voice Telemetry Alignment**:
   - `backend/routes/voice.py` hardcoded `sample_rate=24000` during `/api/voice/turn` viseme alignment even though `piper_indic_onnx` voices (`te_saki`, `kn_saki`) output `22050 Hz` WAV audio, and `streaming_synthesizer.py` / `pipeline.py` did not forward the actual selected voice (`te_saki`, `kn_saki`) back on chunk telemetry.

---

## 2. Implemented Changes

- **STT Plausibility Validation & Local Candidate Rescue** ([stt_service.py](file:///c:/Users/gurus/work/saki/backend/services/stt_service.py)):
  - Added `_analyze_transcript_script(...)` and `assess_transcript_plausibility(...)` to score script validity (Telugu Unicode `\u0C00-\u0C7F`, Kannada Unicode `\u0C80-\u0CFF`, Latin, mixed) while flagging unexpected scripts (Arabic, Devanagari, Tamil, Malayalam, CJK, Cyrillic, `\ufffd`), repetition loops, empty/punctuation-only transcripts, and low `avg_logprob` regardless of `language_probability == 1.00`.
  - Added offline candidate comparison in `FasterWhisperSTTProvider.transcribe` using locally cached `faster-whisper-base`, `faster-whisper-small`, and `faster-whisper-tiny` (`local_files_only=True`, `condition_on_previous_text=False`) whenever primary output is implausible, uncertain, low-confidence non-English (`< 0.65`), or Latin-only under `te`/`kn` hints.
  - Added `IndicConformerSpecialistRecognizer` status check (`local_files_only=True`, zero network calls or HF auth bypass). On this offline machine, `ai4bharat/indic-conformer-600m-multilingual` is not cached locally and requires gated HF authentication (`reason = "gated_hf_auth_required_offline_unavailable"`), so local rescue relies on cached `faster-whisper` candidate models and uncertainty gating.
  - Extended `STTTranscriptionResult` with `avg_logprob`, `no_speech_prob`, `detected_script`, `script_plausible`, `is_uncertain`, `uncertainty_reason`, `specialist_attempted`, `selected_candidate_model`, and `candidates`.
- **Full ASR Metadata Propagation** ([voice_orchestrator.py](file:///c:/Users/gurus/work/saki/backend/services/voice_orchestrator.py), [brain_engine.py](file:///c:/Users/gurus/work/saki/backend/services/brain_engine.py), [types.py](file:///c:/Users/gurus/work/saki/backend/services/conversation/types.py), [schemas.py](file:///c:/Users/gurus/work/saki/backend/models/schemas.py)):
  - Propagated `turn_id`, `stt_language`, `stt_language_confidence`, `avg_logprob`, `no_speech_prob`, `detected_script`, `script_plausible`, `is_uncertain`, `uncertainty_reason`, `specialist_attempted`, `selected_candidate_model`, `candidates`, and `segments` from `voice_orchestrator` -> `UnifiedTurnRequest.voice_metadata` -> `brain_engine` -> `TurnRequest` -> `pipeline` -> `VoiceTurnResult` / `VoiceTurnResponseSchema`.
- **AUTO / Manual Multilingual Classification & Unreliable Transcript Clarification Gate** ([multilingual_service.py](file:///c:/Users/gurus/work/saki/backend/services/multilingual_service.py), [pipeline.py](file:///c:/Users/gurus/work/saki/backend/services/conversation/pipeline.py), [saki_persona.py](file:///c:/Users/gurus/work/saki/backend/core/saki_persona.py)):
  - Updated `MultilingualService.classify_text(...)` and `determine_target_response_language(...)` to validate transcript script alongside `stt_language`, `stt_confidence`, `language_mode`, Romanized TE/KN lexicons, and `script_plausible`.
  - When `recognition_uncertain` and `not script_plausible`, `pipeline.py` short-circuits via `clarification_gate` before calling Ollama and replies in the detected/manual language (`te`, `kn`, or `en`) asking the user to repeat clearly.
  - Filtered non-English prior history when the active turn is English and added an explicit `CURRENT TURN LANGUAGE DIRECTIVE (English)` in `saki_persona.py` plus strengthened code-mixing instructions (`te+en`, `kn+en`).
- **Benchmark-Verified Per-Language Local Ollama Routing** ([config.py](file:///c:/Users/gurus/work/saki/backend/core/config.py), [pipeline.py](file:///c:/Users/gurus/work/saki/backend/services/conversation/pipeline.py), [orchestrator.py](file:///c:/Users/gurus/work/saki/backend/services/orchestrator.py)):
  - Kept `ENABLE_TRANSLATION=false`, `PRIMARY_PROVIDER=ollama`, `ENABLE_FALLBACK=false` (100% local, zero English translation round-trip).
  - Kept `SakiModelOrchestrator` task routing for `en` (`phi3:latest` for casual chat, `qwen3:8b` for reasoning, `qwen2.5-coder:7b` for coding, `nous-hermes2:latest` for support).
  - Routed `te` / `te+en` to `SAKI_LLM_TE=gemma3:4b` and `kn` / `kn+en` to `SAKI_LLM_KN=qwen3:8b`, syncing `decision.selected_model` before prompt formatting.
- **TTS Voice & Sample-Rate Alignment** ([streaming_synthesizer.py](file:///c:/Users/gurus/work/saki/backend/services/audio/streaming_synthesizer.py), [voice.py](file:///c:/Users/gurus/work/saki/backend/routes/voice.py)):
  - Tracked actual `voice_used`, `provider`, and `sample_rate` on `AudioChunkResult` -> `TurnResult` -> `VoiceTurnResult`, and parsed the actual WAV frame rate (`22050 Hz` for `te_saki`/`kn_saki`, `24000 Hz` for `af_heart`) in `/api/voice/turn` viseme alignment instead of hardcoding `24000`.

---

## 3. Local Ollama Multilingual Benchmark Results (`scratch/ollama_multilingual_benchmark_v2.json`)

Measured locally against Ollama (`127.0.0.1:11434`) across all conversational models:

| Model | EN (`latency`, `tok/s`) | TE (`te_chars`, `kn_chars`, `latency`) | KN (`te_chars`, `kn_chars`, `latency`) | TE+EN (`te_chars`, `kn_chars`, `latency`) | KN+EN (`te_chars`, `kn_chars`, `latency`) | Verified Verdict |
|---|---|---|---|---|---|---|
| `phi3:latest` | `5.43s`, `116.3 tok/s`, clean EN | `29`, `0`, `1.02s` (`\ufffd` broken tokens) | `0`, `29`, `0.97s` (`\ufffd` broken tokens) | `27`, `0`, `0.88s` (garbled) | `0`, `30`, `0.85s` (garbled) | **Best fast casual English; unusable for TE/KN** |
| `gemma3:4b` | `11.78s`, `84.8 tok/s`, clean EN | `97`, `0`, `0.59s`, fluent | `7`, `133`, `0.77s` (**Telugu script leakage inside KN**) | `147`, `0`, `1.00s`, fluent | `5`, `57`, `0.68s` (**switched to Telugu mid-sentence**) | **Selected for `te` & `te+en` (`SAKI_LLM_TE`)** |
| `qwen3:8b` | `13.59s`, `46.7 tok/s`, clean EN | `50`, `0`, `1.91s` | `0`, `56`, `1.81s` (**clean KN, zero TE leakage**) | `49`, `0`, `1.86s` | `0`, `53`, `1.89s` (**clean KN+EN, zero TE leakage**) | **Selected for `kn` & `kn+en` (`SAKI_LLM_KN`) + EN reasoning** |
| `nous-hermes2:latest` | `17.97s`, EN | `49`, `0`, `6.37s` (unnatural phrasing) | `0`, `58`, `6.95s` (unnatural phrasing) | `44`, `0`, `6.06s` | `0`, `50`, `5.47s` | Retained for EN emotional support only |

---

## 4. End-to-End 12-Scenario Audio / Microphone Test Results (`scratch/12_case_results.json`)

Executed with `16 kHz` `SpeechSegment` buffers and `/api/voice/turn` HTTP requests against live Faster-Whisper STT, local Ollama, and local Piper/Kokoro TTS (`scratch/run_12_voice_cases.py`):

| # | Scenario | Actual Audio | ASR Detected (Conf) | Transcript | Transcript Script | Selected Pipeline Lang | Selected LLM | Final Response Lang (Script) | TTS Voice (`provider`, `SR`) |
|---|---|---|---|---|---|---|---|---|---|
| 1 | TE AUTO | `te` | `te` (`1.0`) | `namaskaram, nene sakhi, iroju, miku, yala sahain jhegarnu` | `latin` | `te` | `gemma3:4b` | `te` (`telugu`) | `te_saki` (`piper_indic_onnx`) |
| 2 | KN AUTO | `kn` | `kn` (`1.0`) | `Tamaskara nanusakhi, Indu Nima Gehge Sahaya Maadali` | `latin` | `kn` | `qwen3:8b` | `kn` (`kannada`) | `kn_saki` (`piper_indic_onnx`) |
| 3 | EN AUTO | `en` | `en` (`0.994`) | `Good morning, Sackie. Please give me two quick tips to stay focused while coding.` | `latin` | `en` | `phi3:latest` | `en` (`latin`) | `af_heart` (`kokoro`) |
| 4 | TE+EN Mixed AUTO | `te+en` | `en` (`0.824`) | `Namaskaram Saki. This Python fast API bug is giving me trouble. Vuntyum Sahayam Cheegalara.` | `latin` | `te` | `gemma3:4b` | `te` (`telugu`) | `te_saki` (`piper_indic_onnx`, `22050 Hz`) |
| 5 | KN+EN Mixed AUTO | `kn+en` | `en` (`0.447`) | `Namaskara Sahibki. This fast API project deadline is coming soon. Ivo Sahaya Mada Buhuda.` | `latin` | `kn` | `qwen3:8b` | `kn` (`kannada`) | `kn_saki` (`piper_indic_onnx`, `22050 Hz`) |
| 6 | Manual TE | `te` | `te` (`1.0`) | `namaskaram, nene sakhi, iroju, miku, yala sahain jhegarnu` | `latin` | `te` | `gemma3:4b` | `te` (`telugu`) | `te_saki` (`piper_indic_onnx`, `22050 Hz`) |
| 7 | Manual KN | `kn` | `kn` (`1.0`) | `namaskara naanu sakhi indu nima gehege sahaya madali` | `latin` | `kn` | `qwen3:8b` | `kn` (`kannada`) | `kn_saki` (`piper_indic_onnx`, `22050 Hz`) |
| 8 | Manual EN | `en` | `en` (`1.0`) | `Good morning, Sackie. Please give me two quick tips to stay focused while coding.` | `latin` | `en` | `phi3:latest` | `en` (`latin`) | `af_heart` (`kokoro`, `24000 Hz`) |
| 9 | Corrupted TE ASR | `te` | `te` (`1.0`) | `நமஸ்காரம் السلام عليكم రేను రేను రేను` | `implausible(other=20,te=12)` | `te` | `clarification_gate` | `te` (`telugu`) | `te_saki` (`piper_indic_onnx`, `22050 Hz`) |
| 10 | Corrupted KN ASR | `kn` | `kn` (`1.0`) | `नमस्कारम् ಕಾರಿಕಿಕಿಕಿಕಾ ಕಾರಿಕಿಕಿಕಿಕಾ` | `implausible(other=9,kn=24)` | `kn` | `clarification_gate` | `kn` (`kannada`) | `kn_saki` (`piper_indic_onnx`, `22050 Hz`) |
| 11 | Noisy Speech | `te+noise` | `nn` (`0.628`) | `""` | `empty` | `en` | `clarification_gate` | `en` (`latin`) | `af_heart` (`kokoro`, `24000 Hz`) |
| 12a | Switch Turn 1 (TE) | `te` | `te` (`1.0`) | `namaskaram, nene sakhi, iroju, miku, yala sahain jhegarnu` | `latin` | `te` | `gemma3:4b` | `te` (`telugu`) | `te_saki` (`piper_indic_onnx`, `22050 Hz`) |
| 12b | Switch Turn 2 (KN) | `kn` | `kn` (`1.0`) | `Tamaskara nanusakhi, Indu Nima Gehge Sahaya Maadali` | `latin` | `kn` | `qwen3:8b` | `kn` (`kannada`) | `kn_saki` (`piper_indic_onnx`, `22050 Hz`) |
| 12c | Switch Turn 3 (EN) | `en` | `en` (`0.994`) | `Good morning, Sackie. Please give me two quick tips to stay focused while coding.` | `latin` | `en` | `phi3:latest` | `en` (`latin`) | `af_heart` (`kokoro`, `24000 Hz`) |

All 12 scenarios succeeded (`success: true`, `has_audio: true`) using 100% local inference with zero translation round-trips.
