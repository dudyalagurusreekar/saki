# SAKI — Local Ollama LLM & Multilingual Language Benchmark Report

## 1. Local-Only Architecture & Cloud Fallback Removal
Refactored default backend inference & search routing so Saki runs strictly on local Ollama without automatic Gemini API fallbacks or cloud escalation:
- [config.py](file:///c:/Users/gurus/work/saki/backend/core/config.py): Set offline-first defaults `LOCAL_ONLY_MODE=True`, `ALLOW_CLOUD_FALLBACK=False`, `FALLBACK_PROVIDER="none"`, `ENABLE_FALLBACK=False`, `ENABLE_GEMINI_SEARCH=False`, `SEARCH_PROVIDER="none"`, and `ENABLE_TRANSLATION=False` (retaining env overrides for explicit opt-in testing).
- [manager.py](file:///c:/Users/gurus/work/saki/backend/services/providers/manager.py): Updated `LLMProviderManager` defaults and `stream_generate` failure message for strict local-only mode without mentioning or attempting Gemini fallback.
- [gemini_escalation.py](file:///c:/Users/gurus/work/saki/backend/services/gemini_escalation.py): Gated `should_escalate` and `escalate_to_gemini` cleanly on `LOCAL_ONLY_MODE` / `ALLOW_CLOUD_FALLBACK`.
- [web_controller.py](file:///c:/Users/gurus/work/saki/backend/services/web_controller.py): Added explicit offline gate in `WebIntelligenceController.execute` returning `OFFLINE_DISABLED` when `LOCAL_ONLY_MODE=True` or `SEARCH_PROVIDER="none"` without invoking Gemini/DuckDuckGo/Nominatim.
- [pipeline.py](file:///c:/Users/gurus/work/saki/backend/services/conversation/pipeline.py):
  - Retained full local memory retrieval (`canary_memory_manager`), response planning, grounding guardrails, and honest structured fallback reporting.
  - Routed native non-English / code-mixed turns (`detected_lang in ("te", "kn", "mixed")`) directly to `gemma3:4b` (`TRANSLATION_MODEL`) without triple-roundtrip English translation when `ENABLE_TRANSLATION=False`, preserving real-time streaming chunk synthesis (`stream_tts_during_gen`).

## 2. Live Local Ollama Multilingual Benchmark (`scratch/benchmark_ollama_langs.py`)
Measured against local Ollama daemon (`http://127.0.0.1:11434/api/chat`, `think=False`, `num_predict=140`, models unloaded cleanly between runs via `keep_alive=0`):

| Model | Language | Status | Total Latency (s) | Model Load (ms) | Generation Speed (tok/s) | Qualitative Fluency Assessment |
|---|---|---|---:|---:|---:|---|
| **`gemma3:4b`** | `en` (cold) | OK | `23.29` | `9113.9` | `90.81` | Warm, natural, accurate 2-sentence answer |
| **`gemma3:4b`** | `te` (warm) | OK | **`0.47`** | `17.9` | **`97.82`** | Fluent, grammatical natural Telugu (`వ్యాయామం... ఆరోగ్యకరమైన ఆహారం`) |
| **`gemma3:4b`** | `kn` (warm) | OK | **`0.36`** | `14.9` | **`98.44`** | Clean natural Kannada (`ಬೆಳಗ್ಗೆ ವ್ಯಾಯಾಮ ಮಾಡಿ ಮತ್ತು ಶುದ್ಧವಾದ ನೀರು ಕುಡಿಯಿರಿ`) |
| **`gemma3:4b`** | `mixed` (Tenglish, warm) | OK | **`0.36`** | `11.1` | **`98.69`** | Understood Tenglish intent cleanly and responded naturally |
| **`qwen3:8b`** | `en` (cold) | OK | `10.81` | `10018.4` | `53.63` | Clear, accurate English study advice |
| **`qwen3:8b`** | `te` (warm) | OK | `1.14` | `25.5` | `61.27` | Concise valid Telugu |
| **`qwen3:8b`** | `kn` (warm) | OK (Failed content) | `1.64` | `19.8` | `61.38` | Semantic hallucination (`ಊಟದ ನಂತರ ನಿಮ್ಮ ಬೆನ್ನ ಮೇಲೆ ಸ್ಪಿನ್ ಮಾಡಿ...` — nonsensical off-topic reply) |
| **`qwen3:8b`** | `mixed` (warm) | OK (Weak) | `0.70` | `13.9` | `62.96` | Echoed user Tenglish line verbatim before answering |
| **`phi3:latest`** | `en` (cold) | OK | `5.48` | `5031.7` | `124.64` | Fast, clear English response |
| **`phi3:latest`** | `te` (warm) | Broken output | `1.26` | `20.9` | `122.48` | Degenerate repetitive Telugu fragments |
| **`phi3:latest`** | `kn` (warm) | Broken output | `1.28` | `10.0` | `124.30` | Repetitive broken Kannada words |
| **`phi3:latest`** | `mixed` (warm) | Broken output | `0.34` | `13.4` | `134.54` | Broken word fragments (`Saki chestunnav. Ii, Saki nuvvu.`) |

## 3. Architectural Takeaway
- **`gemma3:4b` is the clear native multilingual winner** on this hardware (`~3.34 GB` footprint vs `5.23 GB` for `qwen3:8b`): ~`98 tok/s`, `<0.5s` warm reply latency, clean Telugu and Kannada without triple-roundtrip translation overhead, and leaves `~4.5 GB` VRAM headroom on the 8 GB RTX 5060 GPU for speech components.
- **`phi3:latest`** remains usable only for fast casual English turns; routing Telugu, Kannada, and code-mixed turns (`detected_lang in ("te", "kn", "mixed")`) away from `phi3`/`qwen3` onto `gemma3:4b` eliminates Kannada hallucinations and Telugu script corruption.
