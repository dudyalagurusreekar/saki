# SAKI — Local Privacy Audit & Offline Migration Plan

## 1. Executive Summary
Audited the full Saki workspace (`frontend/src`, `backend/`, root launch/CLI scripts, and storage backends) for external network calls, cloud AI/search/speech SDKs, telemetry/analytics, remote fonts/assets, and persistence mechanisms.

- **Zero Browser Telemetry / Remote Fonts / External SaaS Databases**: `frontend/src/**`, `frontend/next.config.ts`, `frontend/package.json`, and `frontend/src/app/layout.tsx` contain zero Supabase, Firebase, Google Analytics, Sentry, remote Google Fonts CDN loads, or third-party trackers. All frontend network traffic targets loopback (`127.0.0.1:8000` / `localhost:8000` and `/api/*` rewrite).
- **Local Memory Engine Already Uses SQLite + Local Embeddings**: `backend/services/memory/connection.py`, `repository.py`, and `embeddings/ollama_embedding.py` implement local SQLite storage with WAL mode, FTS5 full-text search, and local Ollama vector embeddings (`http://localhost:11434/api/embeddings` / `/api/embed`). Legacy `data/memory.json` remains preserved alongside SQLite.
- **Identified Cloud/External Surfaces Requiring Local-First Hardening**: Automatic Gemini cloud LLM fallback, Gemini Search grounding, cloud Gemini escalation/search triggers, public web scrapers (DuckDuckGo/Nominatim/Wikipedia), NewsAPI, legacy CLI Google Speech recognition (`chat.py`), and unpinned HuggingFace Hub downloads when `HF_HUB_OFFLINE` is unset.

## 2. Exact External Endpoints, SDKs & Data-Flow Inventory

| Component | File / Location | Target Endpoint or SDK | Current Behavior | Target Offline State |
|---|---|---|---|---|
| **Cloud LLM Inference** | `backend/services/providers/gemini_provider.py` (`GEMINI_REST_ENDPOINT`, `GEMINI_STREAM_ENDPOINT`) | `https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent` & `:streamGenerateContent` | Used as fallback when `PRIMARY_PROVIDER="ollama"` fails (`FALLBACK_PROVIDER="gemini"`, `ALLOW_CLOUD_FALLBACK="true"` defaults) | Disabled by default (`LOCAL_ONLY_MODE=True`, `ALLOW_CLOUD_FALLBACK=False`, `FALLBACK_PROVIDER="none"`) |
| **Cloud Search Grounding** | `backend/services/gemini_search.py` | `https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent`, `https://www.google.com/search?q=...` | Invoked when `ENABLE_GEMINI_SEARCH=True` or `SEARCH_PROVIDER="hybrid"` | Disabled in offline local-only mode (`ENABLE_GEMINI_SEARCH=False`) |
| **Cloud Escalation** | `backend/services/gemini_escalation.py`, `search.py` | `google.generativeai` SDK | Optional Gemini verification/escalation | Blocked/no-op when `LOCAL_ONLY_MODE=True` |
| **Public Web Search** | `backend/services/world_access_manager.py`, `backend/services/web_controller.py`, `backend/services/conversation/pipeline.py` | `html.duckduckgo.com`, `lite.duckduckgo.com`, `api.duckduckgo.com`, `nominatim.openstreetmap.org/search`, `en.wikipedia.org/w/api.php` | Live public web lookup for fresh facts/places when `SEARCH_PROVIDER` allows | Bypassed cleanly with explicit local-offline accuracy notice when local-only mode is active |
| **News Lookup** | `backend/services/news.py`, `backend/news.py` | `https://newsapi.org/v2/top-headlines` | External NewsAPI HTTP call | Disabled unless user opts into online web tools |
| **Legacy Voice CLI** | `chat.py:48` | `r.recognize_google(audio)` (`SpeechRecognition`) | Legacy CLI Google Speech web API | Replaced / gated by local `FasterWhisperSTTProvider` |
| **Model Hub Fetching** | `backend/services/stt_service.py` (`FasterWhisperSTTProvider`), TTS / Transformers | HuggingFace Hub HTTPS downloads | Checks/fetches remote weights when uncached | Pre-cached locally + enforce `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`, `local_files_only=True` |
| **Local LLM & Embeddings** | `backend/services/providers/ollama_provider.py`, `backend/services/memory/embeddings/ollama_embedding.py` | `http://localhost:11434` (Ollama local server) | Local loop-back inference (`gemma3:4b`, `qwen2.5-coder:7b`, `qwen3:8b`, `nous-hermes2`, `phi3`) | **Retained** as primary offline engine |
| **Frontend UI & Avatar** | `frontend/next.config.ts`, `frontend/src/lib/api.ts`, `SakiAvatarViewport.tsx`, `SakiVoicePlayer.ts` | `http://127.0.0.1:8000`, `http://localhost:8000` | Localhost-only HTTP/SSE/WebSocket & static `.glb` assets | **Retained** strictly localhost-only |

## 3. Offline Runtime Data Flow Diagram

```
[User Browser (127.0.0.1:3000)]
   |-- Mic Audio (PCM/WebM) --> [FastAPI (127.0.0.1:8000)]
   |                               |-- VAD (Silero local ONNX)
   |                               |-- Local ASR (faster-whisper / cached weights, local_files_only=True)
   |                               |-- Local Orchestrator + Language Policy (TE/KN/EN/Code-Mixed)
   |                               |-- Memory Retrieval (Local SQLite WAL+FTS5 + Local Embeddings)
   |                               |-- Local LLM (Ollama 127.0.0.1:11434, NO Gemini fallback)
   |                               |-- Local TTS (Kokoro / Piper / cached Indic-Parler-TTS)
   |<-- Audio (WAV/MP3) + VisemeTrajectory + TurnID ---|
   |-- Browser <audio> Playback + Lip-Sync Morphs + Chair State Machine (saki_avatar_candidate.glb)
```

*External Cloud Gate*: `LOCAL_ONLY_MODE=True`, `ALLOW_CLOUD_FALLBACK=False`, `FALLBACK_PROVIDER="none"`, `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1` -> zero outbound internet sockets.

## 4. Safe Migration Plan (Zero Data Loss)
1. **Preserve Existing Data**: Leave `data/memory.json` and SQLite database files strictly intact; keep dual-read / non-destructive persistence so zero conversation history or preferences are deleted.
2. **Default Offline Policy (Phase 4)**: Update default runtime settings in `backend/core/config.py` and `LLMProviderManager` / `web_controller.py` / `gemini_escalation.py` / `pipeline.py` so automatic Gemini calls & unrequested web calls are disabled by default unless explicitly opted in via environment flags, while keeping clear structured uncertainty responses when web evidence is unavailable offline.
3. **Local Multilingual Voice Stack (Phases 2 & 3)**: Benchmark local ASR (`faster-whisper` vs candidate IndicConformer) and local multilingual TTS (`ai4bharat/indic-parler-tts` vs `KokoroTTSProvider`), cache all approved weights locally, and pin offline environment variables (`HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`).
4. **Offline Network Acceptance Gate (Phase 6)**: Capture Playwright + backend socket/request logs verifying 100% loopback (`127.0.0.1`/`localhost`) traffic across Telugu, Kannada, English, and code-mixed conversations with avatar chair sitting and interruption.
