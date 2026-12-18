# SAKI PHASE 3.1 — AVATAR & ANIMATION RUNTIME INTEGRATION AUDIT
**Author:** Saki Architecture & Core Engineering  
**Date:** November 12, 2026  
**Status:** Audit & Integration Baseline (Read-Only Analysis)  
**Scope:** Godot 4.3 Runtime, 135-Bone SAKI_RIG, 18 Animation Clips, Visemes & Lip-Sync  

---

## 1. Executive Summary & Purpose

The physical presence of Saki is realized through her 3D stylized character model and animation runtime.

This audit evaluates the current state of Saki's 3D avatar pipeline:
- **Protected Character Baseline:** `saki_v2_base.blend` / `Untitled.blend`, 135-bone `SAKI_RIG`, and mesh skinning.
- **Animation & Gesture Registry:** 18 canonical animation sequences (`LIB_*`) and 12 gesture categories in `saki_gesture_registry.json`.
- **Facial Blend Shapes & Drivers:** 25 facial shape keys and 10 canonical visemes (`Viseme_AA` to `Viseme_TH`).
- **Behavior Planner:** `BehaviorPlanner` ([backend/services/behavior_planner.py](file:///c:/Users/gurus/work/saki/backend/services/behavior_planner.py)) and HTTP polling endpoint `/api/v1/saki/behavior/current`.
- **Lip-Sync Disconnect:** Why `saki_lipsync_engine.py` (Phase 13) remains unintegrated in production speech generation.

---

## 2. Avatar Runtime Architecture

```mermaid
flowchart TD
    subgraph BlenderMaster["Master Asset Baseline (Protected)"]
        BlendFile["saki_v2_base.blend\n(Master Model & Rig)"]
        SakiRig["SAKI_RIG (135 Bones)\nBody, Fingers, Kurti, Face"]
        BlendShapes["25 Shape Keys\n10 Visemes + Expressions"]
        AnimLib["Animation Library\n18 Canonical Clips"]
        
        BlendFile --> SakiRig
        BlendFile --> BlendShapes
        BlendFile --> AnimLib
    end

    subgraph GodotRuntime["Godot 4.3 Desktop Runtime"]
        Scene["saki_v2_conversational_runtime.tscn\n(CharacterBody3D)"]
        AnimTree["AnimationTree / StateMachine\nIdle, Gestures, Transitions"]
        FaceController["Facial Shape Driver Controller\nBlinks, Smiles, Brows"]
        Poller["HTTP Behavior Poller\n(Timer: 100ms / 10 Hz)"]
        
        Scene --> AnimTree
        Scene --> FaceController
        Poller --> AnimTree
        Poller --> FaceController
    end

    subgraph FastAPIServer["FastAPI Backend (Port 8000)"]
        BehaviorRoute["/api/v1/saki/behavior/current\n(Polling Endpoint)"]
        BehaviorPlanner["BehaviorPlanner\n(Semantic Action Resolver)"]
        BrainEngine["UnifiedBrainEngine\n(execute_turn)"]
        
        Poller -->|GET Poll| BehaviorRoute
        BehaviorRoute --> BehaviorPlanner
        BrainEngine -->|Calls plan_behavior()| BehaviorPlanner
    end

    subgraph Unintegrated["Unintegrated Lip-Sync Engine"]
        LipEngine["saki_lipsync_engine.py\n(Phase 13 Standalone)"]
        Kokoro["Kokoro TTS Service\n(Generates Raw Audio Only)"]
        
        Kokoro -.->|No Timestamps| LipEngine
        LipEngine -.->|No Viseme Stream| FaceController
    end
```

---

## 3. Subsystem Audit: Character Rig & Asset Integrity

### 3.1 Skeleton Structure (`SAKI_RIG`)
- **Bone Count:** 135 named deformation and control bones.
- **Subsystem Breakdown:**
  - **Spine & Torso:** `root`, `pelvis`, `spine_01` to `spine_03`, `neck`, `head`.
  - **Upper Limbs:** Collar, shoulders, upper arms, forearms, wrist roll bones.
  - **Hand & Digit Chains:** 5 fingers per hand with 3 phalanges each (metacarpal, proximal, intermediate, distal), fully mapped for natural Indian hand mudras (`namaste`, open palm explanation, pointing).
  - **Kurti & Garment Helpers:** Specialized kurti side-slit and hem deformation bones ensuring zero clipping during walking, sitting, and bows.
  - **Facial Control Bones:** Eyeball orbits (`eye.L`, `eye.R`), jaw pivot (`jaw_root`), eyelid tuck helpers.

### 3.2 Canonical Animation Clips (`LIB_*`)
Saki's gesture registry ([saki_gesture_registry.json](file:///c:/Users/gurus/work/saki/saki_gesture_registry.json)) and `BehaviorPlanner` map conversation intent to 18 canonical sequences:

| Clip Name | Category | Duration | Description & Usage |
|---|---|---|---|
| `LIB_idle` | IDLE | Loop | Subtle breathing and weight distribution |
| `LIB_namaste_hold` | GREETINGS | 2.5s | Traditional Indian two-hand greeting at chest |
| `LIB_namaste_transition`| GREETINGS | 1.2s | Smooth blend into and out of namaste pose |
| `LIB_listening_nod` | ACKNOWLEDGEMENT | 1.8s | Attentive head nod with subtle eye squint |
| `LIB_head_tilt_listening`| LISTENING | 2.0s | Inquisitive head tilt showing active focus |
| `LIB_thinking` | THINKING | 3.0s | Hand near chin, eyes shifting upward |
| `LIB_communication_explain`| EXPLANATION | 3.5s | Open two-hand illustrative gesturing |
| `LIB_communication_point`| EXPLANATION | 2.2s | Single-hand directional pointing |
| `LIB_communication_thumbsup`| AGREEMENT | 1.5s | Encouraging affirmation gesture |
| `LIB_greeting_wave` | GREETINGS | 2.2s | Friendly conversational wave |
| `LIB_deep_bow_reverence`| REVERENCE | 3.0s | Respectful bow for deep gratitude |
| `LIB_sitting_down` | POSTURE | 2.5s | Seamless transition from standing to chair |
| `LIB_sitting_idle` | POSTURE | Loop | Natural seated posture with kurti draped |
| `LIB_standing_up` | POSTURE | 2.4s | Clean recovery from chair to standing |
| `LIB_walk` | LOCOMOTION | Loop | Slender, graceful forward walking cycle |
| `LIB_turning` | LOCOMOTION | 1.5s | In-place rotational step turn |
| `LIB_stop` | LOCOMOTION | 1.0s | Smooth deceleration from walk to idle |
| `LIB_reach` | INTERACTION | 2.0s | Hand extension toward tabletop object |

---

## 4. Subsystem Audit: Facial Blend Shapes & Visemes

### 4.1 Facial Rig Driver Architecture
- Saki utilizes 25 facial shape keys driven by control bones in `SAKI_RIG`:
  - `CTRL_face_smile.L / R` $\rightarrow$ Drives `Basis_Smile_L/R` (0.0 to 1.0).
  - `CTRL_face_brow_raise` $\rightarrow$ Drives `Basis_Brow_Up` (-1.0 to 1.0).
  - `CTRL_face_blink.L / R` $\rightarrow$ Drives `Basis_Eyelid_Closed_L/R` (0.0 to 1.0).
  - Autonomous micro-saccades and blinks run at randomized intervals (2.5s - 5.0s) in Godot's `FaceController`.

### 4.2 Canonical Viseme Set
The 10 canonical visemes correspond directly to Disney/Pixar speech standards:
1. `Viseme_AA`: Wide open vowel (father, car).
2. `Viseme_EE`: Spread lips, high tongue (meet, see).
3. `Viseme_IH`: Relaxed open jaw (it, bit).
4. `Viseme_OH`: Rounded mid vowels (go, home).
5. `Viseme_OU`: Pucker/tight rounded (you, boot).
6. `Viseme_FV`: Lower lip tucked under upper incisors (fan, van).
7. `Viseme_MBP`: Bilabial complete seal (mom, bad, pet).
8. `Viseme_L`: Tongue tip to alveolar ridge (light, tell).
9. `Viseme_WQ`: Rounded retroflex glide (wait, run).
10. `Viseme_TH`: Tongue between teeth (think, that).

---

## 5. Subsystem Audit: Behavior Planner & Polling Gateway

### 5.1 Intent-to-Gesture Mapping
`BehaviorPlanner` ([backend/services/behavior_planner.py](file:///c:/Users/gurus/work/saki/backend/services/behavior_planner.py)) resolves actions using a deterministic decision tree:
- **Intent Analysis:** If intent contains `greeting` $\rightarrow$ selects `LIB_namaste_hold` or `LIB_greeting_wave`. If intent contains `thinking` or `research` $\rightarrow$ selects `LIB_thinking`.
- **Emotion Matching:** Maps `friendly` $\rightarrow$ `friendly_smile` (32% smile, 5% brow up). Maps `empathic` $\rightarrow$ `listening_nod` (15% smile, 10% brow inner).
- **Tone Modulation:** If tone is `formal` $\rightarrow$ restricts gestures to namaste, slight bows, and controlled seated posture.

### 5.2 The 10 Hz HTTP Polling Defect
- Godot's `saki_v2_conversational_runtime.gd` invokes `HTTPRequest.request("http://localhost:8000/api/v1/saki/behavior/current")` every 100ms.
- **Drawbacks:**
  1. Generates 600 HTTP requests per minute even when Saki is completely silent.
  2. Introduces 50ms - 120ms round-trip latency jitter on gesture triggering.
  3. Cannot stream frame-by-frame viseme trajectories (10 Hz is far too coarse for 60 FPS speech animation).

---

## 6. The Lip-Sync Engine Disconnect: Root Cause & Solution

### 6.1 Root Cause Identification
1. **Model Limitation:** Kokoro-82M is an end-to-end mel-spectrogram synthesis model. Its ONNX runtime takes text phonemes internally and outputs raw audio arrays; it does **not** expose phoneme-to-sample timestamp alignment.
2. **Missing Integration Bridge:** `saki_lipsync_engine.py` was authored in Phase 13 with full math for viseme weights:
   $$v_i(t) = \sum_k w_k \cdot \exp\left(-\frac{(t - t_k)^2}{2\sigma^2}\right)$$
   However, this script was never imported into `tts_service.py` or `brain_engine.py`.
3. **Result:** Saki's Godot avatar speaks with static or randomized jaw flap rather than true phonetic coarticulation.

### 6.2 Proposed Lip-Sync Architecture for Phase 3.4
```mermaid
sequenceDiagram
    autonumber
    participant Brain as UnifiedBrainEngine
    participant Kokoro as Kokoro TTS Service
    participant Aligner as Phoneme Timing Estimator
    participant LipSync as saki_lipsync_engine.py
    participant Godot as Godot WebSocket Client

    Brain->>Kokoro: Synthesize Sentence Text
    Kokoro->>Aligner: Extract phonemes (espeak-ng) + Audio Duration
    Aligner->>LipSync: Phoneme sequence with normalized durations
    LipSync->>LipSync: Compute 60 FPS Viseme Trajectories
    Kokoro->>Godot: Audio Chunk (WAV)
    LipSync->>Godot: Viseme Stream Packet [{timestamp, viseme_weights}]
    Note over Godot: Plays audio & synchronizes 60 FPS facial drivers!
```

---

## 7. Baseline Verification & Invariants

- [x] Pre-Phase-3.1 Backup Verified: `BACKUP_PRE_PHASE3_1_INTEGRATION_AUDIT_20261112_233926`
- [x] Master 3D Model Verified: `saki_v2_base.blend` / `Untitled.blend` untouched.
- [x] Animation clips, mesh vertices, textures, and Godot project files unmodified.
- [x] 10 Canonical Viseme definitions verified against `saki_control_schema.py`.

