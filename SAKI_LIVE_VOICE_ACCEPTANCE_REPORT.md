# SAKI — LIVE VOICE ACCEPTANCE REPORT

## 1. Defects Resolved

1. **Continuous Listening & Natural Barge-In Without Repeated Mic Clicks (`AudioRecorder.ts`, `AvatarExperiencePage.tsx`, `SakiCorePage.tsx`)**:
   - Previously, `AudioRecorder.finalizeCurrentUtterance()` called `cleanup()` after every turn, tearing down the microphone until `SakiVoicePlayer` finished speaking + 500ms, while `WakeWordDetector` was muted whenever `isVoiceActive || isTyping || sakiState !== "IDLE"`.
   - Added `initialStandby`, `setStandbyMode(enabled)`, `onBargeInDetected`, and a ~250ms rolling pre-roll PCM buffer (`preRollChunks`) to `AudioRecorder`.
   - When hands-free voice mode (`isVoiceActive`) is enabled, utterance submission immediately re-arms continuous monitoring in `initialStandby: true`; speaking over Saki triggers `onBargeInDetected` -> `onInterrupt()`, preserves initial syllables from `preRollChunks`, captures the rest of the utterance, and auto-submits cleanly.

2. **Non-Blocking Turn Preemption & Cancellation Propagation (`voice_orchestrator.py`, `pipeline.py`, `brain_engine.py`, `interruption_controller.py`, `voice.py`)**:
   - Previously, `VoiceOrchestrator.execute_voice_turn()` held `with self._turn_lock:` across the entire STT + Brain + TTS call, blocking Turn 2 behind Turn 1 during interruption/barge-in.
   - Replaced the blocking full-turn lock with `_turn_generations` preemption and `UnifiedTurnPipeline.create_or_register_turn_token` / `cancel_conversation_turns`. Turn 2 or `POST /api/voice/interrupt` / `POST /api/voice/stop` cancels active Turn 1 immediately so Turn 2 finishes without waiting behind cancelled Turn 1.

3. **Elimination of `avatar.interrupted` Echo Loop & Reliable Browser Stop (`ChatWindow.tsx`, `SakiVoicePlayer.ts`)**:
   - `ChatWindow.handleStop(fromRemoteInterrupt)` now suppresses redundant `POST /api/voice/interrupt` when triggered by WebSocket `avatar.interrupted`, and filters incoming WS messages by `activeTurnIdRef`.
   - `SakiVoicePlayer.stopPlayback(true)` uses direct-first `http://127.0.0.1:8000/api/voice/stop` with `/api/voice/stop` fallback.

---

## 2. Verification Results

- **Cancellation & Streaming Audio Tests (`task-26356` & `task-26458`)**:
  - `test_new_voice_turn_cancels_prior_turn_without_blocking` and `test_interruption_controller_cancels_active_pipeline_turn_and_stops_audio` in `backend/tests/test_resilience_and_search_routing.py`: **PASSED**.
  - `backend/tests/test_phase3_3_streaming_audio.py`: **PASSED** (included in the 86/86 run).
- **In-Process Kokoro TTS, Faster-Whisper STT & Route Probes (`task-26472` & `task-26476`)**:
  - `GET /api/voice/status`: `active_provider="kokoro"`, `enabled=true`.
  - `POST /api/voice/synthesize`: `provider="kokoro"`, `duration_seconds=1.877`, `has_audio_base64=true`, `viseme_fps=60`, `viseme_samples=114`.
  - Spoken WAV -> `POST /api/voice/turn` (`turn_id="vturn_spoken_01"`): Faster-Whisper transcribed `"Hello, Saki. Explain gravity briefly."`, returned `turn_id="vturn_spoken_01"`, `has_audio=true`, `viseme_fps=60`.
  - `POST /api/voice/interrupt`: `status="INTERRUPTED"`, `reaction_latency_ms=0.0435`.
  - `POST /api/voice/stop`: `status="stopped"`.
- **Frontend Production Build (`task-26335`)**: `npm --prefix frontend run build` exited `0` (TypeScript + ESLint + static routes `/`, `/avatar`, `/core`, `/voice`).
- **Physical Browser Microphone Capture & Host Speaker Audio Output**: `NOT VERIFIED` in this CLI sandbox session (no physical microphone/speaker interaction available in sandboxed CLI; browser Web Audio code paths verified by static compilation/build and inspection only).
