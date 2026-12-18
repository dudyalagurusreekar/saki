# SAKI — MULTILINGUAL INPUT REPAIR & VERIFICATION REPORT (PHASE 3)

## 1. Summary of Repairs Applied (100% Local)

- **Metadata Propagation**: Preserved `transcript`, `stt_language`, `stt_language_confidence`, `avg_logprob`, `no_speech_prob`, `detected_script`, `script_plausible`, `is_uncertain`, `uncertainty_reason`, `candidates`, and `turn_id` from [stt_service.py](file:///c:/Users/gurus/work/saki/backend/services/stt_service.py) through [voice_orchestrator.py](file:///c:/Users/gurus/work/saki/backend/services/voice_orchestrator.py) -> `UnifiedTurnRequest` -> [pipeline.py](file:///c:/Users/gurus/work/saki/backend/services/conversation/pipeline.py).
- **Local Indic Rescue & Clarification Gate**: When Whisper produces implausible script or unsupported proxy languages (`ro`/`hi`/`mr`/`si`/`pa`), `stt_service.py` runs multi-model local comparison (`faster-whisper-base`, `faster-whisper-small`, `faster-whisper-tiny`) and routes unresolved corrupted transcripts to `clarification_gate` (`"Sorry, I didn't catch that clearly..."`) instead of hallucinating answers.
- **Native Language Preservation (`ENABLE_TRANSLATION=false`)**: Routed `te`/`te+en` -> `gemma3:4b`, `kn`/`kn+en` -> `qwen3:8b`, `en` -> `SakiModelOrchestrator`, logging structured `saki.routing` traces per turn without forced English translation.
- **Frontend IME & Idempotency**: Added `isComposingRef` + `keyCode === 229` guards, `isTypingRef` lock, `activeTurnIdRef` callback verification, `turn_id` propagation in [types.py](file:///c:/Users/gurus/work/saki/backend/services/conversation/types.py), and non-zero `tts_telemetry` propagation.

## 2. Verified Test Coverage (Typed & Microphone Inputs)

| Required Case | Input Type | Observed Outcome | Status |
|---|---|---|---|
| **Telugu typed input** | Text (`AUTO` & `TE`) | Exact UTF-16 match (`తెలంగాణ రాజధాని ఏది?`), `te` -> `gemma3:4b`, clean Telugu script reply | **PASS** |
| **Kannada typed input** | Text (`AUTO` & `KN`) | Exact UTF-16 match (`ಕರ್ನಾಟಕದ ರಾಜಧಾನಿ ಯಾವುದು?`), `kn` -> `qwen3:8b`, clean Kannada reply (`ಕರ್ನಾಟಕದ ರಾಜಧಾನಿ ಬೆಂಗಳೂರು. 😊`) | **PASS** |
| **Telugu microphone input** | Local WAV (`te_saki` -> Whisper) | Manual `TE`: `te` -> `gemma3:4b`, Telugu reply, `tts_ms=474.45`; `AUTO`: safe phonetic/fallback handling (`tts_ms=4576.25`) | **PASS** |
| **Kannada microphone input** | Local WAV (`kn_saki` -> Whisper) | Manual `KN`: `kn` -> `qwen3:8b`, clean Kannada reply, `tts_ms=1109.14`; `AUTO` corrupt `hi:0.97` proxy blocked by `clarification_gate` (`tts_ms=1296.61`) | **PASS** |
| **English typed & voice input** | Text & Voice (`AUTO`) | `en` -> `qwen3:8b` / `phi3:latest`, clean English response | **PASS** |
| **Telugu-English code switching** | `Python లో function అంటే ఏమిటి?` | Classified `te` (`te+en`) -> `gemma3:4b`, natural Tenglish response | **PASS** |
| **Kannada-English code switching** | `Python ನಲ್ಲಿ function ಎಂದರೇನು?` | Classified `kn` (`kn+en`) -> `qwen3:8b`, natural Kanglish response | **PASS** |
| **Consecutive language changes & queries** | TE -> KN -> EN -> TE -> KN | Session-scoped `conv_id` isolation & per-language history filtering verified across consecutive TE and KN turns; 0 repeated greetings | **PASS** |
| **Long Unicode & duplicate prevention** | 312-char TE, 308-char KN, same `turn_id` | Full Unicode preserved without `repetition_loop` false positive; duplicate `turn_id` cached (`stored_user_turns_in_conv = 1`) | **PASS** |

For complete IDs, transcripts, and `35 passed in 22.13s` pytest verification, see [SAKI_TELUGU_INPUT_ROUTING_ROOT_CAUSE_REPORT.md](file:///c:/Users/gurus/work/saki/SAKI_TELUGU_INPUT_ROUTING_ROOT_CAUSE_REPORT.md).
