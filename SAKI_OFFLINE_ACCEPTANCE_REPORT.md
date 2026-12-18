# SAKI — Full Offline Acceptance Report (Phase 6)

## 1. Offline Configuration & Dependency Footprint
- [.env](file:///c:/Users/gurus/work/saki/.env) & [config.py](file:///c:/Users/gurus/work/saki/backend/core/config.py): Configured `LOCAL_ONLY_MODE=true`, `ALLOW_CLOUD_FALLBACK=false`, `FALLBACK_PROVIDER=none`, `ENABLE_FALLBACK=false`, `SEARCH_PROVIDER=none`, `ENABLE_GEMINI_SEARCH=false`, `ENABLE_TRANSLATION=false`, `TRANSLATION_MODEL=gemma3:4b`, `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`.
- **Zero Extra Pip Dependencies Required for Verified Local Stack**: Native Telugu (`te_IN-maya-medium.onnx`, `te_IN-padmavathi-medium.onnx`) and Kannada (`kn_IN-google-medium.onnx`) neural synthesis run in-memory using already-installed `onnxruntime`, `espeakng-loader`, and `phonemizer`; ASR uses cached `Systran/faster-whisper-*`; English TTS uses `models/kokoro/kokoro-v1.0.onnx`.
- **Frontend Production Build**: Rebuilt cleanly via `npm --prefix frontend run build` (`task-29978`, exit code `0`).

## 2. Live Offline End-to-End Acceptance Run (`scratch/test_offline_e2e_acceptance.py`, `task-30014`, exit `0`)
With `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`, `LOCAL_ONLY_MODE=true`, supervised FastAPI (`127.0.0.1:8261`), Next.js production server (`127.0.0.1:3261`), and local Ollama (`127.0.0.1:11434`):

- **External Network Isolation**: `external_requests = []` (`0` non-loopback requests observed from browser across `/avatar` load and WebAudio execution).
- **Multilingual Live Turn Results (Ollama + Local TTS + Visemes + Browser Playback)**:

| Lang | Unified `turn_id` | SSE `audio_chunks` | `viseme_events` | 1st WAV Size | Browser `<audio>` Duration | `playStarted` | `elCurrent` / `ctxTime` |
|---|---|---:|---:|---:|---:|---|---|
| `en` | `turn_13c8d0f69782` | `2` | `49` | `36908 B` | `0.768 s` | `true` | `0.074 s` / `0.171 s` |
| `te` | `turn_1a64920d8140` | `3` | `780` | `113196 B` | `2.566 s` | `true` | `0.081 s` / `0.200 s` |
| `kn` | `turn_e2db36e622f5` | `3` | `113` | `119340 B` | `2.705 s` | `true` | `0.090 s` / `0.141 s` |
| `mixed` | `turn_4fa38054152a` | `3` | `114` | `158252 B` | `3.587 s` | `true` | `0.071 s` / `0.200 s` |

- **Barge-In & Persistence**: `/api/voice/stop` returned `HTTP 200`; `/api/memory` returned `HTTP 200`; `data/memory.json` valid JSON structure verified intact; production GLB [saki_avatar.glb](file:///c:/Users/gurus/work/saki/frontend/public/models/saki_avatar.glb) verified untouched (`SHA-256 = E3B051D149C87DB5665450CD091DCACA7A0EDFCF1AA00E3BE1A026A4B1E2F74A`).

## 3. Clear Honest Scope & Gated Model Boundaries
- **Tested & Verified 100% Offline**: Local Ollama (`gemma3:4b`, `qwen3:8b`, `phi3:latest`), `faster-whisper` (`tiny`, `base`, `small`), `Kokoro-82M` EN TTS, MIT Piper Indic ONNX TE/KN TTS, popup-free Windows Process Supervisor + rotating logs, Three.js chair sitting & reversal physics, and browser `<audio>` playback.
- **Not Yet Tested Offline (Gated HF Auth Blocker)**: `ai4bharat/indic-parler-tts` (`apache-2.0`, `3.76 GB`) and `ai4bharat/indic-conformer-600m-multilingual` (`mit`, `2.56 GB`) returned `HTTP 401: Unauthorized` because no `HF_TOKEN` is authenticated on this host (`HF token present: False`). Production adapters (`IndicParlerTTSProvider`) and fallback hooks are implemented cleanly and ready once the user accepts HF license terms and authenticates `HF_TOKEN`.
- **Pre-Existing Hash Test Note**: Legacy tests checking `AE8220A3...08799` on `data/memory.json` fail because `data/memory.json` had already been appended prior to this session (`903DEF42...15A2` at initial resume check `task-29555`) and continues updating when live chat turns run.
