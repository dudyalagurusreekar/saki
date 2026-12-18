# SAKI — Multilingual TTS Integration Report

## 1. Integrated Architecture ([tts_service.py](file:///c:/Users/gurus/work/saki/backend/services/tts_service.py), [streaming_synthesizer.py](file:///c:/Users/gurus/work/saki/backend/services/audio/streaming_synthesizer.py), [pipeline.py](file:///c:/Users/gurus/work/saki/backend/services/conversation/pipeline.py))
- Preserved `BaseTTSProvider`, `KokoroTTSProvider` (English `af_heart`, `24 kHz`), turn IDs, cancellation tokens, and browser `<audio>` + viseme contracts intact.
- Added **`IndicParlerTTSProvider(BaseTTSProvider)`** (`ai4bharat/indic-parler-tts`, `Lalitha`/`Anu`/`Mary`, `local_files_only=True` when offline, graceful `is_available() == False` when gated HuggingFace weights/auth or packages are absent).
- Upgraded **`IndicTTSProvider(BaseTTSProvider)`** from Latin transliteration into English Kokoro to a genuine 3-tier hierarchy:
  1. `IndicParlerTTSProvider` (if cached locally with accepted HF auth + dependencies),
  2. Native MIT **Piper VITS Indic ONNX** (`models/piper/te_IN-maya-medium.onnx` for `te_saki`, `kn_IN-google-medium.onnx` female speaker `sid=1 knf_00254` for `kn_saki`) via in-memory `onnxruntime` + `espeakng-loader`/`phonemizer` (`22050 Hz` PCM WAV, 0 subprocess flashes, 0 VRAM conflicts),
  3. Phonetic Kokoro fallback (`indic_kokoro`) / harmonic fallback for minimal CI environments.
- Updated **`TTSServiceManager.synthesize_response()`** to auto-detect Telugu (`\u0C00-\u0C7F`) and Kannada (`\u0C80-\u0CFF`) script across `"auto"`, `"en"`, and `"mixed"` modes cleanly.
- Updated **`StreamingAudioSynthesizer.synthesize_chunk()`** to pass `language` and route Indic/mixed sentence chunks through `tts_service.synthesize_response()` instead of bypassing directly to English `kokoro`.
- Updated **`UnifiedTurnPipeline.execute_stream()`** (`pipeline.py`) to pass `language=detected_lang` into streaming synthesis AND fixed a missing `ASSISTANT_VISEME_COMPLETED` emission on single-chunk fallback completion (`lines 1099-1108`).

## 2. Offline Integration Test Output (`scratch/verify_multilingual_tts_pipeline.py`, `task-29948`, exit `0`)
With `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`:
- `IndicParlerTTSProvider.get_status()`: `available: false` (`init_error: "parler_tts or transformers package not installed."`), zero exceptions raised.
- English (`en`): `provider="kokoro"`, `voice="af_heart"`, `sr=24000`, `dur=2.65 s`, chunk `visemes=38`.
- Telugu (`te`): `provider="piper_indic_onnx"`, `voice="te_saki"`, `sr=22050`, `dur=4.99 s`, chunk `visemes=730`.
- Kannada (`kn`): `provider="piper_indic_onnx"`, `voice="kn_saki"`, `sr=22050`, `dur=4.12 s`, chunk `visemes=72`.
- Code-mixed (`mixed`): chunk path auto-detected Telugu script -> `sr=22050`, `dur=4.13 s`, `visemes=306`; `TTSServiceManager.synthesize_response()` updated identically (`if resolved_lang in ("", "auto", "en", "mixed"):`) so direct and chunk synthesis match.
- Pre-synthesis cancellation token (`cancel_token.set()`) aborted cleanly returning `None`.
