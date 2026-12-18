# SAKI — PROVIDER ROUTING & CLOUD CONSENT ACCEPTANCE REPORT (PHASE 9 & FINAL VALIDATION)

## 1. Execution Policy & Scope Disclosure

Per safety and privacy requirements (`Default cloud permission: DENIED`; zero unapproved cloud inference), all local routing, OS clock, local RAG, capability classification, Privacy Consent Gate, safe decline (`0` outbound HTTP requests), unconfigured safe failure, secret scrubbing (`AQ.A...` & `AIzaSy...`), and native TE/KN/EN language preservation checks ran end-to-end against the real backend and local Ollama runtime. Read-only Gemini model registry connectivity returned `HTTP 200` via `x-goog-api-key` (vs `HTTP 403 ACCESS_DENIED` via `?key=`), while live Gemini `:generateContent` inference remains gated behind explicit user consent (`--approve-cloud` / **Approve & Search Cloud** button in UI).

---

## 2. Phase 9 — 12 Acceptance Scenarios Verification Matrix

| # | Scenario | Verification Path & Mode | Observed Result | Status |
|---|---|---|---|---|
| **1** | Normal question -> local LLM only | Live `chat()` (`live1`: `"Explain Python lists in one sentence."`) + `test_01` | `capability=LOCAL_KNOWLEDGE`, `requires_cloud=False`, `model=qwen2.5-coder:7b` (`"A Python list is an ordered collection..."`) | **PASS (Live)** |
| **2** | Project question -> local RAG | Live `chat()` (`live2`: `"Summarize my project architecture in this codebase"`) + `test_02` | `capability=LOCAL_RAG`, `requires_cloud=False`, `model=qwen3:8b`, grounded in local `UnifiedKnowledgeEngine` | **PASS (Live)** |
| **3** | Today's date / time -> OS clock | Real `unified_turn_pipeline.execute_sync` (`test_03` EN / TE / KN) | `capability=CAP_CURRENT_TIME`, `selected_model=local_clock`, `pending_consent=None`, returns real `2026-11-29` IST date/time across EN/TE/KN | **PASS (Live)** |
| **4** | Current news -> consent -> Google Search grounding | Real `chat()` (`test_04`: `"What is the latest AI news today?..."`) | `pending_consent.status=PENDING_CONSENT`, `provider=gemini`, `tools=["google_search"]`, PII scrubbed, history/memory/mic excluded; `x-goog-api-key` auth fix verified `HTTP 200` on model endpoint | **PASS (Gate Verified; Live Cloud Awaits Approval)** |
| **5** | Restaurant vs route vs `"near me"` -> Maps grounding | `CapabilityRouter.classify` (`test_05`) | `"Best restaurants in Bengaluru"` -> `MAPS` (`place_search`, `explicit_location=Bengaluru`, `needs_location_permission=False`); route query -> `route_planning`; `"near me"` -> `needs_location_permission=True` | **PASS (Deterministic)** |
| **6** | Future public event -> consent -> Search grounding | `CapabilityRouter.classify` (`test_06`: `"upcoming IPL cricket matches..."`) | `capability=FUTURE_EVENTS`, `requires_cloud=True`, `tools=["google_search"]` | **PASS (Deterministic)** |
| **7** | Local question with unknown answer -> honest abstention | Live `chat()` (`live3`: `"What is my private bank balance..."`) + `test_07` | `capability=CAP_UNKNOWN`, `requires_cloud=False`, `model=qwen3:8b` (`"I can’t access your private bank information..."`) | **PASS (Live)** |
| **8** | Cloud request declined -> zero external transmission | Real `chat()` -> `resolve_cloud_consent(decline)` (`test_08` + HTTP spy) | `httpx.Client` not called (`0` requests), `mode=consent_declined`, honest offline limitation message returned | **PASS (Verified)** |
| **9** | Gemini unavailable -> safe failure | Real `GeminiCloudGateway.execute_approved` (`test_09` unconfigured key) | `success=False`, `error_code=GEMINI_API_KEY_UNCONFIGURED`, `"Refusing to guess offline..."` | **PASS (Verified)** |
| **10** | Telugu live-info request -> native Telugu response | Real `chat()` + `resolve_cloud_consent(decline)` (`test_10`: `"ఈరోజు హైదరాబాద్ లో తాజా వార్తలు ఏంటి?"`) | `detected_language=te`, `target_language=te`, `LIVE_WEB`, declined answer returned strictly in Telugu (`తెలుగు`) script | **PASS (Live Pipeline)** |
| **11** | Kannada live-info request -> native Kannada response | Real `chat()` + `resolve_cloud_consent(decline)` (`test_11`: `"ಬೆಂಗಳೂರಿನಲ್ಲಿ ಇಂದಿನ ಹವಾಮಾನ ಹೇಗಿದೆ?"`) | `detected_language=kn`, `target_language=kn`, `LIVE_WEATHER`, declined answer returned strictly in Kannada (`ಕನ್ನಡ`) script | **PASS (Live Pipeline)** |
| **12** | English live-info & secret scrubbing (`AQ.A...`) | `test_08` + `test_12` (`PrivacyPolicyEngine.detect_secrets`) | English consent/decline verified + `GOOGLE_CLOUD_API_KEY` (`AQ.A...`) redacted cleanly | **PASS (Verified)** |

---

## 3. Cross-System Final Validation (Phase 6)

- **Frontend Production Build**: `cd frontend; npx tsc --noEmit && npm run build` -> Exit code `0`, `Compiled successfully in 14.8s`, `8/8` static routes compiled cleanly (`.next/` updated).
- **Backend Automated Regression Suite**: `.\venv\Scripts\python.exe -m pytest -q backend/tests/test_local_first_cloud_fallback.py backend/tests/test_telugu_kannada_input_routing.py backend/tests/test_multilingual_voice_routing.py backend/tests/test_resilience_and_search_routing.py backend/tests/test_phase8c_saki_animations.py backend/tests/test_process_supervisor.py backend/tests/test_phase3_3_streaming_audio.py backend/tests/test_provider_architecture.py`
  - Result: **`97 passed in 73.40s` (`0` failures)** covering routing, consent, TE/KN/EN inputs, STT/TTS streaming audio, avatar GLB/clips, process supervisor/startup, and provider architecture.
  - Pre-existing Note: Running `backend/tests/test_phase5_desktop_companion.py` in an earlier combined run passed all runtime checks except `test_protected_memory_invariant` (`data/memory.json` no longer matches legacy Phase 4 SHA-256 `AE8220A3...`).
- **Gemini Read-Only Probe**: `check_gemini_connectivity.py --metadata` -> `HTTP 200` on `gemini-2.5-flash` via `x-goog-api-key` header; cloud inference skipped pending `--approve-cloud`.
- **Graphify Local AST Rebuild**: `graphify update .` -> `6,374` nodes, `13,816` edges, `345` communities (`0` LLM tokens, `graphify-out/` updated).
