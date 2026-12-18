# Saki Blender Control API Specification (Phase 15)

**Version:** 1.0.0  
**Target Engine:** Blender 5.2.1 LTS  
**Protocol:** REST / JSON over Localhost (`127.0.0.1:8765`) or Direct In-Blender Python API  
**Status:** LOCKED & PRODUCTION READY  

---

## 1. System Architecture

The Saki Blender Control Layer decouples external intelligence, AI models, and real-time frontend services from Blender's internal data structures:

```
[ External Client / AI Router / Script ]
                   │
                   ▼  (JSON over HTTP / WebSocket)
        ┌─────────────────────┐
        │  Saki Local Server  │  127.0.0.1:8765
        └──────────┬──────────┘
                   │
                   ▼
        ┌─────────────────────┐
        │  Command Validator  │  saki_control_schema.py (Strict Whitelisting)
        └──────────┬──────────┘
                   │  Sanitized Command
                   ▼
        ┌─────────────────────┐
        │ Command Dispatcher  │  saki_dispatcher.py (Priority & Coexistence)
        └──────────┬──────────┘
                   │
                   ▼
        ┌─────────────────────┐
        │   Saki Controller   │  saki_controller.py
        └──────────┬──────────┘
                   │
      ┌────────────┼────────────┬────────────┐
      ▼            ▼            ▼            ▼
┌───────────┐┌───────────┐┌───────────┐┌───────────┐
│Facial CTRL││Viseme CTRL││  Layered  ││Gaze / Head│
│& Drivers  ││& Drivers  ││  Actions  ││Pose Bones │
└───────────┘└───────────┘└───────────┘└───────────┘
```

### Core Design Principles
1. **Model & Provider Agnostic:** Zero Gemini-specific or external LLM-specific logic lives inside Blender.
2. **Deterministic Execution:** Commands execute predictably with fixed numerical bounds, explicit whitelists, and deterministic error codes.
3. **Non-Destructive Guarantee:** Rig architecture, mesh geometry, shape keys, skinning weights, materials, and cameras are immutable.
4. **Sandboxed Security:** Absolute ban on `eval()`, `exec()`, shell calls, and dynamic module loading.

---

## 2. Command Schema Specification

Every command must be formatted as a valid JSON object.

### Common Fields
| Field | Type | Required | Description | Default |
| :--- | :--- | :---: | :--- | :--- |
| `command` | `string` | **Yes** | Command type: `face`, `gesture`, `head`, `gaze`, `animation`, `lipsync`, `reset`, `status` | — |
| `command_id` | `string` | No | Optional tracking identifier echoed in response | `null` |
| `priority` | `string` | No | `LOW`, `NORMAL`, `HIGH`, `CRITICAL` | `"NORMAL"` |
| `dry_run` | `boolean` | No | If `true`, validates and simulates without mutating the scene | `false` |

---

### Command Types

#### 1. Face Command (`face`)
Drives expressive facial shape keys through `SAKI_RIG` control bones and driver mappings.

```json
{
  "command": "face",
  "expression": "Smile",
  "intensity": 0.85,
  "duration": 0.5,
  "side": "Both",
  "command_id": "face_01"
}
```

- **`expression`** (`string`, Required): Must be one of approved expressions:
  - `Smile` (Drives `CTRL_MOUTH` z+)
  - `Frown` (Drives `CTRL_MOUTH` z-)
  - `Surprise` (Drives `CTRL_SURPRISE` z+ & `CTRL_JAW` z-)
  - `BrowUp` (Drives `CTRL_BROW_MASTER` z+)
  - `BrowDown` (Drives `CTRL_BROW_MASTER` z-)
  - `BrowFurrow` (Drives `CTRL_BROW_MASTER` y+)
  - `Blink` (Drives `CTRL_BLINK_MASTER` z+)
  - `EyeSquint` (Drives `CTRL_BLINK_MASTER` y+)
  - `CheekPuff` (Drives `CTRL_MOUTH` y+)
  - `Sneer` (Drives facial sneer shape key)
  - `MouthOpen` (Drives `CTRL_JAW` z-)
  - `JawSide` (Drives `CTRL_JAW` x)
- **`intensity`** (`float`): Range `0.0` to `1.0`. Default: `1.0`.
- **`side`** (`string`): `"Both"`, `"L"`, or `"R"`. Default: `"Both"`.

---

#### 2. Gesture Command (`gesture`)
Triggers conversational body actions using Blender 5.2 Layered Actions.

```json
{
  "command": "gesture",
  "name": "GESTURE_Wave",
  "intensity": 1.0,
  "duration": 2.167,
  "priority": "NORMAL",
  "command_id": "gest_01"
}
```

- **`name`** (`string`, Required): Must be one of the 24 registered gestures:
  - Greetings: `GESTURE_Wave`, `GESTURE_Wave_Short`, `GESTURE_Greet_Hand`, `GESTURE_Namaste`
  - Agreement: `GESTURE_Agree`, `GESTURE_Nod`, `GESTURE_Nod_Agree`
  - Disagreement: `GESTURE_Disagree`, `GESTURE_ShakeHead`, `GESTURE_Shake_Disagree`
  - Conversational: `GESTURE_OpenHands`, `GESTURE_Explain`, `GESTURE_Explain_Soft`, `GESTURE_Emphasis`, `GESTURE_Acknowledge`
  - Cognitive: `GESTURE_Thinking`, `GESTURE_Question`, `GESTURE_HeadTilt`, `GESTURE_Shrug`
  - Directional: `GESTURE_Point_Left`, `GESTURE_Point_Right`, `GESTURE_Point_Forward`, `GESTURE_ThumbsUp`
  - Idle / Posture: `GESTURE_IdleShift`
- **`intensity`** (`float`): Range `0.0` to `1.5`. Default: `1.0`.

---

#### 3. Lip-Sync Command (`lipsync`)
Drives speech visemes via `CTRL_viseme_*` bones and mesh drivers.

```json
{
  "command": "lipsync",
  "viseme": "AA",
  "weight": 0.95,
  "duration": 0.12,
  "command_id": "lip_01"
}
```

- **`viseme`** (`string`, Required): Must be one of 10 canonical visemes or `Rest`:
  `AA`, `EE`, `IH`, `OH`, `OU`, `FV`, `MBP`, `L`, `WQ`, `TH`, `Rest`
- **`weight`** (`float`): Range `0.0` to `1.0`. Default: `1.0`.
- **`duration`** (`float`): Positive seconds. Default: `0.12`.

---

#### 4. Head Command (`head`)
Articulates cervical orientation (`DEF_neck`, `DEF_head`).

```json
{
  "command": "head",
  "action": "turn",
  "direction": "left",
  "amount": 0.75,
  "command_id": "head_01"
}
```

- **`action`** (`string`, Required): `"turn"` (yaw), `"tilt"` (roll), `"nod"` (pitch).
- **`direction`** (`string`): `"left"`, `"right"`, `"up"`, `"down"`, `"center"`.
- **`amount`** (`float`): Range `0.0` to `1.0`. Default: `0.5`.

---

#### 5. Gaze Command (`gaze`)
Controls bilateral eye aiming via `CTRL_EYE_AIM`.

```json
{
  "command": "gaze",
  "target": "left",
  "command_id": "gaze_01"
}
```
Or vector coordinates:
```json
{
  "command": "gaze",
  "target": [0.4, -0.2],
  "command_id": "gaze_02"
}
```

- **`target`** (`string` or `[float, float]`):
  - String: `"center"`, `"left"`, `"right"`, `"up"`, `"down"`.
  - Coordinates: `[x, y]` where $-1.0 \le x, y \le 1.0$.

---

#### 6. Animation Command (`animation`)
Plays standard Phase 12 test animations.

```json
{
  "command": "animation",
  "name": "ANIM_Idle_Test",
  "loop": true,
  "command_id": "anim_01"
}
```

- **`name`** (`string`, Required): One of 25 Phase 12 actions (e.g. `ANIM_Head_Turn`, `ANIM_FullBody_Test`, `ANIM_Idle_Test`, `ANIM_Walk_Test`, etc.).

---

#### 7. Reset Command (`reset`)
Returns character to 100% neutral rest state.

```json
{
  "command": "reset",
  "scope": "all",
  "command_id": "reset_01"
}
```

- **`scope`** (`string`): `"all"` (default), `"face"`, `"body"`, `"viseme"`, `"gesture"`.

---

#### 8. Status Command (`status`)
Retrieves active telemetry and execution state.

```json
{
  "command": "status",
  "detailed": true,
  "command_id": "status_01"
}
```

---

## 3. Response Protocol & Error Codes

Every execution returns a JSON response object.

### Success Response
```json
{
  "ok": true,
  "command_id": "gest_01",
  "command": "gesture",
  "state": "executed",
  "result": {
    "status": "GESTURE_ACTIVE",
    "name": "GESTURE_Wave",
    "intensity": 1.0,
    "evaluated_frame": 20
  },
  "latency_ms": 3.805
}
```

### Dry-Run Simulation Response
```json
{
  "ok": true,
  "command_id": "dry_01",
  "command": "gesture",
  "state": "simulated",
  "dry_run": true,
  "result": {
    "command": "gesture",
    "dry_run": true,
    "executable": true,
    "resolved_action": "GESTURE_Wave",
    "layer_architecture": "Blender 5.2 Layered & Slotted Action",
    "target_rig": "SAKI_RIG"
  },
  "latency_ms": 0.316
}
```

### Error Response
```json
{
  "ok": false,
  "command_id": "bad_01",
  "error_code": "ERR_INVALID_GESTURE",
  "message": "Gesture 'GESTURE_Invalid' not found in registry."
}
```

### Deterministic Error Codes
| Code | Reason |
| :--- | :--- |
| `ERR_MALFORMED_JSON` | Payload is not valid JSON or not an object |
| `ERR_UNKNOWN_COMMAND` | Unknown command type specified |
| `ERR_MISSING_REQUIRED_FIELD` | Mandatory parameter omitted |
| `ERR_INVALID_EXPRESSION` | Facial expression not in approved whitelist |
| `ERR_INVALID_GESTURE` | Gesture name not in registered library |
| `ERR_INVALID_ANIMATION` | Animation name not in Phase 12 library |
| `ERR_INVALID_VISEME` | Viseme not in canonical 10-viseme set |
| `ERR_OUT_OF_RANGE` | Parameter value outside allowable numerical bounds |
| `ERR_INVALID_PRIORITY` | Priority not in `LOW`, `NORMAL`, `HIGH`, `CRITICAL` |
| `ERR_SECURITY_VIOLATION` | Potential code injection substring detected |
| `ERR_EXECUTION_EXCEPTION` | Runtime exception during Blender execution |

---

## 4. Priority System & Conflict Rules

### Priority Ranks
1. `CRITICAL` (Level 4): Immediate execution, preempts everything. Used by `reset`.
2. `HIGH` (Level 3): Safety stops and high-urgency interruptions.
3. `NORMAL` (Level 2): Standard speech, conversational gestures, expressions.
4. `LOW` (Level 1): Background idle shifts, procedural breathing.

### Coexistence Rules
- **Lip-Sync + Gestures:** Coexist seamlessly. Gestures actuate arm, spine, and neck bones; lip-sync actuates `CTRL_viseme_*` bones.
- **Facial Expressions + Lip-Sync:** Coexist seamlessly. Expressions drive brow, eyelid, squint, and smile bones; visemes drive speech viseme bones.
- **Head + Gaze + Gestures:** Coexist seamlessly. Head/neck rotation and eye aim operate independently of arm/torso gesture tracks.
- **Gesture + Gesture:** Successive gestures cross-fade or replace the active action cleanly.
- **Reset:** Instantly terminates all active actions, zeroes all 133 bones, zeroes all shape keys, and resets to frame 1.

---

## 5. Blender 5.2 Layered Action Handling

Blender 5.2.1 LTS implements the **Layered & Slotted Action Architecture**:
- Root-level `action.fcurves` is deprecated/empty.
- The control layer evaluates curves hierarchically:
  `action.layers[i].strips[j].channelbags[k].fcurves`
- When actions are assigned to `SAKI_RIG.animation_data.action`, Blender 5.2 automatically binds and evaluates all channelbag curves on the rig's pose bones.

---

## 6. Local Server REST Interface

The local server runs via `saki_local_server.py`:
- **Address:** `http://127.0.0.1:8765`
- **Endpoints:**
  - `POST /command` — Submit any JSON command payload.
  - `GET /status` — Fetch character state.
  - `POST /reset` — Neutral rest reset.
  - `GET /health` — Health check.
- **Security:** Bound strictly to `127.0.0.1` (loopback only). Rejects all non-localhost connections.

---

## 7. Performance Benchmarks

Measured on the production scene (`Untitled.blend`):
- **Command Validation:** `0.004 ms`
- **Command Dispatch (Dry-Run):** `0.316 ms`
- **Simple Face Command:** `1.560 ms`
- **Gesture Command:** `3.805 ms`
- **Status Query:** `0.318 ms`

All operations complete well under the 10.0 ms budget, providing ample headroom for 30 FPS / 60 FPS real-time control.
