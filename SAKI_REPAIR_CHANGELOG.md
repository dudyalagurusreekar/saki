# SAKI — REPAIR CHANGELOG

Generated from Stage 2–8 implementation and verification against workspace `c:\Users\gurus\work\saki`.

---

## 1. Configuration & Provider Routing Fixes (Phase 2)

- **`.env`**
  - Changed `ENABLE_FALLBACK=false` -> `ENABLE_FALLBACK=true`
  - Changed `LOCAL_ONLY_MODE=true` -> `LOCAL_ONLY_MODE=false`
  - Changed `ALLOW_CLOUD_FALLBACK=false` -> `ALLOW_CLOUD_FALLBACK=true`
  - Preserved `PRIMARY_PROVIDER=ollama`, `FALLBACK_PROVIDER=gemini`, `PRIVACY_MODE=MEDIUM`, Ollama timeouts, and all credentials untouched.

- **`backend/services/providers/base.py`**
  - Added `selection_reason: Optional[str] = None` to `LLMRequest`.
  - Added `telemetry: Optional[Dict[str, Any]] = None` to `LLMResponse`.

- **`backend/services/providers/manager.py`**
  - Added structured per-request provider telemetry via `_record_trace(...)`, emitting JSON records to `logging.getLogger("saki.provider_telemetry")` and storing the latest 50 sanitized traces in `self._recent_traces` exposed via `get_status()["recent_traces"]`.
  - Trace schema records: `request_id`, `mode`, `selected_provider`, `selected_model`, `selection_reason`, `local_start`, `local_end`, `fallback_trigger`, `gemini_invoked`, `gemini_status`, `final_provider`, `total_latency_ms` (without credentials or prompt/response text).
  - Added `fallback.circuit_breaker.allow_request()` enforcement inside `LLMProviderManager.generate()` before calling `fallback.generate(request)`.
  - Instrumented `LLMProviderManager.stream()` to record the same per-request telemetry trace on primary success, fallback success, stream interruption, and dual-provider unavailability.

- **`backend/services/ai_service.py`**
  - Removed the orphaned duplicate `def stream_model(...)` stub above `STREAM_ERROR_PREFIX`.
  - Updated active `stream_model(...)` to accept optional `request_id` and `selection_reason` and forward them to `LLMRequest`.

- **`backend/routes/system.py`**
  - Exposed `"provider_status": provider_manager.get_status()` in `GET /api/brain/status`.

---

## 2. Cancellation, Voice Barge-In & Shared `turn_id` Sync (Phases 3, 4, 5, 6)

- **`backend/services/conversation/types.py`**
  - Added `broadcast_avatar_audio_visemes: bool = True` to `TurnRequest`.

- **`backend/services/conversation/pipeline.py`**
  - Added thread-safe active turn cancellation registry (`create_or_register_turn_token`, `cancel_conversation_turns`, `_unregister_turn_token`) in `UnifiedTurnPipeline`, registered automatically in `execute_stream()` and cleaned up in `finally:`.
  - Passed `request_id=req_id` and `selection_reason=getattr(decision, "reason", None)` to `stream_model(...)`.
  - Gated `avatar.audio`, `avatar.visemes`, and `avatar.state="SPEAKING"` WebSocket broadcasts inside `_synthesize_sentence_chunks()` on `getattr(turn_req, "broadcast_avatar_audio_visemes", True)` so browser HTTP voice turns bind lip-sync to `<audio>.onplay` rather than backend synthesis completion.

- **`backend/services/brain_engine.py`**
  - Forwarded `cancellation_token` and `voice_metadata["broadcast_avatar_audio_visemes"]` into `TurnRequest` in `UnifiedBrainEngine.execute_turn()`.

- **`backend/services/interruption_controller.py`**
  - Updated `trigger_interruption()` to cancel active turns (`unified_turn_pipeline.cancel_conversation_turns(conversation_id)`) and clear `active_speech_tracker.stop_speech()` alongside `tts_service.cancel_active_speech()`.

- **`backend/services/voice_orchestrator.py`**
  - Replaced the whole-turn `with self._turn_lock:` lock across STT/Brain/TTS with per-conversation generation tracking (`_turn_generations`) + non-blocking turn preemption (`tts_service.cancel_active_speech()` + `unified_turn_pipeline.cancel_conversation_turns(conversation_id)`).
  - Superseded turns abort cleanly after STT or Brain execution (`interrupted=True`) without blocking newer turns or playing stale audio.
  - Set `voice_metadata["broadcast_avatar_audio_visemes"] = bool(play_locally)`.

- **`backend/models/schemas.py` & `backend/routes/voice.py`**
  - Added optional `turn_id` on `VoiceTurnRequestSchema` and `VoiceTurnResponseSchema`.
  - Forwarded `request_id=req.turn_id` to `voice_orchestrator.execute_voice_turn(...)`, tagged `viseme_trajectory["turn_id"]` and `behavior["turn_id"]`, and skipped `behavior` return when `turn_res.interrupted` is `True`.
  - Updated `POST /api/voice/stop` to cancel active `UnifiedTurnPipeline` turns and `active_speech_tracker` alongside `tts_service.cancel_active_speech()`.

---

## 3. Frontend Audio Recorder, Playback Clock & Loop Prevention (Phases 3–5)

- **`frontend/src/components/avatar/types.ts` & `frontend/src/lib/avatarWebSocket.ts` & `frontend/src/lib/api.ts`**
  - Added `turn_id?: string` on `VisemeTrajectory` and `VoiceTurnResponse`.
  - Forwarded `turn_id` in WebSocket `avatar.visemes` messages and sent `turn_id` from `executeVoiceTurn()`.

- **`frontend/src/components/core/engine/SakiVoicePlayer.ts`**
  - Added `onPlayStart?: (audio: HTMLAudioElement) => void` parameter to `playSpeech(...)`, invoked inside `audio.onplay`.
  - Updated `stopPlayback(true)` to send direct-first `http://127.0.0.1:8000/api/voice/stop` with `/api/voice/stop` fallback.

- **`frontend/src/components/core/engine/AudioRecorder.ts`**
  - Added barge-in standby mode (`initialStandby`, `setStandbyMode(enabled)`, `onBargeInDetected`) with a ~250ms rolling pre-roll buffer (`preRollChunks`) so hands-free barge-in preserves the initial syllable without restarting `getUserMedia`.

- **`frontend/src/components/ChatWindow.tsx`**
  - Added `activeTurnIdRef` across voice turn submission, WebSocket `onVisemes` / `onBehavior` / `onInterrupted`, and `<audio>.onplay` playback guards.
  - Fixed `handleStop(fromRemoteInterrupt = false)` so remote `avatar.interrupted` WebSocket notifications do not re-call `POST /api/voice/interrupt` in a feedback loop.
  - Moved `setActiveTrajectory` and `setSakiState("SPEAKING")` into `SakiVoicePlayer.playSpeech` `onPlayStart` instead of firing before audio playback begins.

- **`frontend/src/components/avatar/AvatarExperiencePage.tsx` & `frontend/src/components/SakiCorePage.tsx`**
  - Kept continuous hands-free capture open in `initialStandby: true` via `startRecordingRef` after utterance finalization, exited standby when state returns to `IDLE`/`LISTENING`, and wired `onBargeInDetected` -> `onInterrupt()`.

- **`frontend/src/components/avatar/SakiAvatarViewport.tsx`**
  - Bound `visemeControllerRef.current.startPlayback(...)` to `SakiVoicePlayer.getCurrentTime()` when playing and called `visemeControllerRef.current.neutralize()` when `activeTrajectory` clears.

---

## 4. Test Additions

- **`backend/tests/test_provider_architecture.py`**
  - Isolated `settings.LOCAL_ONLY_MODE`, `ALLOW_CLOUD_FALLBACK`, `PRIVACY_MODE`, and `ENABLE_FALLBACK` in `setUp()` / `tearDown()`.

- **`backend/tests/test_resilience_and_search_routing.py`**
  - Added `TestProviderTelemetryAndCircuitGuard` (`test_generate_respects_fallback_circuit_breaker_and_records_trace`, `test_generate_records_gemini_fallback_success_trace`) and `TestVoiceCancellationAndTurnIdSync` (`test_new_voice_turn_cancels_prior_turn_without_blocking`, `test_interruption_controller_cancels_active_pipeline_turn_and_stops_audio`).
