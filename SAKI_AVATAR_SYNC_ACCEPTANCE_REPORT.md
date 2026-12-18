# SAKI — AVATAR SYNCHRONIZATION & ANIMATION REPORT

## 1. Root Causes Resolved

1. **Duplicate Viseme Generation & Premature `SPEAKING` State**:
   - Previously, `/api/voice/turn` allowed `UnifiedTurnPipeline` to broadcast `avatar.audio`, `avatar.visemes`, and `avatar.state="SPEAKING"` over WebSocket during backend synthesis, and then `backend/routes/voice.py` generated a second `viseme_trajectory` returned via HTTP.
   - `TurnRequest.broadcast_avatar_audio_visemes` is now `False` for browser-played HTTP `/api/voice/turn` requests (`play_locally=False`), while remaining `True` for streaming text/audio turns.
   - The HTTP `VoiceTurnResponse` carries a single authoritative `audio_base64` + `viseme_trajectory` + `behavior`, all stamped with the matching `turn_id`.

2. **Browser Audio Playback Clock Sync (`SakiVoicePlayer.ts`, `ChatWindow.tsx`, `SakiAvatarViewport.tsx`)**:
   - `SakiVoicePlayer.playSpeech(...)` now invokes `onPlayStart` inside `audio.onplay`.
   - `ChatWindow.sendVoiceTurn` only commits `setActiveTrajectory(turnRes.viseme_trajectory)` and `setSakiState("SPEAKING")` inside `onPlayStart` after checking `activeTurnIdRef.current === turnId`, avoiding lip-sync advancement prior to audible playback or on cancelled turns.
   - `SakiAvatarViewport.tsx` starts trajectory playback from `SakiVoicePlayer.getInstance().getCurrentTime()` when playing and calls `visemeControllerRef.current.neutralize()` when cleared so morph target influences return cleanly to `0`.

3. **`turn_id` Correlation Across Backend & Frontend (`types.ts`, `avatarWebSocket.ts`, `api.ts`, `schemas.py`, `voice.py`)**:
   - `turn_id` now flows consistently from `executeVoiceTurn()` -> `VoiceTurnRequestSchema` -> `VoiceOrchestrator` -> `VoiceTurnResponseSchema` (`viseme_trajectory.turn_id`, `behavior.turn_id`) and WebSocket `avatar.visemes` / `avatar.behavior` / `avatar.interrupted` handlers, allowing `ChatWindow` to drop stale turn payloads immediately.

---

## 2. Preserved Avatar Assets

- Production GLB (`frontend/public/models/saki_avatar.glb`), candidate GLB (`frontend/public/models/saki_avatar_candidate.glb`), and Blender checkpoints were left completely untouched.

---

## 3. Verification Results

- **Behavior, State Machine & WebSocket Suites (`task-26356` & `task-26458`)**:
  - `test_phase8e_behavior_routing.py`, `test_animation_state_machine.py`, `test_animation_state_manager.py`: **PASSED** (included in `86 passed`).
  - `test_phase8c_saki_animations.py`, `test_behavior_planner.py`, `test_gesture_coordinator.py`, `test_phase5c_context_proactive.py`, `test_phase3_4_websocket_avatar.py`: **PASSED** (`86 passed` total across this batch).
- **Spoken WAV Turn Check (`task-26476`)**:
  - Verified `viseme_fps=60`, `viseme_turn_id="vturn_spoken_01"`, `behavior_clip="SAKI_open_palm"`.
- **Frontend Production Build (`task-26335`)**: `npm --prefix frontend run build` exited `0`.
- **Live Browser WebGL Viewport Session (`http://127.0.0.1:3000/avatar`)**: `NOT RE-VERIFIED` in Chrome during this final turn because starting persistent TCP listeners inside the terminal sandbox is blocked (`WinError 10013`) and sandboxed servers are unreachable from external Chrome on Windows. Launch via `run_saki_desktop.bat` on the host desktop to validate live WebGL playback and audio-locked lip sync.
