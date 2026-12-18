# SAKI — CENTRALIZED CAPABILITY ROUTER REPORT (PHASE 1 & 5)

## 1. Architecture Summary

Implemented deterministic centralized routing in [backend/services/capability_router.py](file:///c:/Users/gurus/work/saki/backend/services/capability_router.py) (`CapabilityRouter.classify`), integrated into [UnifiedTurnPipeline](file:///c:/Users/gurus/work/saki/backend/services/conversation/pipeline.py) without replacing `SakiModelOrchestrator`.

## 2. Supported Capability Taxonomy

| Capability Class | Cloud Required | Target Provider / Tool | Routing Criteria |
|---|---|---|---|
| `LOCAL_KNOWLEDGE` | No | `ollama` (`gemma3:4b` TE, `qwen3:8b` KN, Orchestrator EN) | Concepts, math, coding, casual conversation across TE/KN/EN/mixed |
| `LOCAL_RAG` | No | `local_rag` (`UnifiedKnowledgeEngine`) + `ollama` | Workspace/project/codebase questions, uploaded attachments, durable memory |
| `CURRENT_TIME` | No | `local_clock` (`TemporalService.get_temporal_context()`) | Today's date, current day/time in EN, Telugu (`ఈరోజు తేదీ`), Kannada (`ಇಂದಿನ ದಿನಾಂಕ`) |
| `LIVE_WEB` | Yes (Gated) | `gemini` + `google_search` | Breaking/latest news, stock prices, live scores, current officeholders |
| `MAPS` | Yes (Gated) | `gemini` + `google_maps` | Place search (`maps_mode="place_search"`) vs route directions (`maps_mode="route_planning"`) |
| `FUTURE_EVENTS` | Yes (Gated) | `gemini` + `google_search` | Upcoming matches, schedules, showtimes, ticket availability |
| `LIVE_WEATHER` | Yes (Gated) | `gemini` + `google_search` | Current weather, forecast, rain, humidity, AQI |
| `EXTERNAL_VERIFICATION` | Yes (Gated) | `gemini` + `google_search` | Official latest version/release checks, factual verification |
| `UNKNOWN` | No (Abstain) | `ollama` + honest abstention directive | Unverifiable/private secrets; refuses to guess |

## 3. Multilingual & Clock Guarantees

- Supports deterministic classification directly in Telugu (`తెలుగు`), Kannada (`ಕನ್ನಡ`), and English without translating queries into English to trigger cloud tools.
- `CURRENT_TIME` reads OS system time and configured IST timezone (`TemporalService.get_temporal_context()`), never contacting Gemini.
