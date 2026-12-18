# SAKI AI ↔ BLENDER COMMUNICATION PROTOCOL SPECIFICATION (PHASE 16)

**Protocol Version:** 1.0  
**Transport:** HTTP/1.1 REST over Loopback (`127.0.0.1:8765`)  
**Target Environment:** Blender 5.2.1 LTS  
**Security Barrier:** Non-executable JSON Schema Whitelisting (Zero `eval`, Zero `exec`)  

---

## 1. Architectural Overview

The Saki AI ↔ Blender Communication Layer establishes a clean, decoupled, provider-agnostic bridge between external intelligence runtimes (Saki Brain, LLM routers, agentic workflows) and Blender's character execution subsystem.

```
┌────────────────────────────────────────────────────────┐
│               EXTERNAL AI ENVIRONMENT                  │
│                                                        │
│   Any LLM / Brain Process (Gemini, Claude, OpenAI,...) │
│                           │                            │
│                           ▼                            │
│              Saki Brain State Engine                   │
│                           │                            │
│                           ▼                            │
│                  SakiBrainAdapter                      │
│             (saki_brain_adapter.py)                    │
│                           │                            │
│                           ▼                            │
│                     SakiAIClient                       │
│               (saki_ai_client.py)                      │
└───────────────────────────┬────────────────────────────┘
                            │
               JSON HTTP POST/GET Requests
               Strictly localhost: 127.0.0.1:8765
                            │
┌───────────────────────────▼────────────────────────────┐
│                  BLENDER PROCESS                       │
│                                                        │
│                    SakiServer                          │
│              (saki_local_server.py)                    │
│                           │                            │
│                           ▼                            │
│                   CommandDispatcher                    │
│                (saki_dispatcher.py)                    │
│                           │                            │
│            ┌──────────────┴──────────────┐             │
│            ▼                             ▼             │
│      Schema Validator               Dedup Cache        │
│   (saki_control_schema.py)          (LRU 500)          │
│            │                             │             │
│            └──────────────┬──────────────┘             │
│                           ▼                            │
│                     SakiController                     │
│                 (saki_controller.py)                   │
│                           │                            │
│            ┌──────────────┼──────────────┐             │
│            ▼              ▼              ▼             │
│        SAKI_RIG     Saki_Body_Final   56 Actions       │
│       (133 bones)     (34 keys)      (Layered/Slotted) │
└────────────────────────────────────────────────────────┘
```

---

## 2. Transport & Network Boundary

- **Host:** `127.0.0.1` (Strict loopback; external interface binding is prohibited).
- **Port:** `8765` (Default).
- **Protocol:** HTTP/1.1 with JSON payloads (`Content-Type: application/json; charset=utf-8`).
- **Zero-Dependency:** Uses standard library HTTP servers and clients (`socketserver`, `http.server`, `urllib.request`).

---

## 3. Endpoints

| Endpoint | Method | Purpose | Request Body |
|---|---|---|---|
| `/command` | `POST` | Dispatches structured character commands | Command JSON object |
| `/status` | `GET` | Returns real-time character state | None (Optional `?detailed=true`) |
| `/reset` | `POST` | Deterministically zeroes character | Optional `{"scope": "all"}` |
| `/health` | `GET` | Lightweight liveness probe | None |

---

## 4. Request & Response Contracts

### Request Contract
Every command sent to `/command` must be a valid JSON object matching the Phase 15 schema:
```json
{
  "version": "1.0",
  "command_id": "ai-cmd-000102-a1b2c3",
  "seq_num": 102,
  "command": "face",
  "expression": "Smile",
  "intensity": 0.85
}
```

### Success Response Contract (`HTTP 200 OK`)
```json
{
  "ok": true,
  "command_id": "ai-cmd-000102-a1b2c3",
  "command": "face",
  "state": "executed",
  "result": {
    "status": "FACE_APPLIED",
    "expression": "Smile",
    "intensity": 0.85
  },
  "latency_ms": 3.45
}
```

### Failure Response Contract (`HTTP 400 Bad Request` or `HTTP 500 Server Error`)
```json
{
  "ok": false,
  "command_id": "ai-cmd-000102-a1b2c3",
  "error_code": "ERR_UNKNOWN_COMMAND",
  "message": "Unknown command type 'teleport'. Supported: ['animation', 'face', 'gaze', 'gesture', 'head', 'lipsync', 'reset', 'status']"
}
```

---

## 5. Supported Command Types & Schemas

### 5.1 Face Expression
Drives facial shape keys through rig control bones and drivers:
```json
{
  "command": "face",
  "expression": "Smile",
  "intensity": 0.85,
  "side": "Both"
}
```
*Whitelisted Expressions:* `Smile`, `Frown`, `Blink`, `Blink_L`, `Blink_R`, `Surprise`, `Wink_L`, `Wink_R`, `Brow_Raise`, `Brow_Furrow`, `Jaw_Open`, `neutral`.

### 5.2 Body Gesture
Applies a Phase 14 gesture Action to `SAKI_RIG`:
```json
{
  "command": "gesture",
  "name": "GESTURE_Wave",
  "intensity": 1.0,
  "duration": 1.5
}
```
*Whitelisted Gestures:* `GESTURE_Namaste`, `GESTURE_Wave`, `GESTURE_Greet_Hand`, `GESTURE_ThumbsUp`, `GESTURE_Point_Forward`, `GESTURE_Point_Up`, `GESTURE_Shrug`, `GESTURE_Thinking_HandToChin`, `GESTURE_Explain`, `GESTURE_Celebrate`, etc.

### 5.3 Lip-Sync Viseme
Directly drives mouth viseme bones (`CTRL_viseme_*`) coupled to shape keys:
```json
{
  "command": "lipsync",
  "viseme": "AA",
  "weight": 0.85,
  "duration": 0.12
}
```
*Whitelisted Visemes:* `AA`, `EE`, `IH`, `OH`, `OU`, `FV`, `MBP`, `L`, `WQ`, `TH`, `Rest`.

### 5.4 Head & Neck Articulation
Articulates `DEF_neck` and `DEF_head`:
```json
{
  "command": "head",
  "action": "turn",
  "direction": "left",
  "amount": 0.5
}
```
*Actions:* `turn` (yaw), `tilt` (roll), `nod` (pitch).

### 5.5 Eye Gaze
Positions `CTRL_EYE_AIM` tracking bone:
```json
{
  "command": "gaze",
  "target": "left"
}
```
*Targets:* `"center"`, `"left"`, `"right"`, `"up"`, `"down"`, or coordinate pair `[x, z]`.

### 5.6 Full Body Animation
Triggers Phase 12 base animations:
```json
{
  "command": "animation",
  "name": "ANIM_Idle_Test",
  "loop": true
}
```

### 5.7 Neutral Reset
Zeroes all bones, shape keys, and detaches active actions:
```json
{
  "command": "reset",
  "scope": "all"
}
```

---

## 6. Ordering, Sequencing & Deduplication

1. **Ordering Preservation:**
   - The AI client dispatches commands synchronously in FIFO order.
   - Each command carries a monotonic sequence number `seq_num` to preserve timeline execution.
2. **Command ID Deduplication:**
   - Every request is tagged with a unique `command_id`.
   - The command dispatcher retains an in-memory LRU cache of the last 500 executed command IDs.
   - If an identical `command_id` is received twice, the dispatcher returns the cached execution result with `"cached": true` without re-triggering the character action.

---

## 7. Error State Dictionary

| Error Code | Classification | Cause / Description |
|---|---|---|
| `BLENDER_UNAVAILABLE` | Client Transport | Server connection refused; Blender is offline or wrong port. |
| `CONNECTION_TIMEOUT` | Client Transport | Connection attempt exceeded socket timeout threshold. |
| `REQUEST_TIMEOUT` | Client Transport | Server read/response exceeded timeout window. |
| `INVALID_RESPONSE` | Client Protocol | Server returned unparseable or non-JSON response. |
| `COMMAND_REJECTED` | Dispatcher | Command validation failed against Phase 15 schema. |
| `ERR_UNKNOWN_COMMAND` | Schema Validator | Command string is not in the approved whitelist. |
| `ERR_OUT_OF_RANGE` | Schema Validator | Numeric parameter (e.g. intensity) outside $[0.0, 1.0]$. |
| `ERR_SECURITY_VIOLATION`| Security Boundary | Malicious keyword or code structure detected. |
| `ERR_MALFORMED_JSON` | Protocol | Malformed or invalid JSON byte sequence. |
| `SERVER_ERROR` | System | Internal unexpected execution exception. |

---

## 8. Saki Brain Adapter Architecture

To prevent brain-specific cognitive structures from contaminating Blender, the adapter module `saki_brain_adapter.py` translates high-level AI states into Phase 15 commands:

- **Emotional States (`EmotionalState`):**
  - `celebrating` $\rightarrow$ `face` (Smile, 0.95) + `gesture` (`GESTURE_ThumbsUp`)
  - `frustrated` $\rightarrow$ `face` (Frown, 0.85)
  - `sad` / `overwhelmed` $\rightarrow$ `face` (Sad, 0.80) + `head` (nod down, 0.3)
  - `curious` $\rightarrow$ `face` (Surprise, 0.60) + `head` (tilt left, 0.4)
  - `grateful` $\rightarrow$ `gesture` (`GESTURE_Namaste`) + `face` (Smile, 0.8)
- **Lifecycle States (`SakiState`):**
  - `IDLE` $\rightarrow$ `animation` (`ANIM_Idle_Test`)
  - `THINKING` / `GENERATING` $\rightarrow$ `gesture` (`GESTURE_Thinking_HandToChin`)
  - `LISTENING` $\rightarrow$ `head` (tilt right, 0.35)
  - `SPEAKING` $\rightarrow$ speech viseme stream coordination

---

## 9. Security Boundary Specification

The protocol guarantees 100% defense-in-depth against code injection:
1. **No `eval()` or `exec()`:** The automation layer contains zero dynamic evaluation primitives.
2. **Whitelist-Only Validation:** Parameters are checked against strict enums and bounds.
3. **No Direct Python Execution:** The AI cannot send arbitrary Python code to Blender.
4. **Localhost Binding:** Server listens only on `127.0.0.1`.
