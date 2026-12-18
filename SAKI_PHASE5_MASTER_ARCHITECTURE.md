# SAKI — PHASE 5: COMPLETE DESKTOP AI COMPANION

## MASTER ARCHITECTURE & SPECIFICATION

**Document Version:** 5.0.0  
**Target Platform:** Windows 11 (AMD Ryzen 7 250, NVIDIA RTX 5060 Laptop GPU 8GB VRAM, 16GB RAM)  
**Security & Privacy Tier:** Desktop-First, Local-Bound (`127.0.0.1`), Privacy-Preserving  
**Protected Invariant:** `data/memory.json` SHA-256: `AE8220A32785DE3200090AAD33F3F94FED15A3E65CAD1B498D415F6BDC908799`

---

## 1. EXECUTIVE SYSTEM TOPOLOGY

```
+========================================================================================+
|                       WINDOWS 11 DESKTOP SHELL (Single Window)                         |
|  +----------------------------------------------------------------------------------+  |
|  |                       SAKI DESKTOP CONTAINER (Edge WebView2)                     |  |
|  |                                                                                  |  |
|  |   +------------------------------------+   +----------------------------------+  |  |
|  |   |     3D AVATAR VIEWPORT (Three.js)   |   |   COMPANION INTERACTION UI       |  |  |
|  |   |  - WebGL Canvas 60 FPS             |   |  - Chat Transcript & Thoughts    |  |  |
|  |   |  - Canonical Rigged Model (saki_v2)|   |  - Mic / PTT / Wake-Word Status  |  |  |
|  |   |  - 18 Canonical Animations         |   |  - Settings (Voice, Memory, LLM) |  |  |
|  |   |  - 25 Blend Shapes / Morph Targets |   |  - Barge-In Interruption Button  |  |  |
|  |   |  - 60 FPS Viseme Synchronizer      |   |  - Audio Waveform Meter          |  |  |
|  |   +-----------------+------------------+   +----------------+-----------------+  |  |
|  |                     |                                       |                    |  |
|  |   +-----------------+---------------------------------------+-----------------+  |  |
|  |   |           SINGLE AUTHORITATIVE MICROPHONE OWNER (AudioRecorder.ts)        |  |  |
|  |   |   - Web Audio API (16kHz PCM Stream)   - Local Energy / Web VAD Engine    |  |  |
|  |   |   - Local "Hey Saki" Wake-Word Spotter - Push-to-Talk (Mouse/Space/Hotkey)|  |  |
|  |   +-------------------------------------+-------------------------------------+  |  |
|  +-----------------------------------------|----------------------------------------+  |
+============================================|===========================================+
                                             | HTTP / WebSocket
                                             v (Strictly 127.0.0.1)
+========================================================================================+
|                        SAKI BACKEND SERVICES (FastAPI Daemon)                          |
|  +----------------------------------------------------------------------------------+  |
|  | REST Endpoints (127.0.0.1:8000)        | WebSocket Server (/ws/avatar)           |  |
|  |  - /api/health                          |  - Real-Time Viseme Stream (60 FPS)    |  |
|  |  - /api/voice/turn (WAV -> Text -> TTS)|  - Incremental Audio Chunks             |  |
|  |  - /api/voice/interrupt (Barge-In)      |  - Behavior & Animation Dispatch       |  |
|  |  - /api/chat & /api/memory              |  - Interruption Event Protocol         |  |
|  +-----------------------------------------+----------------------------------------+  |
|                                            |                                           |
|  +-----------------------------------------v----------------------------------------+  |
|  |                        UNIFIED TURN PIPELINE (Phase 3.2 - 4.0.1)                 |  |
|  |  +----------------------------------------------------------------------------+  |  |
|  |  | 1. Speech-To-Text: Faster-Whisper (CUDA / Float16 / Distil-Large-v3)       |  |  |
|  |  | 2. Brain Engine: Multi-Turn Memory Retrieval (JSON / SQLite Shadow)         |  |  |
|  |  | 3. Provider Independence: Ollama (Local) / Gemini Flash (Configured)       |  |  |
|  |  | 4. Sentence Chunking & Phoneme-Viseme Alignment (Phase 3.3)                |  |  |
|  |  | 5. Kokoro TTS (24kHz High-Fidelity Neural Audio)                           |  |  |
|  |  +----------------------------------------------------------------------------+  |  |
|  +----------------------------------------------------------------------------------+  |
+========================================================================================+
                                             ^
                                             | Managed Subprocess Lifecycle
+============================================|===========================================+
|                     DESKTOP LIFECYCLE CONTROLLER (desktop_launcher.py)                |
|  - Validates environment & ports (127.0.0.1:8000, 127.0.0.1:3000)                      |
|  - Spawns backend & frontend sidecars as a Windows Job Object / Process Group         |
|  - Polls /api/health until operational                                                 |
|  - Opens Native Windows Desktop Shell                                                  |
|  - On Window Close: Cleanly kills entire child process tree (ZERO orphaned processes)  |
+========================================================================================+
```

---

## 2. 3D AVATAR WEB ARCHITECTURE (Three.js / React)

### 2.1 Model Topology & Mesh Inventory

The canonical 3D model is loaded from `/models/saki_avatar.glb` (`saki_v2.glb`, 10,240,404 bytes).

- **Meshes (10 Nodes):**
  1. `GEO-body_female_realistic` (Master body mesh with 25 morph targets and skin weights)
  2. `GEO-body_female_realistic.eye.L`
  3. `GEO-body_female_realistic.eye.R`
  4. `Jaw - Realistic`
  5. `Mesh_Hair`
  6. `Mesh_Kurti`
  7. `Mesh_Leggings`
  8. `Mesh_Jhumkas`
  9. `Mesh_Necklace`
  10. `SNEAKERS_Saki_Mesh`

### 2.2 Facial Blend Shapes & Morph Targets (25 Shapes)

Located directly on `GEO-body_female_realistic`:

- **Speech Visemes (9 targets):**
  - `AA`: Wide open vowel (A, Ah)
  - `EE`: Spread vowel (Ee, I)
  - `IH`: Mid-front vowel (Ih, Eh)
  - `OH`: Rounded vowel (Oh, O)
  - `OU`: Small rounded vowel (Oo, U)
  - `FV`: Labiodental fricative (F, V)
  - `MBP`: Bilabial plosive / closed lips (M, B, P)
  - `Rest`: Neutral mouth posture
  - `MouthOpen`: Generalized vertical mouth aperture
- **Emotional Expressions (7 targets):**
  - `Smile`: Friendly, warm, speaking
  - `Frown`: Serious, concerned
  - `Surprise`: Wide eyes and parted mouth
  - `Happy`: Expressive delight
  - `Sad`: Empathetic, solemn
  - `Thinking`: Deep deliberation, cognitive processing
  - `Laughing`: Broad cheerful expression
- **Eye & Brow Dynamics (7 targets):**
  - `Blink`, `Blink_L`, `Blink_R`: Natural periodic and reactive blinking
  - `Wink_L`, `Wink_R`: Playful or selective eye closure
  - `BrowUp`, `BrowDown`: Conversational emphasis and curiosity
- **Anatomy & Stylization (2 targets):**
  - `Saki_Face_Sculpt`: Baseline facial identity contour
  - `Saki_Eyelid_Almond`: Baseline almond eyelid styling

### 2.3 18 Canonical Animation Clips

Managed via Three.js `AnimationMixer` with 0.35s smooth crossfading (`crossFadeTo`):

1. `LIB_idle`: Default standing idle posture
2. `LIB_idle_shift`: Subtle weight shift during extended idle
3. `LIB_greeting_namaste`: Traditional Indian greeting
4. `LIB_namaste_hold`: Held namaste posture during introductions
5. `LIB_greeting_wave`: Friendly hand wave
6. `LIB_communication_explain`: Two-hand explanatory gesture
7. `LIB_communication_point`: Pointing forward for direction/emphasis
8. `LIB_communication_thumbsup`: Affirmative gesture
9. `LIB_thinking`: Hand to chin in thoughtful deliberation
10. `LIB_listening_nod`: Attentive listening head nod
11. `LIB_walk`: Locomotion forward
12. `LIB_turning`: Rotation in place
13. `LIB_sitting_down`: Transition to chair
14. `LIB_sitting_idle`: Seated relaxed posture
15. `LIB_standing_up`: Transition to standing
16. `LIB_reach`: Reaching toward an object
17. `LIB_pickup_place`: Object manipulation
18. `LIB_stop`: Halting motion

### 2.4 Real-Time Audio-Viseme Synchronization Engine

```
Audio Playback Clock (Web Audio API: ctx.currentTime)
        |
        v
Current Playback Offset (t_ms = (ctx.currentTime - startTime) * 1000)
        |
        +---> Lookup Viseme Trajectory Sample (60 FPS, 16.6ms intervals)
        |     Trajectory: [{timestamp_ms: 0, visemes: {AA: 0.1}}, {timestamp_ms: 16.6, ...}]
        |
        +---> Interpolate between Sample[k] and Sample[k+1]
        |
        v
Set Morph Target Influences on GEO-body_female_realistic:
bodyMesh.morphTargetInfluences[idx_AA] = sample.visemes.AA * speechDampener
bodyMesh.morphTargetInfluences[idx_MBP] = sample.visemes.MBP
...
```

---

## 3. SINGLE MICROPHONE OWNER & AUDIO INPUT PIPELINE

### 3.1 Design Principle: Single Authoritative Mic Owner

To prevent Windows audio device contention, sampling clock drift, and dropped buffers, `AudioRecorder.ts` is the **exclusive, single owner** of `navigator.mediaDevices.getUserMedia`.

### 3.2 Pipeline Flow

```
[Microphone Stream (Default / User-Selected Device)]
                     |
         [Web Audio API AudioContext]
                     |
       [AudioWorklet / ScriptProcessor]
        - Resamples to 16,000 Hz Mono
        - Converts to Int16 PCM Chunks
                     |
      +--------------+---------------+
      |                              |
      v                              v
[Continuous Circular Buffer]    [Energy / Zero-Crossing VAD]
      |                              |
      v                              v
[Local "Hey Saki" Spotter]      [Speech Endpoint Detector]
      |                              |
      +------------+-----------------+
                   |
     [State Machine: Idle / Listening / Recording]
                   |
       (User says "Hey Saki" OR PTT Triggered)
                   |
                   v
   [Packaged 16kHz 16-bit Mono WAV Payload]
                   |
                   v
       POST /api/voice/turn
```

### 3.3 Wake-Word Activation ("Hey Saki")

- **Architecture:** Client-side local keyword spotter operating on the continuous 16kHz PCM stream.
- **Privacy Guarantee:** Zero audio leaves the machine for wake-word detection. Operates completely in-memory.
- **Sensitivity:** Configurable threshold (0.0 to 1.0, default 0.65).
- **Mute Control:** Hardware/software mute toggle completely stops mic capture and clears buffers.

### 3.4 Push-to-Talk (PTT) Modes

1. **Mouse / UI:** Click-and-hold microphone button.
2. **Keyboard Spacebar:** Hold Space to talk, release to send (automatically suppressed when typing in text input fields).
3. **Global Windows Hotkey:** Desktop container shortcut (Ctrl+Shift+Space) accessible even when the window is not focused.

---

## 4. CONVERSATIONAL BARGE-IN & INTERRUPTION STATE MACHINE

```
               +----------------------------------------+
               |                 IDLE                   |
               |  - Avatar: LIB_idle + Natural Blink    |
               |  - Audio: Silent                       |
               +-------------------+--------------------+
                                   |
                         User Speech / PTT / Wake
                                   |
                                   v
               +----------------------------------------+
               |               LISTENING                |
               |  - Avatar: LIB_listening_nod           |
               |  - BlendShape: BrowUp 0.15             |
               +-------------------+--------------------+
                                   |
                          Utterance Complete
                                   |
                                   v
               +----------------------------------------+
               |               THINKING                 |
               |  - Avatar: LIB_thinking                |
               |  - BlendShape: Thinking 0.35           |
               +-------------------+--------------------+
                                   |
                           First Audio Ready
                                   |
                                   v
               +----------------------------------------+
               |               SPEAKING                 |
               |  - Avatar: Explanatory / Contextual    |
               |  - 60 FPS Audio-Sync Visemes           |
               |  - Emotion BlendShapes Active          |
               +-------------------+--------------------+
                                   |
      +----------------------------+----------------------------+
      | User Speaks / PTT Pressed                               | Normal Speech
      | (BARGE-IN TRIGGERED)                                    | Finishes
      v                                                         v
+-----------------------------+                               +-----+
|         INTERRUPTED         |                               | IDLE|
| 1. WebAudio.stop() instantly|                               +-----+
| 2. Clear audio queue        |
| 3. POST /api/voice/interrupt|
| 4. WS: avatar.interrupted   |
| 5. Visemes decay to Rest    |
| 6. Transition to LISTENING  |
+--------------+--------------+
               |
               v
          [LISTENING]
```

---

## 5. SINGLE-WINDOW DESKTOP LIFECYCLE & PROCESS SUPERVISOR

### 5.1 Architecture

The application runs as a native single-window desktop companion using an Edge WebView2 container orchestrated by `desktop_launcher.py`.

### 5.2 Startup Sequence

1. Pre-flight checks: Verify Python venv, verify Node modules, verify `127.0.0.1:8000` and `127.0.0.1:3000` availability.
2. Assign process to Windows Job Object (`JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`).
3. Spawn Backend: `venv\Scripts\python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000`.
4. Poll `http://127.0.0.1:8000/api/health` until `200 OK`.
5. Spawn Frontend: `cmd /c npm run dev` (or served production build) bound to `127.0.0.1:3000`.
6. Open Native Desktop Window pointing to `http://127.0.0.1:3000`.

### 5.3 Shutdown Sequence (Zero Orphaned Processes)

- Intercept window close event (`WM_CLOSE` / `WM_DESTROY`).
- Terminate child processes via Windows Process Group / Job Object or recursive `taskkill /F /T /PID`.
- Verify port 8000 and port 3000 are freed.
- Clean exit code 0.

---

## 6. VERIFICATION INVARIANTS & INTEGRITY CHECKS

- **Memory Integrity:** `data/memory.json` SHA-256 strictly preserved as `AE8220A32785DE3200090AAD33F3F94FED15A3E65CAD1B498D415F6BDC908799`.
- **Memory Backend:** `SAKI_MEMORY_BACKEND=json` remains standard default.
- **Asset Integrity:** Canonical `saki_avatar.glb` loaded with 18 animations and 25 blend shapes.
- **Privacy:** All local endpoints bound strictly to `127.0.0.1`.
