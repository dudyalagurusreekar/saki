# SAKI — CLOUD CONSENT & PRIVACY GATE REPORT (PHASE 4 & 8)

## 1. Default Policy & Fail-Closed Controls

- **Default Cloud Permission**: **`DENIED`**. Every cloud-capable turn (`LIVE_WEB`, `MAPS`, `FUTURE_EVENTS`, `LIVE_WEATHER`, `EXTERNAL_VERIFICATION`) is intercepted by [cloud_consent_gate.py](file:///c:/Users/gurus/work/saki/backend/services/cloud_consent_gate.py) before any external network socket is opened.
- **Fail-Closed Gateway Verification**: [GeminiCloudGateway.execute_approved()](file:///c:/Users/gurus/work/saki/backend/services/gemini_cloud_gateway.py) verifies `challenge.status == "APPROVED"` and refuses transmission otherwise (`CONSENT_REQUIRED`).

## 2. Consent Challenge Transparency Contract

Before any cloud call, [CloudConsentChallenge](file:///c:/Users/gurus/work/saki/backend/services/cloud_consent_gate.py#L31-L50) surfaces:
1. **`reason_local_insufficient`**: Why local Ollama / local RAG / OS clock cannot confirm the live request.
2. **`provider`**: `gemini`.
3. **`tools`**: Explicit tool list (`google_search`, `google_maps`).
4. **`transmitted_payload`**: Sanitized single-turn query only (emails, phone numbers, and secrets scrubbed via [PrivacyPolicyEngine](file:///c:/Users/gurus/work/saki/backend/core/privacy.py), updated to detect `AQ.[A-Za-z0-9._-]+` in addition to `AIzaSy...`).
5. **`excluded_data`**: Explicitly excludes `unrelated_conversation_history`, `private_durable_memory`, `raw_microphone_audio`, and `secrets_api_keys_and_local_paths`.
6. **`location_permission_required`**: Prompts the user only when location-dependent queries (e.g., `"near me"`) lack an explicit city/place name; precise coordinates are never transmitted by default.

## 3. UI & Audit Telemetry

- **Frontend Card**: [ChatWindow.tsx](file:///c:/Users/gurus/work/saki/frontend/src/components/ChatWindow.tsx) renders an interactive consent approval banner with **Approve & Search Cloud** and **Decline — Stay Local** actions routed through `POST /api/chat/cloud-consent` ([routes/chat.py](file:///c:/Users/gurus/work/saki/backend/routes/chat.py)).
- **Sanitized Audit Logs**: `saki.consent_audit` logs `provider_selection`, `consent_status`, `consent_id`, `request_id`, `capability`, `tool_used`, and `provenance` without secrets or unrelated conversation history.
- **Graceful Decline / Failure**: Declining transmits **zero bytes** externally and explains clearly in Telugu, Kannada, or English what could not be verified offline.
