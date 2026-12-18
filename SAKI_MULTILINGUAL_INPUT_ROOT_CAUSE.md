# SAKI — MULTILINGUAL INPUT ROOT CAUSE ANALYSIS (PHASE 3)

## Pipeline Stage Isolation: Where Telugu & Kannada Failures Occurred

| Stage | Status | Root Cause Identified |
|---|---|---|
| **1. Microphone Capture** | Clean | Browser MediaRecorder / desktop mic captured 16 kHz PCM WAV without truncation; audio bytes reached [voice.py](file:///c:/Users/gurus/work/saki/backend/routes/voice.py) and [voice_orchestrator.py](file:///c:/Users/gurus/work/saki/backend/services/voice_orchestrator.py) intact. |
| **2. STT Recognition** | **Defect** | `faster-whisper-base` produced low/medium-confidence unsupported proxy codes (`ro`, `hi`, `mr`, `si`, `pa`) with Devanagari or broken Latin phonetics (`"Namaskaram Sakhi..."`, `"Amaskara sakni..."`) and bypassed `needs_rescue` in [stt_service.py](file:///c:/Users/gurus/work/saki/backend/services/stt_service.py). |
| **3. Transcript & Frontend Encoding** | **Defect** | Typed Unicode UTF-16 reached FastAPI cleanly, **except** missing IME `isComposing` / `keyCode === 229` Enter guards in [InputBox.tsx](file:///c:/Users/gurus/work/saki/frontend/src/components/InputBox.tsx) & [AvatarExperiencePage.tsx](file:///c:/Users/gurus/work/saki/frontend/src/components/avatar/AvatarExperiencePage.tsx) triggered premature duplicate submits, and `analyze_script_plausibility` in [multilingual_service.py](file:///c:/Users/gurus/work/saki/backend/services/multilingual_service.py) flagged multi-sentence TE/KN texts (>~180 chars) as `repetition_loop`. |
| **4. Language Classification** | **Defect** | (a) [brain/language_detector.py](file:///c:/Users/gurus/work/saki/brain/language_detector.py) lacked `\u0C80-\u0CFF` Kannada support; (b) `voice_orchestrator.py` returned pre-override `classify_text` language (`"te"` on `"Rajadhani"`) instead of target override `"kn"`; (c) [api.ts](file:///c:/Users/gurus/work/saki/frontend/src/lib/api.ts) dropped `language_mode` on REST fallbacks. |
| **5. LLM Routing & Idempotency** | **Defect** | Corrupted ASR transcripts defaulted to `en -> qwen3:8b` (~24.7s CPU); `gemma3:4b` leaked 27 Telugu chars on Kannada prompts; [chat_request_to_turn_request](file:///c:/Users/gurus/work/saki/backend/services/conversation/types.py#L91) ignored `req.turn_id`. |
| **6. Response Generation & Telemetry** | **Defect** | Unscoped `data/memory.json["conversation_history"]` bled English history across sessions; literal TE/KN greetings in [saki_persona.py](file:///c:/Users/gurus/work/saki/backend/core/saki_persona.py) were copied verbatim by 4B/8B models; `ChatResponse.tts_telemetry` was unpopulated (`TTS: 0 ms`). |

See [SAKI_TELUGU_INPUT_ROUTING_ROOT_CAUSE_REPORT.md](file:///c:/Users/gurus/work/saki/SAKI_TELUGU_INPUT_ROUTING_ROOT_CAUSE_REPORT.md) for byte-level traces and `4`-model Ollama benchmark tables.
