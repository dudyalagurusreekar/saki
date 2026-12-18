# SAKI — END-TO-END ROOT CAUSE AUDIT (PHASE 1)

**Date:** 2026-11-28  
**Scope:** Full source-code inspection and baseline test execution across LLM provider routing/fallback, live browser voice I/O, 3D avatar synchronization, interruption/turn management, startup launchers, and OneDrive desktop shortcut behavior.  
**Protected Assets Status:** Production GLB (`frontend/public/models/saki_avatar.glb`) and Candidate GLB (`frontend/public/models/saki_avatar_candidate.glb`) untouched. No `.env` credentials or secrets exposed.

---

## 1. End-to-End Dependency & Request-Flow Diagram

```mermaid
flowchart TD
    subgraph Startup["Startup & Process Supervision"]
        Launcher["run_saki_desktop.bat / start_saki_desktop.py (headless JobObject)\nOR start_saki.py / run_saki.bat (spawns cmd /k terminals)"]
        Shortcut["OneDrive Desktop Shortcut:\nC:\\Users\\gurus\\OneDrive\\Desktop\\Saki AI Companion.lnk"]
        OllamaDaemon["Ollama Daemon (127.0.0.1:11434)"]
        BackendProc["FastAPI Uvicorn (127.0.0.1:8000)"]
        FrontendProc["Next.js 15 Server (127.0.0.1:3000)"]
        Launcher --> OllamaDaemon
        Launcher --> BackendProc
        Launcher --> FrontendProc
        Shortcut --> Launcher
    end

    subgraph Browser["Frontend Browser / Edge App Container (127.0.0.1:3000)"]
        UI["ChatWindow.tsx / AvatarExperiencePage.tsx / SakiCorePage.tsx"]
        Mic["AudioRecorder.ts\n(WebAudio 16kHz Mono WAV + RMS VAD)"]
        Wake["WakeWordDetector.ts\n(Web Speech API: muted during loop/speaking)"]
        Player["SakiVoicePlayer.ts + AudioAnalyzer.ts\n(HTMLAudioElement + AnalyserNode)"]
        WSClient["AvatarWebSocketClient (avatarWebSocket.ts)\nws://host:8000/ws/avatar"]
        Viewport["SakiAvatarViewport.tsx\n(Three.js WebGL2 + saki_avatar_candidate.glb)"]
        Anim["AvatarAnimationController.ts (SAKI_*/ML_*/LIB_*)"]
        Expr["AvatarExpressionController.ts + AvatarGazeController.ts"]
        Vis["AvatarVisemeController.ts (60 FPS morphs)"]

        UI --> Mic
        UI --> Wake
        UI --> Player
        UI --> WSClient
        UI --> Viewport
        Viewport --> Anim
        Viewport --> Expr
        Viewport --> Vis
        Viewport -->|Reads audio clock & volume| Player
    end

    subgraph Backend["FastAPI Cognitive & Voice Backend (127.0.0.1:8000)"]
        VoiceAPI["routes/voice.py (/api/voice/turn, /synthesize, /interrupt, /stop)"]
        ChatAPI["routes/chat.py (/api/chat, /api/chat/stream)"]
        AvatarWS["routes/avatar_ws.py + avatar_websocket.py"]
        VoiceOrch["voice_orchestrator.py (VoiceOrchestrator._turn_lock)"]
        STT["stt_service.py (Faster-Whisper)"]
        BrainEng["brain_engine.py (UnifiedBrainEngine)"]
        Pipeline["conversation/pipeline.py (UnifiedTurnPipeline)"]
        Orch["orchestrator.py (SakiModelOrchestrator)"]
        Action["action_engine.py (ActionDecision)"]
        WebCtrl["web_controller.py (GeminiSearch / DuckDuckGo hybrid)"]
        Mem["memory_service.py + canary_service.py"]
        AISvc["ai_service.py -> LLMProviderManager"]
        OllamaProv["ollama_provider.py"]
        GeminiProv["gemini_provider.py"]
        TTS["tts_service.py (Kokoro ONNX / Indic / Piper)"]
        Synth["streaming_synthesizer.py + trajectory_generator.py"]
        Behav["behavior_planner.py + context_behavior_engine.py + animation_state_machine.py"]
        IntrCtrl["interruption_controller.py"]

        Mic -->|HTTP POST Base64 WAV| VoiceAPI --> VoiceOrch
        VoiceOrch --> STT
        VoiceOrch --> BrainEng --> Pipeline
        UI -->|SSE POST| ChatAPI --> Pipeline
        Pipeline --> Orch --> Action
        Orch --> Mem
        Action -->|requires_world_access| WebCtrl
        Pipeline --> AISvc
        AISvc --> OllamaProv
        AISvc -->|if cloud permitted| GeminiProv
        Pipeline --> Synth --> TTS
        Pipeline --> Behav --> AvatarWS
        Synth -->|WS avatar.audio / avatar.visemes| AvatarWS
        AvatarWS -->|WebSocket push| WSClient
        VoiceAPI --> IntrCtrl -->|WS avatar.interrupted| AvatarWS
        IntrCtrl --> TTS
    end
```

---

## 2. Phase 1 Component Audit Inventory

| Component | Source File | Entry Point | Input / Output | Key Dependencies | Error Handling | Existing Tests | Missing Integration Points / Defects |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Frontend Mic & VAD** | `frontend/src/components/core/engine/AudioRecorder.ts` | `AudioRecorder.start()`, `processVADFrame()`, `stop()`, `finalizeCurrentUtterance()` | Browser `MediaStream` -> 16kHz 16-bit mono WAV `Blob` + Base64 | Web Audio API (`AudioContext`, `ScriptProcessorNode`), `AudioAnalyzer` | Catches `getUserMedia` constraint errors, skips zero-sample/micro blobs `<150ms` | Verified in code (`verify_audio_recorder.mjs` in repo); **live browser mic NOT VERIFIED in sandbox** | Stops/cleans up mic on utterance submit; no active mic/VAD during `SPEAKING`/`THINKING` for barge-in; uses deprecated `ScriptProcessorNode`. |
| **Wake-Word Detector** | `frontend/src/components/core/engine/WakeWordDetector.ts` | `WakeWordDetector.setMuted()`, `start()`, `stop()` | Browser SpeechRecognition -> `onWakeWord` callback | `window.SpeechRecognition` / `webkitSpeechRecognition` | Ignores `no-speech`/`aborted`, forwards `not-allowed` | None automated; **browser NOT VERIFIED** | Muted in `ChatWindow.tsx:321` whenever `isVoiceActive \|\| isTyping \|\| sakiState !== "IDLE"`; Web Speech API uses Chromium speech service (not offline Silero). |
| **Frontend Voice & Avatar UI** | `frontend/src/components/ChatWindow.tsx`, `AvatarExperiencePage.tsx`, `SakiCorePage.tsx`, `InputBox.tsx` | `sendVoiceTurn()`, `sendMessage()`, `handleStop()`, `startRecording()` | User speech/text -> API requests + WebSocket/player state | `api.ts`, `SakiVoicePlayer`, `AudioRecorder`, `WakeWordDetector`, `AvatarWebSocketClient` | `AbortController` on fetch, offline fallback in `handleRoomInteract` | Frontend `npm run build` passes; **live browser voice/barge-in NOT VERIFIED** | **No shared `turn_id` tracking** across STT/LLM/TTS/WS; **`avatar.interrupted` -> `handleStop()` -> `interruptVoice()` -> `avatar.interrupted` loop**; duplicate `synthesizeSpeechWithVisemes` call after `streamChat`. |
| **STT Engine** | `backend/services/stt_service.py` | `stt_service.transcribe_speech()` | WAV bytes / float32 ndarray -> `STTTranscriptionResult` | `faster_whisper.WhisperModel`, `soundfile`, `numpy` | Falls back `int8` -> `float32`, returns empty transcript cleanly on silence (`rms < 0.0001`) | Tested across Phase 4 / Phase 8 voice tests | Batch-only transcription (no streaming partial hypotheses); CPU CTranslate2 latency depends on `STT_MODEL_SIZE` (`base`). |
| **Voice Orchestrator** | `backend/services/voice_orchestrator.py`, `backend/routes/voice.py` | `voice_orchestrator.execute_voice_turn()`, `/api/voice/turn`, `/api/voice/transcribe`, `/api/voice/session/*` | Audio Base64 -> `VoiceTurnResponseSchema` (transcript, text, WAV Base64, viseme trajectory, behavior) | `stt_service`, `brain_engine`, `tts_service`, `context_behavior_engine`, `phoneme_viseme_aligner` | Catches brain errors, handles empty transcripts (Note: `execute_voice_turn` still generates spoken fallback WAV on empty transcript when `play_locally=False`, though `ChatWindow.tsx` suppresses playing it in loop mode) | `test_phase4_0_1_voice_remediation.py`, `test_phase5_desktop_companion.py` | **Holds `self._turn_lock` across entire STT+Brain+TTS call**, blocking superseding turns; passes **no `cancellation_token`**; causes **double viseme/behavior dispatch** (`UnifiedTurnPipeline` WS chunks + HTTP `voice.py` combined trajectory). |
| **Interruption Controller** | `backend/services/interruption_controller.py`, `backend/routes/voice.py` | `trigger_interruption()`, `/api/voice/interrupt`, `/api/voice/stop` | `conversation_id`, `reason` -> `InterruptionRecord` + WS `avatar.interrupted` | `tts_service`, `saki_event_manager`, `context_behavior_engine`, `avatar_stream_manager` | Null-checks `saki_event_manager` & services | Unit tests pass | Only cancels `tts_service` playback/token; does **not** cancel active `UnifiedTurnPipeline` LLM/TTS worker because `brain_engine` passes no `cancellation_token` and `pipeline` has no turn registry. |
| **Provider Routing & Fallback** | `backend/services/providers/manager.py`, `ollama_provider.py`, `gemini_provider.py`, `ai_service.py`, `model_manager.py`, `resource_manager.py` | `provider_manager.generate()`, `provider_manager.stream()`, `ai_service.call_model()`, `stream_model()` | `LLMRequest` -> `LLMResponse` / token generator | `httpx`, `CircuitBreaker`, `settings` (`.env`) | Typed `FailureCategory`, sanitized stream errors, `404` local model tag fallback in Ollama | `test_provider_architecture.py`, `test_resilience_and_search_routing.py` (baseline has **5 failures** due to `.env`!) | **`.env` currently sets `LOCAL_ONLY_MODE=True`, `ALLOW_CLOUD_FALLBACK=False`, `ENABLE_FALLBACK=False`**, blocking Gemini fallback! Dead duplicate `def stream_model` stub at `ai_service.py:102-114`; `manager.generate()` skips `fallback.circuit_breaker.allow_request()`; missing structured per-request `request_id` provider telemetry log. |
| **Web Search vs LLM Distinction** | `backend/services/action_engine.py`, `web_controller.py`, `gemini_search.py`, `world_access_manager.py`, `research_planner.py` | `WebIntelligenceController.execute()`, `ResearchPlanner.execute_research()` | Query -> `EvidencePackage` + grounded prompt block | `GeminiSearchProvider` (`google_search` tool), `DuckDuckGoSearchProvider` | Fails closed on HTTP 429 / offline synthetic DDG stubs (`hybrid` mode) | `test_resilience_and_search_routing.py`, `test_production_readiness.py` | Real web search exists separately from Gemini LLM fallback, but `GeminiSearchProvider` fails when `LOCAL_ONLY_MODE=True` or quota 429 hits, and DDG is disabled in strict `gemini` mode or offline sandbox. |
| **Conversation Pipeline & Memory** | `backend/services/conversation/pipeline.py`, `brain_engine.py`, `orchestrator.py`, `memory_service.py`, `canary_service.py` | `UnifiedTurnPipeline.execute_stream()`, `execute_sync()`, `UnifiedBrainEngine.execute_turn()` | `TurnRequest` -> SSE `ConversationEvent`s / `TurnResult` | `orchestrator`, `canary_memory_manager`, `web_controller`, `streaming_synthesizer`, `idempotency_manager` | Catches per-turn exceptions, skips persisting `Inference engine stream error:` turns | `test_phase3_2_unified_pipeline.py`, `test_semantic_memory.py` | **Data file `data/memory.json` was modified at runtime (`23e6e8e7...`)**, failing 8 historical SHA-256 checks (`AE8220A3...`); no active turn-cancellation registry cancelling old `cancellation_token` when a newer turn starts on the same `conversation_id`. |
| **TTS Engine & Streaming Synth** | `backend/services/tts_service.py`, `backend/services/audio/streaming_synthesizer.py`, `phoneme_aligner.py`, `trajectory_generator.py` | `tts_service.synthesize_response()`, `streaming_synthesizer.synthesize_chunk()` | Clean text -> 24kHz WAV bytes + 60 FPS `VisemeTrajectory` | `kokoro_onnx`, `onnxruntime`, Piper CLI, `soundfile`, `saki_lipsync_engine` | Falls back Kokoro -> Piper if Kokoro unavailable (`en`); normalizes markdown/symbols & Telugu/Kannada script | `test_phase3_3_streaming_audio.py`, `/api/voice/synthesize` verified via ASGI | In `UnifiedTurnPipeline.execute_sync` (`voice_orchestrator`), per-sentence `streaming_synthesizer` triggers multiple WS `avatar.audio` + `avatar.visemes` broadcasts that conflict with the combined HTTP WAV returned later by `/api/voice/turn`. |
| **Frontend Audio Playback** | `frontend/src/components/core/engine/SakiVoicePlayer.ts`, `AudioAnalyzer.ts` | `SakiVoicePlayer.playSpeech()`, `stopPlayback()`, `interruptPlayback()` | Audio Base64 / Blob -> speaker output + frequency energy metrics | `HTMLAudioElement`, Web Audio `AudioContext` / `MediaElementAudioSourceNode` | Resumes `AudioContext` before connecting `MediaElementSource`; keeps native `<audio>` when suspended | Verified in unit/build; **live speaker playback NOT VERIFIED in sandbox** | `stopPlayback(true)` uses bare `fetch("/api/voice/stop")` (no direct `:8000` fallback); lacks turn-ID guard against stale `playSpeech` calls after abort; does not push live `onplay` timestamp directly to `AvatarVisemeController`. |
| **WebSocket Communication** | `backend/routes/avatar_ws.py`, `backend/services/audio/avatar_websocket.py`, `frontend/src/lib/avatarWebSocket.ts` | `/ws/avatar`, `/api/v1/saki/avatar/stream`, `avatar_stream_manager.sync_broadcast()` | JSON typed messages (`avatar.connected`, `behavior`, `visemes`, `audio`, `state`, `interrupted`) | FastAPI WebSocket, `asyncio.run_coroutine_threadsafe` | Localhost-only IP guard, ping/pong heartbeat, per-conversation subscriber isolation, auto-reconnect up to 10 attempts | `test_phase3_4_websocket_avatar.py`, `test_phase5_desktop_companion.py` | **No turn/generation sequence filtering on frontend**: late WS events from cancelled turns still arrive and mutate state; `onInterrupted` triggers `handleStop()`, causing an interrupt echo loop. |
| **Behavior Planner & State Machine** | `backend/services/behavior_planner.py`, `animation_state_machine.py`, `animation_state_manager.py`, `context_behavior_engine.py`, `gesture_coordinator.py` | `behavior_planner.plan_behavior()`, `context_behavior_engine.on_speech_started()`, `on_interrupted()` | Query, intent, emotion, posture -> `SAKI_*` / `LIB_*` `AnimationCommand` | `settings.use_saki_animation_library`, `CANONICAL_ACTIONS` | Validates clip IDs against registry, enforces posture/standing-only guards | `test_phase8c_saki_animations.py`, `test_phase8e_behavior_routing.py` | No turn-ID enforcement between backend `on_interrupted` and late `on_speech_started` threads. |
| **3D Avatar Controller & Viewport** | `frontend/src/components/avatar/SakiAvatarViewport.tsx`, `AvatarAnimationController.ts`, `AvatarExpressionController.ts`, `AvatarVisemeController.ts`, `AvatarGazeController.ts` | `SakiAvatarViewport`, `AvatarAnimationController.playCommand()`, `AvatarVisemeController.update()` | Props + `SakiVoicePlayer` audio clock -> Three.js 60 FPS WebGL2 render of `saki_avatar_candidate.glb` | `three`, `GLTFLoader`, `OrbitControls`, `AvatarRoomEnvironment` | 3-tier WebGL fallback, `saki_avatar_candidate.glb` -> `phase5c` -> `saki_avatar.glb` fallback, separates `EXPRESSION_KEYS` from `CANONICAL_VISEMES` | `npm run build` + previous Node checks; **live WebGL/desktop render NOT VERIFIED in sandbox** | `AvatarVisemeController` starts clock when `activeTrajectory` prop changes (before `<audio>.onplay` fires!), causing initial desync against delayed HTTP playback; `onMetrics` fires FPS/clip state via `setState` every 1s safely, but `cameraFraming` is excluded from `useEffect` deps cleanly via ref. |
| **Startup Scripts & OneDrive Shortcut** | `start_saki.py`, `run_saki.bat`, `start_saki_desktop.py`, `run_saki_desktop.bat` | `run_saki_desktop.bat` -> `start_saki_desktop.py --gui` / `start_saki.py` | Starts Ollama + FastAPI + Next.js + Edge `--app` container | `psutil`, Windows Job Object API, `npm.cmd`, `msedge.exe`/`chrome.exe`, PowerShell `WScript.Shell` | Hardened `BUILD_ID` rebuild, splash subprocess, `desktop_supervisor.pid` cleanup | `TestDesktopLauncherHardening` (3 tests pass), `test_desktop_supervisor_configuration` (passes) | **Launcher fragmentation remains** (`start_saki.py` & `run_saki.bat` spawn visible `cmd /k` windows; showcase `run_saki_3d.bat`/`run_saki_v2.bat` point outside repo). **OneDrive Desktop (`C:\Users\gurus\OneDrive\Desktop`) is denied inside sandbox (`Access is denied`)**, preventing sandboxed verification of `.lnk` creation/execution. |

---

## 3. Baseline Test Execution (Before Phase 2–7 Repairs)

Executed command:
```powershell
venv\Scripts\python.exe -m pytest backend\tests -q --tb=short
```
**Observed Baseline Result:** `13 failed, 273 passed, 1 warning in 69.24s`

Failure breakdown (exact tests observed):
1. **Historical `data/memory.json` SHA-256 Mismatch (8 preexisting tests):**
   - `test_canary_memory.py::test_02_dry_run_migration_fidelity_and_immutability`
   - `test_canary_memory.py::test_12_source_json_byte_for_byte_immutability`
   - `test_phase2_6_rollback.py::test_05_source_json_byte_for_byte_sha256`
   - `test_phase3_2_unified_pipeline.py::TestUnifiedTurnPipeline::test_json_memory_hash_intact`
   - `test_phase4_0_1_voice_remediation.py::TestVoiceBackendDefectRemediation::test_01_protected_memory_hash_intact`
   - `test_phase4_0_audio_input_remediation.py::TestAudioInputRemediation::test_01_protected_memory_hash_intact`
   - `test_phase5_desktop_companion.py::test_protected_memory_invariant`
   - `test_semantic_memory.py::test_11_source_memory_json_immutability`
   - **Cause:** Tests hardcode `AE8220A32785DE3200090AAD33F3F94FED15A3E65CAD1B498D415F6BDC908799`, while live `data/memory.json` currently hashes to `23E6E8E736CF973D10645A0C5315AFB5D97D8E43FFE7D737E45477F4C829D527` after desktop runtime turns.
2. **Gemini Cloud Fallback Disabled by `.env` Privacy/Fallback Flags (5 tests):**
   - `test_provider_architecture.py::TestProviderArchitecture::test_04_ollama_unavailable_gemini_healthy_fallback`
   - `test_provider_architecture.py::TestProviderArchitecture::test_05_both_providers_unavailable`
   - `test_provider_architecture.py::TestProviderArchitecture::test_07_ollama_timeout_fallback`
   - `test_provider_architecture.py::TestProviderArchitecture::test_11_conversation_context_preservation`
   - `test_resilience_and_search_routing.py::TestResilienceAndSearchRouting::test_gemini_and_manager_stream_sanitize_429_and_dns_failures` (`gem_fresh.circuit_breaker.consecutive_failures: 0 != 1`)
   - **Cause:** Verified via runtime `settings` inspection: `.env` currently sets `LOCAL_ONLY_MODE=True`, `ALLOW_CLOUD_FALLBACK=False`, and `ENABLE_FALLBACK=False` (even though `PRIVACY_MODE='MEDIUM'` and `GEMINI_API_KEY` is configured), causing `LLMProviderManager.is_cloud_fallback_permitted()` (`manager.py:72-80`) to return `False`.
   - **Test isolation defect:** `test_provider_architecture.py` constructs a `LLMProviderManager` without explicitly mocking or overriding `settings.LOCAL_ONLY_MODE`, `settings.ALLOW_CLOUD_FALLBACK`, and `enable_fallback`, so `.env` settings override test assertions.

---

## 4. Verified Root Causes Summary (Prioritized for Phases 2–7)

### Issue 1 — Gemini Cloud Fallback Is Disabled in Runtime `.env` & Missing Per-Request Telemetry (Phase 2)
- **Evidence:**
  - Inspected `settings` values loaded at runtime: `LOCAL_ONLY_MODE: True`, `ALLOW_CLOUD_FALLBACK: False`, `ENABLE_FALLBACK: False`, `PRIVACY_MODE: 'MEDIUM'`, `PRIMARY_PROVIDER: 'ollama'`, `FALLBACK_PROVIDER: 'gemini'`, `has_gemini_key: True`.
  - [manager.py](file:///c:/Users/gurus/work/saki/backend/services/providers/manager.py#L72-L80): `is_cloud_fallback_permitted()` immediately returns `False` when `LOCAL_ONLY_MODE` is `True` or `ALLOW_CLOUD_FALLBACK` is `False` or `self.enable_fallback` is `False`.
  - [manager.py](file:///c:/Users/gurus/work/saki/backend/services/providers/manager.py#L151-L162): `generate()` invokes `fallback.generate(request)` without checking `fallback.circuit_breaker.allow_request()`.
  - [ai_service.py](file:///c:/Users/gurus/work/saki/backend/services/ai_service.py#L102-L115): Orphaned duplicate `def stream_model` signature/docstring sits immediately above `STREAM_ERROR_PREFIX`.
  - Neither `manager.py` nor `pipeline.py` emits a structured, non-secret per-request provider trace (`request_id`, selected provider/model, selection reason, local start/end, fallback trigger, Gemini invocation/result, final provider, latency).
- **Web Search Distinction (Critical Finding):**
  - `GeminiProvider` fallback only performs **LLM text generation**, not live internet search.
  - Real web search exists separately via `ActionDecision` (`action_engine.py`) -> `WebIntelligenceController` (`web_controller.py`) calling `GeminiSearchProvider` (`google_search` tool in `gemini_search.py:80-82`) and/or `DuckDuckGoSearchProvider` (`world_access_manager.py`).
  - When `LOCAL_ONLY_MODE=True` or Gemini returns HTTP `429`, web search cannot use Gemini Search and depends on DuckDuckGo (which fails closed offline). Any search outage must be surfaced clearly as a missing/unavailable search result, never disguised as a normal Gemini answer.

### Issue 2 — No Continuous Mic Listening / Voice Barge-In During `SPEAKING` or `THINKING` (Phase 3 & 6)
- **Evidence:**
  - [AvatarExperiencePage.tsx](file:///c:/Users/gurus/work/saki/frontend/src/components/avatar/AvatarExperiencePage.tsx#L206-L217) & [SakiCorePage.tsx](file:///c:/Users/gurus/work/saki/frontend/src/components/SakiCorePage.tsx#L156-L166): `AudioRecorder.finalizeCurrentUtterance()` calls `this.cleanup()`, tearing down the `MediaStream` and `AudioContext`, and clears `recorderRef.current = null`. No microphone stream remains open while `/api/voice/turn` runs or while Saki plays speech!
  - [ChatWindow.tsx](file:///c:/Users/gurus/work/saki/frontend/src/components/ChatWindow.tsx#L321): `WakeWordDetector.setMuted(true)` is forced whenever `isVoiceActive || isTyping || sakiState !== "IDLE"`.
  - **Impact:** Once Saki begins thinking or speaking, hands-free voice interruption is impossible. The user has to click Stop/Mic manually instead of interrupting naturally by speaking.

### Issue 3 — Avatar Speech / Viseme Desynchronization & Redundant Double Synthesis (Phase 4 & 5)
- **Evidence:**
  - [voice_orchestrator.py](file:///c:/Users/gurus/work/saki/backend/services/voice_orchestrator.py#L281-L298) passes `enable_tts=True` into `UnifiedBrainEngine.execute_turn()` -> `UnifiedTurnPipeline.execute_sync()`.
  - [pipeline.py](file:///c:/Users/gurus/work/saki/backend/services/conversation/pipeline.py#L608-L650) synthesizes per-sentence chunks (`chk_...`) and broadcasts `avatar.audio`, `avatar.visemes`, `avatar.behavior`, and `avatar.state="SPEAKING"` over `/ws/avatar` **at backend generation time**, before the HTTP `/api/voice/turn` response is received or played by `SakiVoicePlayer` in the browser.
  - [voice.py](file:///c:/Users/gurus/work/saki/backend/routes/voice.py#L310-L327) then builds a *second* full-turn trajectory (`vturn_{conv_id}_{request_id}`) and returns `audio_base64` + `behavior` over HTTP JSON.
  - [SakiAvatarViewport.tsx](file:///c:/Users/gurus/work/saki/frontend/src/components/avatar/SakiAvatarViewport.tsx#L822-L835) starts `visemeControllerRef.current.startPlayback(currentAudioTimeRef.current)` when `activeTrajectory` changes — which fires on WS receipt when `<audio>` has **not yet started playing** (`SakiVoicePlayer.getIsPlaying() === false`, `currentTime === 0`). Only later, once `SakiVoicePlayer.playSpeech()` loads and plays `<audio>`, does `SakiAvatarViewport` read `SakiVoicePlayer.getCurrentTime()`. Because multiple chunk `avatar.visemes` updates also overwrite `activeTrajectory`, mouth timing and behavior clips can drift or trigger prematurely.
  - [ChatWindow.tsx](file:///c:/Users/gurus/work/saki/frontend/src/components/ChatWindow.tsx#L814-L823) has the same duplicate pattern on text chat in Avatar mode: `streamChat` runs `execute_stream()` (which synthesizes & broadcasts audio over WS), and then `ChatWindow` calls `synthesizeSpeechWithVisemes()` (`/api/voice/synthesize`) again!

### Issue 4 — Interruption Echo Loop & Blocking Turn Lock / Uncancelled Backend Generation (Phase 5 & 6)
- **Evidence:**
  - **Infinite interrupt echo risk:** `interruption_controller.py:265` broadcasts `"avatar.interrupted"` over WS -> `AvatarWebSocketClient` (`ChatWindow.tsx:219`) calls `handleStopRef.current()` -> `handleStop()` (`ChatWindow.tsx:533`) calls `interruptVoice(activeConvId)` (`POST /api/voice/interrupt`) -> `voice.py:465` calls `interruption_controller.trigger_interruption()` -> broadcasts `"avatar.interrupted"` again.
  - **Serialized blocking turn lock:** [voice_orchestrator.py](file:///c:/Users/gurus/work/saki/backend/services/voice_orchestrator.py#L156): `with self._turn_lock:` wraps the entire STT -> LLM -> TTS execution. If a user interrupts an active Turn 1 and immediately speaks Turn 2, Turn 2 waits behind `_turn_lock` until Turn 1 finishes.
  - **No active turn cancellation token:** [voice_orchestrator.py](file:///c:/Users/gurus/work/saki/backend/services/voice_orchestrator.py#L274-L298) and [brain_engine.py](file:///c:/Users/gurus/work/saki/backend/services/brain_engine.py#L239-L254) never register or wire a `threading.Event` `cancellation_token` to `UnifiedTurnPipeline`, so `POST /api/voice/interrupt` / `/api/voice/stop` only stops local playback state and never halts the active LLM stream or TTS generation thread.
  - **No shared `turn_id` filtering on frontend:** Neither `ChatWindow.tsx`, `SakiVoicePlayer.ts`, `AvatarWebSocketClient`, nor `SakiAvatarViewport.tsx` checks an authoritative `turn_id`. Stale WebSocket `avatar.behavior`/`avatar.visemes` or delayed HTTP responses from an interrupted turn can override a newer active turn.
  - [SakiVoicePlayer.ts](file:///c:/Users/gurus/work/saki/frontend/src/components/core/engine/SakiVoicePlayer.ts#L156) calls bare `fetch("/api/voice/stop", ...)` rather than `http://127.0.0.1:8000` direct-first fallback.

### Issue 5 — Launcher Fragmentation & Windows OneDrive Shortcut Access Behavior (Phase 7)
- **Evidence:**
  - Multiple launchers coexist with conflicting behavior: [start_saki.py](file:///c:/Users/gurus/work/saki/start_saki.py#L78-L88) and [run_saki.bat](file:///c:/Users/gurus/work/saki/run_saki.bat#L57-L60) spawn persistent `cmd /k` terminal windows and bind `0.0.0.0` without Job-Object child cleanup, whereas [run_saki_desktop.bat](file:///c:/Users/gurus/work/saki/run_saki_desktop.bat) and [start_saki_desktop.py](file:///c:/Users/gurus/work/saki/start_saki_desktop.py) run headlessly (`pythonw.exe --gui`) on `127.0.0.1`.
  - **OneDrive Exact Path & Failure Diagnosis:**
    - On this Windows machine, the user's active Desktop folder is redirected to **`C:\Users\gurus\OneDrive\Desktop`** (shortcut: `C:\Users\gurus\OneDrive\Desktop\Saki AI Companion.lnk`).
    - When commands execute inside the Antigravity agent terminal sandbox, `[Environment]::GetFolderPath('Desktop')` returns empty string `""` and `Test-Path C:\Users\gurus\OneDrive\Desktop` fails with `PermissionDenied / UnauthorizedAccessException (Access is denied)` because the sandbox restricts access outside `c:\Users\gurus\work\saki`.
    - Conversely, [data/desktop_launcher.log](file:///c:/Users/gurus/work/saki/data/desktop_launcher.log#L2-L3) proves that when executed directly on the host Windows session (`11:49 PM`), `create_desktop_shortcut()` successfully writes `C:\Users\gurus\OneDrive\Desktop\Saki AI Companion.lnk`.
    - Remaining polish on desktop lifecycle: verify real host launch cleanly uses the updated `run_saki_desktop.bat` shortcut target and clean PID lock handling with zero leftover processes on close.

---

## 5. Recommended Staged Repair Plan (Next Steps After Approval)

1. **Stage 2 (Phase 2 — Provider Routing, `.env` Fallback Confirmation & Telemetry):**
   - Clarify/confirm `.env` privacy preference (`LOCAL_ONLY_MODE=false`, `ALLOW_CLOUD_FALLBACK=true`, `ENABLE_FALLBACK=true` when cloud fallback is wanted, keeping `PRIVACY_MODE=MEDIUM`), remove the orphaned `stream_model` stub in `ai_service.py`, add `fallback.circuit_breaker.allow_request()` guard in `manager.generate()`, add non-secret per-request provider telemetry (`request_id`, selection reason, local/Gemini timings, fallback trigger, final provider), and isolate fallback unit tests from `.env` overrides.
2. **Stage 3 (Phase 3 & 6 — Continuous Hands-Free Mic, Barge-In & Shared `turn_id`):**
   - Keep a lightweight passive barge-in listener / VAD monitor active during `SPEAKING` and `THINKING` (using echo-cancelled `getUserMedia` + higher speech barge-in threshold to prevent speaker echo self-triggering) that interrupts playback, aborts in-flight HTTP/WS turns via shared `turn_id`, and transitions straight into recording the user's new utterance without clicking the mic repeatedly.
   - Remove the `avatar.interrupted` -> `/api/voice/interrupt` echo loop (`handleStop(fromRemoteInterrupt)`), add backend `active_turn_registry` + `cancellation_token` propagation through `voice_orchestrator` -> `brain_engine` -> `pipeline.py`, and remove the blocking `_turn_lock` serialization across cancelled turns.
3. **Stage 4 (Phase 4 & 5 — Authoritative Playback Clock & Synchronized 3D Lip Sync):**
   - Eliminate duplicate WS+HTTP synthesis on `/api/voice/turn` (keep WebSocket for state/behavior or stream single-source chunks, and tie `AvatarVisemeController.startPlayback()` strictly to `<audio>.onplay` paired with matching `turn_id`/`chunk_id`).
   - Filter all WS `avatar.*` events and HTTP results by active `turn_id` on frontend (`ChatWindow.tsx`, `SakiAvatarViewport.tsx`).
4. **Stage 5 (Phase 7 & 8 — Unified Launcher Hygiene & Real Browser Acceptance Verification):**
   - Consolidate desktop/terminal launcher guidance, verify clean startup/shutdown (zero orphan processes), and run real browser + microphone + speaker + WebGL end-to-end verification, followed by completing all remaining deliverables (`SAKI_REPAIR_CHANGELOG.md`, `SAKI_PROVIDER_FALLBACK_REPORT.md`, `SAKI_LIVE_VOICE_ACCEPTANCE_REPORT.md`, `SAKI_AVATAR_SYNC_ACCEPTANCE_REPORT.md`, `SAKI_STARTUP_AND_ONEDRIVE_REPORT.md`).
