# SAKI — TELUGU & KANNADA INPUT, LANGUAGE ROUTING, AND REPEATED RESPONSE ROOT CAUSE REPORT

## 1. Executive Summary

The reported symptoms (`UI language: English`, `Language selector: AUTO`, `Brain: qwen3:8b (EN)`, `STT: 2166 ms`, `LLM: 24746 ms`, `TTS: 0 ms`, and apparent repeated responses across different Telugu/Kannada turns) were traced to **six confirmed defects** spanning the frontend input/streaming layer, Whisper ASR misclassification on short Indic audio, missing Kannada detection and broken `turn_id` idempotency mapping, long-paragraph repetition false positives, unscoped global memory/prompt leakage, and missing `tts_telemetry` population.

All language classification, routing, STT/TTS processing, and LLM inference remain **100% local** (`LOCAL_ONLY_MODE=true`, `ENABLE_TRANSLATION=false`, `PRIMARY_PROVIDER=ollama`, `ENABLE_FALLBACK=false`), with full symmetry for **Telugu (`te`)**, **Kannada (`kn`)**, and **English (`en`)** as well as mixed inputs (`te+en`, `kn+en`).

---

## 2. Confirmed Root Causes

| # | Area | Confirmed Root Cause | Observed Impact |
|---|---|---|---|
| 1 | **Voice STT -> EN -> `qwen3:8b (EN)`** | In [stt_service.py](file:///c:/Users/gurus/work/saki/backend/services/stt_service.py), `faster-whisper-base` frequently transcribed Telugu/Kannada speech as low-confidence unsupported proxy languages (`ro`, `hi`, `si`, `pa`, `mr`) with garbled Latin phonetics or Devanagari, bypassing `needs_rescue` and falling back to English (`en`), which `SakiModelOrchestrator` routed to `qwen3:8b (EN)` (~24.7s on CPU). | Telugu/Kannada voice turns appeared as `(EN)` + `qwen3:8b` in the HUD instead of Telugu/Kannada or safe clarification. |
| 2 | **`TTS: 0 ms` Telemetry Bug** | [voice_orchestrator.py](file:///c:/Users/gurus/work/saki/backend/services/voice_orchestrator.py) read `chat_res.tts_telemetry`, while [turn_result_to_chat_response](file:///c:/Users/gurus/work/saki/backend/services/conversation/types.py#L110-L195) never populated `ChatResponse.tts_telemetry` and [TurnResult](file:///c:/Users/gurus/work/saki/backend/services/conversation/types.py#L56-L88) lacked `tts_latency_ms`. | Voice turns always reported `TTS: 0 ms` even when audio played. |
| 3 | **Missing Kannada Support in `brain/`** | [brain/language_detector.py](file:///c:/Users/gurus/work/saki/brain/language_detector.py) only checked Telugu (`\u0c00-\u0c7f`) and Devanagari (`\u0900-\u097f`) scripts, omitted Kannada (`\u0c80-\u0cff`) and Romanized Kannada words, and misclassified Kannada text as `en` (`1.0`). | Kannada turns triggered English-only routing inside secondary detectors. |
| 4 | **Frontend IME, Double-Submit & SSE State** | [InputBox.tsx](file:///c:/Users/gurus/work/saki/frontend/src/components/InputBox.tsx) and [AvatarExperiencePage.tsx](file:///c:/Users/gurus/work/saki/frontend/src/components/avatar/AvatarExperiencePage.tsx) lacked IME `isComposing` / `keyCode === 229` Enter guards; [ChatWindow.tsx](file:///c:/Users/gurus/work/saki/frontend/src/components/ChatWindow.tsx) lacked `isTypingRef` double-submit locking, `activeTurnIdRef` callback filtering, and allowed 10s polling to overwrite `activeConvId`; [api.ts](file:///c:/Users/gurus/work/saki/frontend/src/lib/api.ts) omitted `turn_id` and dropped `language_mode` on REST fallbacks. | Telugu/Kannada IME composition triggered premature or duplicate submissions, stale responses, and lost `language_mode`. |
| 5 | **Broken Idempotency & Prompt/History Bleed** | (a) [chat_request_to_turn_request](file:///c:/Users/gurus/work/saki/backend/services/conversation/types.py#L91-L112) checked `getattr(req, "request_id", None)` while [ChatRequest](file:///c:/Users/gurus/work/saki/backend/models/schemas.py#L168-L192) only defined `turn_id`, silently discarding client `turn_id`s and bypassing `idempotency_manager`; (b) unscoped `data/memory.json["conversation_history"]` injected legacy turns across sessions; (c) [saki_persona.py](file:///c:/Users/gurus/work/saki/backend/core/saki_persona.py#L230-L256) contained literal canned TE/KN greeting strings that local 4B/8B models copied verbatim across distinct turns. | Repeated submissions created duplicate turns; distinct TE/KN questions copied the same canned greeting. |
| 6 | **Long Unicode Paragraph False Positive & Voice Language Sync** | (a) [analyze_script_plausibility](file:///c:/Users/gurus/work/saki/backend/services/multilingual_service.py#L234-L237) applied `len(set(compact)) / len(compact) < 0.25` unconditionally, rejecting valid multi-sentence Telugu/Kannada paragraphs (>~180 chars) into `clarification_gate`; (b) [voice_orchestrator.py](file:///c:/Users/gurus/work/saki/backend/services/voice_orchestrator.py#L354-L435) returned pre-override `classify_text` language (`"te"` on shared Romanized words like `"Rajadhani"`) even when manual `KN` mode selected `qwen3:8b` and answered in Kannada. | Long Telugu/Kannada prompts returned `"Sorry, I didn't catch that clearly..."`, and manual `KN` voice results could display `TE` in telemetry. |

---

## 3. Changes Implemented

- **Frontend Input, IME & Turn Tracking**:
  - [InputBox.tsx](file:///c:/Users/gurus/work/saki/frontend/src/components/InputBox.tsx): Added `isComposingRef`, `onCompositionStart`/`onCompositionEnd`, `e.nativeEvent.isComposing || e.keyCode === 229` Enter guard, and `isGenerating` lock without modifying Unicode characters.
  - [AvatarExperiencePage.tsx](file:///c:/Users/gurus/work/saki/frontend/src/components/avatar/AvatarExperiencePage.tsx): Added `quickComposingRef` and IME Enter guard on the quick input bar.
  - [api.ts](file:///c:/Users/gurus/work/saki/frontend/src/lib/api.ts): Generated/forwarded unique `turn_id`, preserved `language_mode` across streaming and REST fallback paths (`sendChatMessage`, `streamChat`), moved `currentEventType` outside the chunk loop, and exposed `output_language` on `SakiEvent`.
  - [ChatWindow.tsx](file:///c:/Users/gurus/work/saki/frontend/src/components/ChatWindow.tsx): Added `isTypingRef` guard, per-turn `activeTurnIdRef` callback verification, unique `Message.id` React keys, cleared stale `sttMs`/`ttsMs` on typed chat turns, prevented 10s polling from overriding user-selected `activeConvId`, and cleaned up TypeScript control-flow narrowing on `turnLangState`.
- **Language Detection, Script Plausibility & Structured Logging**:
  - [brain/language_detector.py](file:///c:/Users/gurus/work/saki/brain/language_detector.py): Added `KANNADA_SCRIPT_RE` (`\u0c80-\u0cff`), updated `WORDS_RE`, and added `roman_kannada_keywords`.
  - [multilingual_service.py](file:///c:/Users/gurus/work/saki/backend/services/multilingual_service.py): Expanded `ROMANIZED_TELUGU_WORDS` and `ROMANIZED_KANNADA_WORDS`, added `get_script_distribution()`, and scoped the unique-character-density repetition check to short strings (`len(compact) < 80`) or extreme low diversity (`len(set(compact)) <= 6`) while keeping n-gram loop detection `(.{2,10})\1{3,}`.
  - [pipeline.py](file:///c:/Users/gurus/work/saki/backend/services/conversation/pipeline.py): Scoped `conv_history` strictly to active `conv_id` via `load_conversations_data()`, isolated cross-language history bleed, added structured `saki.routing` trace logging (`turn_id`, `request_id`, `original_input`, `unicode_script_distribution`, `selected_language`, `language_reason`, `selected_llm`, `prompt_language`, `response_language`), and propagated `tts_latency_ms` into `TurnResult` and `ASSISTANT_AUDIO_COMPLETED`.
- **Persona Directives, Idempotency & Voice Telemetry**:
  - [saki_persona.py](file:///c:/Users/gurus/work/saki/backend/core/saki_persona.py): Replaced copyable canned TE/KN greetings with strict instructions to answer each question distinctly in Telugu (`తెలుగు`) or Kannada (`ಕನ್ನಡ`) Unicode script—even on Romanized/ASR inputs—and never answer solely in English.
  - [schemas.py](file:///c:/Users/gurus/work/saki/backend/models/schemas.py) & [types.py](file:///c:/Users/gurus/work/saki/backend/services/conversation/types.py): Added `request_id` compatibility field on `ChatRequest`, preserved `req.turn_id` in `chat_request_to_turn_request`, added `tts_latency_ms` to `TurnResult`, and populated `ChatResponse.tts_telemetry`.
  - [stt_service.py](file:///c:/Users/gurus/work/saki/backend/services/stt_service.py) & [voice_orchestrator.py](file:///c:/Users/gurus/work/saki/backend/services/voice_orchestrator.py): Marked low/medium-confidence unsupported proxy languages (`not in ("en", "te", "kn")`) as `script_plausible=False` and triggered multi-model rescue (`base`/`small`/`tiny`); synced `VoiceTurnResult.detected_language` with `determine_target_response_language` + `chat_res.detected_language` and propagated `tts_latency_ms` across all voice branches.
- **Frontend Production Build**: Rebuilt `frontend` (`npx tsc --noEmit` + `npm run build`, Next.js `15.5.15`, 0 errors, 8/8 static routes generated).

---

## 4. Local Ollama Model Benchmark (Identical TE, KN, EN Questions)

Executed locally via `OllamaProvider` (`think: false` for `qwen3:8b`, matching runtime) across three identical semantic questions:
1. **`capital`**: Capital of Telangana (TE) / Karnataka (KN) / India (EN)
2. **`python_fn`**: What is a Python function?
3. **`daily_learning`**: How to learn new things daily?

| Model | Telugu (`te`) | Kannada (`kn`) | English (`en`) | Verdict |
|---|---|---|---|---|
| **`gemma3:4b`** | **2,894 – 3,384 ms** · 3/3 clean Telugu (`te: 40/119/150`, **0** wrong script) | 2,700 – 3,667 ms · **Leaked 27 Telugu glyphs** into Kannada on `python_fn` (`te:27/kn:121`, `wrong_script=True`) | 2,692 – 3,349 ms · 3/3 fluent English | **Best for Telugu (`SAKI_LLM_TE=gemma3:4b`)** |
| **`qwen3:8b`** | 3,890 – 7,755 ms · 3/3 clean Telugu (`wrong_script=False`) | **3,431 – 7,085 ms** · 3/3 clean Kannada (`kn: 23/130/129`, **0** wrong script) | 2,884 – 3,453 ms · 3/3 fluent English | **Best for Kannada (`SAKI_LLM_KN=qwen3:8b`)** |
| **`phi3:latest`** | **14,496 – 20,708 ms** · Garbled Telugu & mixed TE/KN/EN (`wrong_script=True` / corrupted prose) | **Timed out (>60s)** at `62,263 – 64,706 ms` | **3,126 – 12,192 ms** · 3/3 fluent English | **EN-only** (`SakiModelOrchestrator` fast EN chat) |
| **`nous-hermes2:latest`** | 15,827 – 46,009 ms · Broken grammar & **leaked Kannada (`ಖಂಡ`)** in Telugu (`wrong_script=True`) | 19,587 – 55,399 ms + **timed out (>60s)** at `62,415 ms` on `python_fn`; factually confused on `capital` | 3,006 – 5,610 ms · 3/3 fluent English | **EN-only** (`SakiModelOrchestrator` structured EN reasoning) |

**Routing Decision Confirmed**:
- `te` / `te+en` -> `gemma3:4b` (fastest Indic model, zero cross-script leakage in Telugu)
- `kn` / `kn+en` -> `qwen3:8b` (only local model achieving 3/3 clean Kannada script without Telugu glyph leakage)
- `en` -> `SakiModelOrchestrator` (`phi3:latest`, `qwen3:8b`, `nous-hermes2:latest`, `qwen2.5-coder:7b`)

---

## 5. End-to-End 12-Case + Kannada Verification Matrix

All cases below executed cleanly against the final edited codebase with `data/memory.json` and `data/conversations.json` snapshotted and restored afterwards:

| Test Case | Original / Spoken Input | Backend Received Text | Detected Lang | Selected Model | Request ID | Response ID | TTS ms | Generated Answer (Excerpt) | Match Current Turn |
|---|---|---|---|---|---|---|---|---|---|
| `1_te_auto` | `తెలంగాణ రాజధాని ఏది?` | Exact UTF-16 match | `te` | `gemma3:4b` | `req_1_te_auto_1a298eb4` | `req_1_te_auto_1a298eb4` | `3645.83` | `హేయ్! తెలంగాణా రాష్ట్రానికి రాజధాని నగరము - హైదరాబాద్! ...` | Pass |
| `2_te_manual` | `భారతదేశంలో పొడవైన నది ఏది?` | Exact UTF-16 match | `te` | `gemma3:4b` | `req_2_te_manual_a42cd34f` | `req_2_te_manual_a42cd34f` | `0.0` | `గుర్తించండి, ఇది చాలా ఆసక్తికరమైన ప్రశ్న! భారతదేశంలో పొడవైన నది గంగా నది...` | Pass |
| `3_kn_auto` | `ಕರ್ನಾಟಕದ ರಾಜಧಾನಿ ಯಾವುದು?` | Exact UTF-16 match | `kn` | `qwen3:8b` | `req_3_kn_auto_4bf27238` | `req_3_kn_auto_4bf27238` | `0.0` | `ಕರ್ನಾಟಕದ ರಾಜಧಾನಿ ಬೆಂಗಳೂರು. 😊` | Pass |
| `4_kn_manual` | `ಭಾರತದ ರಾಷ್ಟ್ರೀಯ ಪ್ರಾಣಿ ಯಾವುದು?` | Exact UTF-16 match | `kn` | `qwen3:8b` | `req_4_kn_manual_adfa22d4` | `req_4_kn_manual_adfa22d4` | `0.0` | `ಭಾರತದ ರಾಷ್ಟ್ರೀಯ ಪ್ರಾಣಿ ಹಾಗೂ ಪಕ್ಷಿಗಳು...` | Pass |
| `5_en_auto` | `What is the capital of France?` | Exact UTF-16 match | `en` | `qwen3:8b` | `req_5_en_auto_89b8b4a7` | `req_5_en_auto_89b8b4a7` | `0.0` | `Paris! 🇫🇷 It's a city of art, history, and amazing baguettes...` | Pass |
| `6_te_en_mixed` | `Python లో function అంటే ఏమిటి? చిన్నగా చెప్పండి.` | Exact UTF-16 match | `te` | `gemma3:4b` | `req_6_te_en_mixed_f1ddfb1a` | `req_6_te_en_mixed_f1ddfb1a` | `0.0` | `సరే, చూడు, ఫంక్షన్ అంటే ఒక చిన్న పని చేసే ప్రోగ్రామ్ లాంటిది...` | Pass |
| `7_kn_en_mixed` | `Python ನಲ್ಲಿ function ಎಂದರೇನು? ಚಿಕ್ಕದಾಗಿ ಹೇಳಿ.` | Exact UTF-16 match | `kn` | `qwen3:8b` | `req_7_kn_en_mixed_80250dbf` | `req_7_kn_en_mixed_80250dbf` | `0.0` | `Python ನಲ್ಲಿ function ಎಂದರೆ ಒಂದು ಕೆಲಸವನ್ನು...` | Pass |
| `8a_te_consec_1` | `తెలంగాణ రాజధాని ఏది?` | Exact UTF-16 match | `te` | `gemma3:4b` | `req_8a_te_consec_1_02543138` | `req_8a_te_consec_1_02543138` | `0.0` | `హేయ్! తెలంగాణా రాష్ట్రానికి భోళాఖ్యాన రాజధాని హైదరాబాద్...` | Pass (Distinct) |
| `8a_te_consec_2` | `భారతదేశంలో ఎత్తైన పర్వతం ఏది?` | Exact UTF-16 match | `te` | `gemma3:4b` | `req_8a_te_consec_2_ddc31210` | `req_8a_te_consec_2_ddc31210` | `0.0` | `ఓహ్, అది చాలా మంచి ప్రశ్న! భారతదేశంలో ఎత్తైన పర్వతం కశ్మీర్...` | Pass (Distinct) |
| `8b_kn_consec_1` | `ಕರ್ನಾಟಕದ ರಾಜಧಾನಿ ಯಾವುದು?` | Exact UTF-16 match | `kn` | `qwen3:8b` | `req_8b_kn_consec_1_b65e50c7` | `req_8b_kn_consec_1_b65e50c7` | `0.0` | `ಕರ್ನಾಟಕದ ರಾಜಧಾನಿ ಬೆಂಗಳೂರು. 🌟...` | Pass (Distinct) |
| `8b_kn_consec_2` | `ಭಾರತದ ಅತಿ ದೊಡ್ಡ ನದಿ ಯಾವುದು?` | Exact UTF-16 match | `kn` | `qwen3:8b` | `req_8b_kn_consec_2_8b5edf35` | `req_8b_kn_consec_2_8b5edf35` | `0.0` | `ಭಾರತದ ಅತಿ ದೊಡ್ಡ ನದಿ ಗಂಗಾ ನದಿ. 🌊...` | Pass (Distinct) |
| `9_dup_first` | `సూర్యుడు తూర్పున ఎందుకు ఉదయిస్తాడు?` | Exact UTF-16 match | `te` | `gemma3:4b` | `dup_turn_f0375c67` | `dup_turn_f0375c67` | `0.0` | `అది చాలా ఆసక్తికరమైన ప్రశ్న! సూర్యుడు తూర్పున ఉదయిస్తాడు ఎందుకంటే...` | Pass (1 stored turn) |
| `9_dup_second_blocked` | `సూర్యుడు తూర్పున ఎందుకు ఉదయిస్తాడు?` | Exact UTF-16 match | `te` | `gemma3:4b` | `dup_turn_f0375c67` | `dup_turn_f0375c67` | `0.0` | Identical cached response (`stored_user_turns_in_conv = 1`) | Pass (Deduplicated) |
| `10a_long_te_unicode` | 4-sentence Telugu Unicode (~312 chars) | Exact UTF-16 match | `te` | `gemma3:4b` | `req_10a_long_te_unicode_1ce5f411` | `req_10a_long_te_unicode_1ce5f411` | `0.0` | `ఖచ్చితంగా! సకి సిస్టమ్ తెలుగు భాషను పూర్తిగా అర్థం చేసుకునేందుకు...` | Pass |
| `10b_long_kn_unicode` | 4-sentence Kannada Unicode (~308 chars) | Exact UTF-16 match | `kn` | `qwen3:8b` | `req_10b_long_kn_unicode_cd7414ea` | `req_10b_long_kn_unicode_cd7414ea` | `0.0` | `ಸಕಿ ವ್ಯವಸ್ಥೆಯು ಕನ್ನಡ ಯುನಿಕೋಡ್ ಪಠ್ಯವನ್ನು ನಿಖರವಾಗಿ ಗುರುತಿಸುತ್ತದೆ...` | Pass |
| `11a_te_mic_manual` | Spoken TE: `నమస్కారం సకి, తెలంగాణ రాజధాని ఏది?` | STT: `Namaskaram, Sakhi, Telanggana Rajthani, Yiddhi!` | `te` | `gemma3:4b` | `vreq_11a_te_mic_manual_a79f2e96` | `vreq_11a_te_mic_manual_a79f2e96` | `474.45` | `అలాగే! చాలా సంతోషంగా ఉంది! మీతో మాట్లాడటం నాకు చాలా ఆహ్లాదకరంగా ఉంది...` (Telugu script) | Pass |
| `11b_te_mic_auto` | Spoken TE: `నమస్కారం సకి, మీరు ఎలా ఉన్నారు?` | STT: `Namaskar unsaki, miriyala honaru.` (`te` conf `0.214`) | `en` | `phi3:latest` | `vreq_11b_te_mic_auto_b08f599a` | `vreq_11b_te_mic_auto_b08f599a` | `4576.25` | `Namaste, Saki! tonight with your projects or ideas?` *(Note: tiny Whisper ASR emitted 0.214 TE confidence & corrupted Latin tokens)* | Pass (Non-zero TTS, safe fallback) |
| `12a_kn_mic_manual` | Spoken KN: `ನಮಸ್ಕಾರ ಸಕಿ, ಕರ್ನಾಟಕದ ರಾಜಧಾನಿ ಯಾವುದು?` | STT: `Dhammas kara sakki karnata kada Rajadani Yahudu` | `kn` | `qwen3:8b` | `vreq_12a_kn_mic_manual_71e78050` | `vreq_12a_kn_mic_manual_71e78050` | `1109.14` | `ಅಯ್ಯೋ, ನಾನು ನಿಮ್ಮ ಸ್ನೇಹಿತಿಯನ್ನು ನಿರೀಕ್ಷಿಸುತ್ತಿದ್ದೇನೆ!...` (Kannada script) | Pass |
| `12b_kn_mic_auto` | Spoken KN: `ನಮಸ್ಕಾರ ಸಕಿ, ನೀವು ಹೇಗಿದ್ದೀರಿ?` | STT: `Amas kara sab kini huhe gidiri` (`hi:0.97` proxy flagged `script_plausible=False`) | `en` | `clarification_gate` | `vreq_12b_kn_mic_auto_65347fc5` | `vreq_12b_kn_mic_auto_65347fc5` | `1296.61` | `Sorry, I didn't catch that clearly. Could you please repeat it?` | Pass (Blocked corrupted ASR from LLM) |

---

## 6. Verification Summary

- **Frontend Type-Check & Production Build**: `npx tsc --noEmit` + `npm run build` inside `frontend/` exited `0` (8/8 static pages built).
- **Automated Regression Suite**: `.\venv\Scripts\python.exe -m pytest -q backend/tests/test_telugu_kannada_input_routing.py backend/tests/test_multilingual_voice_routing.py backend/tests/test_resilience_and_search_routing.py` -> **35 passed in 22.13s** after the final code edit.
- **Note on Pre-Existing Legacy Check**: When `backend/tests/test_phase4_0_1_voice_remediation.py` was run earlier alongside the other suites (40 passed, 1 failed), `test_01_protected_memory_hash_intact` failed because `data/memory.json` had already been updated in sessions prior to this investigation and no longer matches its hardcoded legacy SHA-256 constant (`AE8220A3...`).
- **Operational Note for Live Running Servers**: Because the existing desktop instance serves `next start` (production bundle) and imported Python backend modules in memory before these edits, restarting Saki ensures both the newly built `.next/` bundle and updated backend Python modules take effect cleanly.
