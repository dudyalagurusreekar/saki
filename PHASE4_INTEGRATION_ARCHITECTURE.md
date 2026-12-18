# SAKI — PHASE 4 INTEGRATION ARCHITECTURE SPECIFICATION
**Author:** Saki Architecture & Systems Audit Team  
**Specification Target:** Unified Desktop AI Companion Architecture  
**Architecture Mode:** READ-ONLY Verification (Zero Code / Config / Asset Modification)  
**Safety Invariants Status:**
- `data/memory.json` SHA-256: `AE8220A32785DE3200090AAD33F3F94FED15A3E65CAD1B498D415F6BDC908799` (**VERIFIED INTACT**)
- Blender Character Rig & Model: **VERIFIED UNCHANGED** (133 bones, 25 blend shapes)
- 18 Canonical Animation Clips: **VERIFIED UNCHANGED**
- Default Production Backend: `SAKI_MEMORY_BACKEND=json` (**VERIFIED**)
- Test Suite: **158/158 Passing (100%)**

---

## 1. SYSTEM TOPOLOGY OVERVIEW

The unified Saki AI Companion architecture brings together conversational intelligence, natural two-way voice communication, long-term memory, and real-time 3D avatar animation into a single cohesive desktop-first experience.

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                          SAKI DESKTOP COMPANION APPLICATION                            │
│                                                                                        │
│  ┌────────────────────────────────────────┐  ┌──────────────────────────────────────┐  │
│  │     Next.js Web / Desktop Frontend     │  │       3D Avatar Viewport (WebGL)     │  │
│  │                                        │  │                                      │  │
│  │  • Interactive Cyber Chat HUD          │  │  • Three.js / React Three Fiber      │  │
│  │  • Web Audio Capture & VAD             │  │  • 133-Bone Humanoid Armature        │  │
│  │  • Push-to-Talk & Keyboard Shortcuts   │  │  • 18 Canonical Animation Clips      │  │
│  │  • SakiVoicePlayer (24kHz Web Audio)   │  │  • 25 Morph Targets (10 Visemes)     │  │
│  │  • Real-Time Audio Spectrum Meter      │  │  • 60 FPS Trajectory Interpolation   │  │
│  │  • Session & Memory Management         │  │  • Emotion & Gesture Blending        │  │
│  └───────────────────┬────────────────────┘  └───────────────────▲──────────────────┘  │
│                      │                                           │                     │
│                      │ HTTP / REST & SSE                         │ WebSocket Stream    │
│                      │ (/api/chat, /api/voice/turn)              │ (/api/v1/saki/...)  │
│                      ▼                                           │                     │
│  ┌───────────────────────────────────────────────────────────────┴──────────────────┐  │
│  │                          FastAPI Local Backend Server                             │  │
│  │                                                                                  │  │
│  │  ┌────────────────────────────────────────────────────────────────────────────┐  │  │
│  │  │                     Authoritative UnifiedTurnPipeline                      │  │  │
│  │  │  • Memory Retrieval (JSON default)  • Provider Orchestration (Local Ollama)│  │  │
│  │  │  • BehaviorPlanner (18 Actions)     • Conversation Persistence (JSON)     │  │  │
│  │  └────────────────────────────────────────────────────────────────────────────┘  │  │
│  │                                                                                  │  │
│  │  ┌────────────────────────┐  ┌────────────────────────┐  ┌─────────────────────┐ │  │
│  │  │ Faster-Whisper STT     │  │ Kokoro TTS Engine      │  │ Avatar WebSocket    │ │  │
│  │  │ (int8 / CTranslate2)   │  │ (24kHz WAV Synthesis)  │  │ (1MB Buffer Bridge) │ │  │
│  │  └────────────────────────┘  └────────────────────────┘  └─────────────────────┘ │  │
│  │                                                                                  │  │
│  │  ┌────────────────────────┐  ┌────────────────────────┐  ┌─────────────────────┐ │  │
│  │  │ openWakeWord Engine    │  │ Silero VAD Service     │  │ Interruption Control│ │  │
│  │  │ ("Hey Saki" Listener)  │  │ (Speech Segmentation)  │  │ (<10ms Audio Halt)  │ │  │
│  │  └────────────────────────┘  └────────────────────────┘  └─────────────────────┘ │  │
│  └──────────────────────────────────────────────────────────────────────────────────┘  │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

---

## 2. END-TO-END DATA FLOW MAPS

### 2.1 Flow 1: Push-to-Talk Voice Turn Execution

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant UI as InputBox / ChatWindow
    participant WebAudio as AudioRecorder (Web Audio)
    participant FastAPIVoice as /api/voice/turn
    participant STT as Faster-Whisper (stt_service)
    participant Pipeline as UnifiedTurnPipeline
    participant TTS as Kokoro TTS (tts_service)
    participant WS as Avatar WebSocket Bridge
    participant Viewport as 3D Avatar Viewport
    participant AudioPlayer as SakiVoicePlayer

    User->>UI: Hold Spacebar or Click Mic Button
    UI->>WebAudio: start() (AudioContext unlocked)
    WebAudio->>WebAudio: Capture 16kHz PCM frames
    User->>UI: Release Spacebar / Tap Send
    UI->>WebAudio: stop() -> Encode 16-bit Mono WAV
    UI->>FastAPIVoice: POST /api/voice/turn (Base64 WAV)
    
    Note over FastAPIVoice,STT: Resource Lock: stt_faster_whisper
    FastAPIVoice->>STT: transcribe_speech(audio_bytes)
    STT-->>FastAPIVoice: transcript: "Namaste Saki, how are you?"
    
    FastAPIVoice->>Pipeline: execute_sync(UnifiedTurnRequest(VOICE))
    Pipeline->>Pipeline: Memory Retrieval (load_memory)
    Pipeline->>Pipeline: Behavior Planning -> LIB_namaste_hold
    Pipeline->>Pipeline: LLM Inference (phi3)
    Pipeline->>TTS: Synthesize sentence speech
    TTS-->>Pipeline: 24kHz WAV + Viseme Trajectories
    Pipeline->>Pipeline: Update memory.json
    
    par Stream to 3D Avatar Viewport
        Pipeline->>WS: broadcast(avatar.animation_trigger, LIB_namaste_hold)
        WS-->>Viewport: Crossfade skeletal animation (0.3s)
        Pipeline->>WS: broadcast(avatar.viseme_trajectory, frames)
        WS-->>Viewport: Schedule 60 FPS blend shape weights
    and Return HTTP Response to UI
        Pipeline-->>FastAPIVoice: VoiceTurnResponse
        FastAPIVoice-->>UI: JSON { transcript, response_text, audio_base64 }
    end

    UI->>AudioPlayer: playSpeech(audio_base64)
    AudioPlayer->>User: Playback speech via host speakers
    Viewport->>User: Synchronized 3D Namaste & Lip-Sync Animation
```

---

### 2.2 Flow 2: Wake-Word Activation ("Hey Saki") Flow

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant MicService as Background Mic Listener
    participant WakeEngine as openWakeWord Engine
    participant UI as Saki Desktop HUD
    participant FastAPIVoice as /api/voice/turn

    Note over MicService,WakeEngine: Low-power continuous circular buffer (16kHz)
    User->>MicService: "Hey Saki"
    MicService->>WakeEngine: Evaluate 80ms audio frame
    WakeEngine-->>MicService: Wake score: 0.88 (> 0.6 threshold)
    
    MicService->>UI: Emit IPC / WS event "saki.wake_detected"
    UI->>UI: Play pleasant audio chime & pulse teal HUD border
    UI->>UI: Enter LISTENING state
    
    MicService->>MicService: Stream speech to Silero VAD
    User->>MicService: "What is on my schedule today?"
    MicService->>MicService: Detect 800ms trailing silence (Speech End)
    MicService->>FastAPIVoice: POST /api/voice/turn (captured utterance WAV)
    Note over FastAPIVoice: Normal Unified Voice Turn Pipeline runs...
```

---

### 2.3 Flow 3: Conversational Barge-In & Instant Interruption Flow

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant UI as Chat & InputBox
    participant VoiceRoute as /api/voice/interrupt
    participant InterruptionCtrl as interruption_controller
    participant AudioPlayer as SakiVoicePlayer
    participant WS as Avatar WebSocket Bridge
    participant Viewport as 3D Avatar Viewport

    Note over AudioPlayer,Viewport: Saki is currently speaking & animating
    User->>UI: User speaks / presses Stop / triggers PTT
    UI->>AudioPlayer: stopPlayback(immediate=true)
    Note over AudioPlayer: Audio cut off in < 5ms
    
    UI->>VoiceRoute: POST /api/voice/interrupt
    VoiceRoute->>InterruptionCtrl: trigger_interruption(reason="user_barge_in")
    InterruptionCtrl->>InterruptionCtrl: cancel_active_speech()
    
    InterruptionCtrl->>WS: broadcast(conversation.interrupted)
    WS-->>Viewport: Event: conversation.interrupted
    Viewport->>Viewport: Flush viseme queue
    Viewport->>Viewport: Lerp all 25 blend shapes to 0.0 in 100ms
    Viewport->>Viewport: Crossfade animation to LIB_idle_listen
    
    UI->>UI: Set SakiState to LISTENING
```

---

## 3. 3D AVATAR COMPONENT ARCHITECTURE (THREE.JS / REACT THREE FIBER)

### 3.1 Component Hierarchy

```
frontend/src/components/avatar/
├── SakiAvatarViewport.tsx          # Canvas container, OrbitControls, Camera & Lighting
├── SakiModel.tsx                   # R3F primitive loading /saki_v2.glb via useGLTF
├── controllers/
│   ├── AvatarAnimationController.ts# AnimationMixer, crossfading 18 canonical clips
│   ├── AvatarVisemeController.ts   # RAF loop applying 25 morph targets at 60 FPS
│   └── AvatarLightingRig.tsx       # Three-point cyber lighting (key, fill, rim)
└── hooks/
    ├── useAvatarWebSocket.ts       # Subscribes to /api/v1/saki/avatar/stream
    └── useAudioSpectrum.ts         # Optional Web Audio AnalyserNode integration
```

### 3.2 Canonical Viseme & Blend Shape Mapping Matrix

When a viseme frame arrives via WebSocket (`viseme_id: int`, `weight: float`), `AvatarVisemeController.ts` maps the ID directly to the GLB's `morphTargetInfluences`:

| Viseme ID | Phoneme Group | Canonical Morph Target Name | Visual Target Deformation |
| :---: | :---: | :---: | :---: |
| **0** | Silence / Neutral | `viseme_sil` | Neutral mouth rest position |
| **1** | P, B, M | `viseme_PP` | Complete bilabial closure |
| **2** | F, V | `viseme_FF` | Lower lip retracted under upper incisors |
| **3** | TH, DH | `viseme_TH` | Tongue tip between dental arches |
| **4** | T, D, N, L | `viseme_DD` | Tongue tip to alveolar ridge |
| **5** | K, G, NG | `viseme_kk` | Velar tongue body constriction |
| **6** | CH, J, SH | `viseme_CH` | Palato-alveolar rounded protrusion |
| **7** | S, Z | `viseme_SS` | Dental groove with slight teeth spread |
| **8** | N, M (nasal) | `viseme_nn` | Slight jaw open with nasal aperture |
| **9** | R, ER | `viseme_RR` | Retroflex tongue with rounded lips |
| **10**| AA, AH (open) | `viseme_aa` | Wide vertical jaw opening |
| **11**| EH, AE | `viseme_E` | Horizontal lip spread, mid-low jaw |
| **12**| IY, IH | `viseme_I` | Narrow vertical aperture, wide smile spread |
| **13**| AO, OW | `viseme_O` | Round open lips |
| **14**| UW, UH | `viseme_U` | Tight circular lip pucker |

### 3.3 Trajectory Playback & Cosine Interpolation Algorithm
In the browser `requestAnimationFrame` loop (60 FPS):
```typescript
const currentTimeSec = audioPlayer.getElapsedTime();
// Locate surrounding trajectory keyframes [k0, k1] for currentTimeSec
if (k0 && k1) {
  const t = (currentTimeSec - k0.time) / (k1.time - k0.time);
  // Smooth cosine s-curve interpolation
  const smoothT = 0.5 * (1 - Math.cos(Math.PI * t));
  const weight = k0.weight + (k1.weight - k0.weight) * smoothT;
  
  // Apply directly to target mesh morph target
  mesh.morphTargetInfluences[targetIndex] = weight;
}
```

---

## 4. BEHAVIOR & ANIMATION CROSSFADE SPECIFICATION

The 18 canonical animation clips are scheduled through `THREE.AnimationMixer` using smooth constant-velocity crossfades to prevent visual popping:

```
[Previous Action] ─────────── Crossfade (0.35s) ───────────► [New Action]
LIB_idle_breathe                                            LIB_communication_explain
weight: 1.0 -> 0.0                                          weight: 0.0 -> 1.0
```

### Action Dispatch Rules:
1. **Greeting Intent:** Plays `LIB_namaste_hold` or `LIB_wave_casual` based on detected culture/language (`te`/`kn` triggers Namaste).
2. **Explanation / Reasoning:** Crossfades to `LIB_communication_explain` while speaking.
3. **Agreement / Confirmation:** Triggers `LIB_communication_nod_agree` or `LIB_communication_thumbsup`.
4. **Uncertainty / Thinking:** Triggers `LIB_emotion_thoughtful_chin`.
5. **Turn Completion:** Smoothly crossfades back to `LIB_idle_breathe` or `LIB_idle_look_around` within 0.4s of speech completion.

---

## 5. RECONCILIATION & SAFETY VERIFICATION

1. **Memory Backend Invariant:** All conversation turns from both text and voice interfaces persist strictly through `backend/services/memory_service.py` to `data/memory.json`. Zero SQLite or external database dependencies in production.
2. **Model & Rig Invariant:** Three.js loads the unaltered `saki_v2.glb`. No vertex edits, no bone re-parenting, no mesh optimization that disrupts morph target indices.
3. **Zero Architectural Duplication:** All user inputs (text or voice) converge at `UnifiedTurnPipeline.execute_sync()` or `execute_stream()`. Single BehaviorPlanner, single prompt builder, single provider inference chain.
