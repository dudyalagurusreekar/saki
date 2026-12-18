# SAKI — PHASE 4 IMPLEMENTATION ROADMAP & EXECUTION PLAN
**Author:** Saki Architecture & Systems Audit Team  
**Roadmap Target:** Phase 4 Pre-Development through Unified Desktop Deployment  
**Roadmap Mode:** READ-ONLY Planning & Governance (Zero Code / Config / Asset Modification)  
**Safety Invariants Status:**
- `data/memory.json` SHA-256: `AE8220A32785DE3200090AAD33F3F94FED15A3E65CAD1B498D415F6BDC908799` (**VERIFIED INTACT**)
- Blender Character Rig & Model: **VERIFIED UNCHANGED** (133 bones, 25 blend shapes)
- 18 Canonical Animation Clips: **VERIFIED UNCHANGED**
- Default Production Backend: `SAKI_MEMORY_BACKEND=json` (**VERIFIED**)
- Test Suite: **158/158 Passing (100%)**

---

## 1. EXECUTIVE ROADMAP OVERVIEW

This roadmap provides a phased, risk-managed execution strategy to transform Saki into a **desktop-first, private AI companion**. The work is partitioned into five distinct, sequential sub-phases designed to deliver verifiable increments while safeguarding existing backend intelligence and 3D assets.

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        PHASE 4 EXECUTION TIMELINE & MILESTONES                         │
│                                                                                        │
│  Phase 4.0: Frontend Audio Input & VAD Remediation                                    │
│  [Web Audio Node Graph Fix] ──► [AudioContext Unlocking] ──► [Push-to-Talk & Meter]    │
│                                                                                        │
│  Phase 4.1: Three.js / R3F 3D Avatar Web Component                                     │
│  [Asset Staging] ──► [<SakiAvatarViewport />] ──► [18 Clips Mixer] ──► [Unified HUD]  │
│                                                                                        │
│  Phase 4.2: Real-Time Viseme & Animation Synchronization                              │
│  [WebSocket Client] ──► [60 FPS Cosine Visemes] ──► [Gestures] ──► [Barge-In Flush]   │
│                                                                                        │
│  Phase 4.3: Local Wake-Word Engine Integration ("Hey Saki")                            │
│  [openWakeWord ONNX] ──► [Hands-Free Loop] ──► [Audio Chime] ──► [Privacy Mute]        │
│                                                                                        │
│  Phase 4.4: Desktop Packaging & Unified Launcher                                       │
│  [Desktop Wrapper] ──► [Single-Click Startup] ──► [Tray & Hotkey] ──► [Clean Teardown]│
└────────────────────────────────────────────────────────────────────────────────────────┘
```

---

## 2. DETAILED PHASE SPECIFICATIONS

### Phase 4.0: Frontend Audio Input & VAD Remediation
*Objective:* Restore working microphone capture and speech recognition in the existing Next.js web application.

- **Key Tasks:**
  1. **Web Audio Graph Repair (`AudioRecorder.ts`):** Connect `source -> scriptProcessor -> muteGain (gain = 0.0) -> ctx.destination`. Keep speakers completely silent while maintaining active audio graph execution across Chromium, Firefox, and Edge.
  2. **Synchronous AudioContext Initialization:** Ensure `new AudioContext()` or `ctx.resume()` is triggered synchronously within the user click gesture before waiting on asynchronous promises.
  3. **VAD Threshold Calibration:** Lower baseline RMS speech threshold from `0.015` to `0.006`. Add dynamic noise-floor baseline calculation on microphone initialization to handle varied ambient rooms.
  4. **Push-to-Talk (PTT) UX Enhancements (`InputBox.tsx`):**
     - Add Spacebar Push-to-Talk support (Hold spacebar to record, release to send).
     - Add a real-time audio volume visualizer meter to the input dock.
     - Prevent submission of audio under 0.15s or 0-sample buffers.
- **Verification Gates:**
  - Real browser microphone test produces valid 16kHz mono WAV bytes (>10 KB).
  - Faster-Whisper transcribes spoken words accurately.
  - Saki responds with text, emotion classification, and Kokoro speech.
  - 158/158 backend tests remain passing.

---

### Phase 4.1: Three.js / React Three Fiber 3D Avatar Web Component
*Objective:* Render the canonical 3D Saki avatar directly inside the Next.js desktop interface alongside the chat window.

- **Key Tasks:**
  1. **Dependencies & Asset Staging:** Install `three`, `@react-three/fiber`, `@react-three/drei`. Copy `saki_v2.glb` to `frontend/public/assets/avatar/saki_v2.glb`.
  2. **Avatar Viewport Component (`frontend/src/components/avatar/`):**
     - Build `SakiAvatarViewport.tsx` with WebGL Canvas, customized camera, and responsive aspect ratio.
     - Build `SakiModel.tsx` using `useGLTF` to load the 133-bone rig and meshes.
     - Apply optimized cyber lighting rig (directional key light, ambient fill, teal rim light).
  3. **Animation Mixer Wiring (`AvatarAnimationController.ts`):**
     - Load all 18 canonical animation clips via `useAnimations`.
     - Implement smooth constant-velocity crossfades (0.35s duration) between actions.
     - Set `LIB_idle_breathe` as the default resting animation loop.
  4. **Single-Window Layout Integration:**
     - Update `ChatWindow.tsx` to support a split-screen or side-by-side HUD layout: Left Pane = 3D Saki Avatar Viewport; Right Pane = Cyber Chat Stream, Voice Controls, and System Diagnostics.
- **Verification Gates:**
  - Avatar loads in browser within 800ms.
  - 133-bone rig deforms naturally without mesh distortion or garment clipping.
  - Idle animation loops smoothly at 60 FPS with <85 MB browser memory overhead.

---

### Phase 4.2: Real-Time Viseme & Animation Synchronization in Three.js
*Objective:* Synchronize facial lip-sync and body gestures with Kokoro TTS audio playback inside the web component.

- **Key Tasks:**
  1. **Avatar WebSocket Client (`useAvatarWebSocket.ts`):** Connect to `ws://127.0.0.1:8000/api/v1/saki/avatar/stream?conversation_id={activeConvId}`.
  2. **60 FPS Viseme Trajectory Interpolator (`AvatarVisemeController.ts`):**
     - Ingest `avatar.viseme_trajectory` frame payloads.
     - Synchronize viseme schedules with `SakiVoicePlayer.getElapsedTime()`.
     - Apply cosine s-curve interpolation between trajectory keyframes.
     - Update `mesh.morphTargetInfluences` for the 10 canonical viseme blend shapes and 15 emotional morphs.
  3. **Action Trigger Integration:** Ingest `avatar.animation_trigger` events and trigger the corresponding canonical clip (e.g., `LIB_namaste_hold`, `LIB_communication_explain`).
  4. **Interruption & Barge-In Flush:** Handle `conversation.interrupted` by halting viseme animation and smoothly interpolating all blend shapes back to 0.0 in 100ms.
- **Verification Gates:**
  - Audio and lip-sync alignment within ±30ms perceptual tolerance.
  - Natural mouth shapes for vowels and bilabial plosives (`PP`, `aa`, `O`, `FF`).
  - Gesture triggers execute without animation popping.
  - Interruption immediately halts speech and returns avatar to neutral listening pose.

---

### Phase 4.3: Local Wake-Word Engine Integration ("Hey Saki")
*Objective:* Enable hands-free voice interaction using an on-device, private wake-word detection engine.

- **Key Tasks:**
  1. **openWakeWord Service:** Set up local `openWakeWord` daemon using lightweight ONNX runtime (`onnxruntime`).
  2. **Low-Power Audio Ring Buffer:** Continuously stream 80ms chunks from local microphone into openWakeWord with zero disk writing.
  3. **Wake Event Protocol:** When confidence exceeds `0.6`, emit a local WebSocket/IPC event `saki.wake_detected`.
  4. **HUD Audio & Visual Feedback:**
     - Frontend plays an instantaneous audio chime.
     - Avatar triggers `LIB_reaction_curious_lean` or `LIB_idle_listen`.
     - HUD displays active listening glow (teal border).
  5. **Utterance Capture & Routing:** Hand off ongoing speech to Silero VAD. Upon 800ms silence, submit isolated audio segment to `/api/voice/turn`.
  6. **Hardware Privacy Switch:** System tray toggle and UI button for hardware mic mute (closes OS audio stream completely).
- **Verification Gates:**
  - "Hey Saki" activates in <150ms.
  - False positive rate < 1 per 24 hours of ambient room audio.
  - Background CPU utilization < 2.0% on host machine.

---

### Phase 4.4: Desktop Packaging & Unified Launcher
*Objective:* Package Saki into a single-click native Windows desktop application.

- **Key Tasks:**
  1. **Desktop Container (Tauri / Electron / PySide):** Wrap the Next.js frontend in a lightweight native desktop container.
  2. **Unified Startup Script (`launch_saki.bat` / PowerShell):**
     - Verify local Ollama daemon is running with required models (`phi3:latest`).
     - Start FastAPI backend daemon on `http://127.0.0.1:8000`.
     - Launch desktop companion UI window.
  3. **System Tray & Global Hotkeys:**
     - Tray icon with quick actions: Open HUD, Mute Mic, Exit Saki.
     - Global hotkey (`Alt + Space` or `Win + Saki`) to summon or minimize companion.
  4. **Atomic Shutdown Handler:** Ensure closing the desktop window gracefully terminates backend servers, releases audio hardware streams, and commits memory without orphaned processes.
- **Verification Gates:**
  - One-click launch brings full UI and 3D avatar online in < 5 seconds.
  - One-click exit cleanly terminates all Python, Node, and audio processes.
  - Zero cloud dependencies; 100% functional with network cables disconnected.

---

## 3. RISK MATRIX & MITIGATION CONTROLS

| Risk Description | Severity | Probability | Architectural Mitigation Control |
| :--- | :---: | :---: | :--- |
| **WebGL Context Loss on GPU Sleep** | Medium | Low | Implement `canvas.addEventListener("webglcontextrestored")` to re-instantiate Three.js scene without page reload. |
| **Microphone Driver Contention** | High | Medium | Single microphone orchestrator process: openWakeWord releases stream or shares circular buffer with VAD. |
| **Memory Leak in Long-Running Tab** | High | Low | Dispose of unreferenced Three.js geometries/textures; cap message history in DOM with virtual scrolling. |
| **Accidental Memory Invariant Modification** | Critical | Very Low | Enforce strict SHA-256 pre/post checks on `data/memory.json`; keep `SAKI_MEMORY_BACKEND=json` hardcoded. |
| **Garment Clipping during Dynamic Rigging** | Low | Low | Use verified `saki_v2.glb` with locked vertex weights; do not recalculate skinning in Three.js. |

---

## 4. FINAL ACCEPTANCE CHECKLIST

- [ ] `data/memory.json` SHA-256 remains `AE8220A32785DE3200090AAD33F3F94FED15A3E65CAD1B498D415F6BDC908799`.
- [ ] Blender rig (133 bones) and canonical GLB preserved byte-for-byte.
- [ ] 18 canonical animation clips verified working in Three.js animation controller.
- [ ] 10 canonical visemes and 15 emotional blend shapes accurately driven by streaming trajectories.
- [ ] Microphone push-to-talk captures audio reliably in Next.js on Chrome, Edge, and desktop shell.
- [ ] "Hey Saki" wake-word triggers hands-free interaction locally with zero cloud API keys.
- [ ] Unified single desktop window houses both 3D presence and full conversational workspace.
- [ ] All 158 backend regression tests continue to pass 100%.
