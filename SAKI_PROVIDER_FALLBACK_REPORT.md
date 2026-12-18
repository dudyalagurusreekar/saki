# SAKI — PROVIDER FALLBACK & TELEMETRY REPORT

## 1. Root Cause Found & Fixed

- `.env` previously had `ENABLE_FALLBACK=false`, `LOCAL_ONLY_MODE=true`, and `ALLOW_CLOUD_FALLBACK=false`. Because `LLMProviderManager.is_cloud_fallback_permitted()` enforces all three flags before `PRIVACY_MODE`, Gemini fallback remained permanently disabled at runtime even with `PRIMARY_PROVIDER=ollama`, `FALLBACK_PROVIDER=gemini`, `PRIVACY_MODE=MEDIUM`, and `GEMINI_API_KEY` present.
- `.env` is now updated to `ENABLE_FALLBACK=true`, `LOCAL_ONLY_MODE=false`, and `ALLOW_CLOUD_FALLBACK=true` while keeping `PRIMARY_PROVIDER=ollama` (local-first).
- `backend/services/ai_service.py` contained an orphaned dead `def stream_model(...)` definition above `STREAM_ERROR_PREFIX`. That stub was removed and the active `stream_model(...)` now forwards `request_id` and `selection_reason`.
- `backend/services/providers/manager.py` skipped `fallback.circuit_breaker.allow_request()` inside `generate()` and did not record unified request-level routing traces across `generate()` and `stream()`.

---

## 2. Per-Request Telemetry Implementation

Every `LLMProviderManager.generate()` and `LLMProviderManager.stream()` execution now records a structured trace dictionary (logged to `saki.provider_telemetry` as JSON and retained in `provider_manager.get_status()["recent_traces"]` up to 50 entries, exposed at `/api/brain/status` under `provider_status.recent_traces`):

| Field | Description |
| :--- | :--- |
| `request_id` | Turn / request correlation ID |
| `mode` | `generate` or `stream` |
| `selected_provider` | Configured primary provider (`ollama`) |
| `selected_model` | Routed model (e.g., `phi3:latest`, `qwen3:8b`, `gemini-2.5-flash`) |
| `selection_reason` | Orchestrator routing reason (`RoutingDecision.reason` or default) |
| `local_start` / `local_end` | UTC ISO-8601 timestamps bracketing local Ollama attempt (`null` if circuit open) |
| `fallback_trigger` | `none` or categorized trigger (`primary_ollama_timeout`, `primary_ollama_circuit_open`, etc.) |
| `gemini_invoked` | Boolean indicating whether cloud fallback ran |
| `gemini_status` | `not_invoked`, `success`, `circuit_open`, `timeout`, quota/auth/offline category |
| `final_provider` | `ollama`, `gemini`, or `none` |
| `total_latency_ms` | End-to-end provider call duration in ms |

Sensitive values (API keys, auth headers, prompts, conversation contents, raw URLs/errnos) are excluded from traces and sanitized in user-facing error strings.

---

## 3. Web Search vs. Gemini LLM Fallback Boundary

- **Cloud LLM fallback (`GeminiProvider`) does NOT itself grant live web search during plain fallback inference.**
- Live web information requests (e.g., restaurant queries such as Tumakuru biryani) are handled explicitly by `SakiModelOrchestrator.classify_request()` -> `action_engine.decide_action()` -> `UnifiedTurnPipeline` Step 5B (`WebIntelligenceController` / `ResearchPlanner` / `BrowserController` / `GeminiSearchProvider`), governed separately by `SEARCH_PROVIDER=hybrid` and `ENABLE_WEB_INTELLIGENCE`.
- When external network access is unavailable (such as inside an offline host or restricted sandbox), DuckDuckGo/Gemini search returns insufficient evidence cleanly without fabricating synthetic search results.

---

## 4. Verification Results

- **Mocked Provider & Telemetry Suites (`task-26356`)**: `backend/tests/test_provider_architecture.py` (18/18 tests) and `backend/tests/test_resilience_and_search_routing.py` (12/12 tests) **PASSED**.
  - Verified Ollama healthy, Ollama offline/timeout -> Gemini fallback, Gemini HTTP 429 quota & DNS sanitization, circuit breaker enforcement on both primary and fallback, `LOCAL_ONLY_MODE=true` block, token budget history trimming, and structured trace assertions.
- **In-Process Route & Spoken-WAV Telemetry Probe (`task-26476`, offline sandbox)**:
  - `GET /api/brain/status`: `primary_provider="ollama"`, `fallback_provider="gemini"`, `fallback_enabled=true`, `cloud_fallback_permitted=true`.
  - Spoken turn through `UnifiedTurnPipeline` inside offline sandbox recorded trace: `selected_provider="ollama"`, `selected_model="phi3:latest"`, `fallback_trigger="primary_ollama_service offline or unreachable"`, `gemini_invoked=true`, `gemini_status="service offline or unreachable"`, `final_provider="none"`, `total_latency_ms=552.27`.
- **Live Network Ollama + Gemini Cloud Fallback outside Sandbox**: `NOT VERIFIED` in this session because the agent terminal sandbox blocks outbound sockets (`WinError 10013`). Verify on the host terminal with live network/Ollama running.
