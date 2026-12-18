# SAKI STREAMING BEHAVIOR & ANIMATION INTEGRATION
**Document Version:** 1.0.0  
**Phase:** 3.2 Unified Turn Pipeline Consolidation  
**Date:** November 13, 2026  
**Status:** Validated in Production  

---

## 1. Executive Summary & Root Cause Analysis

### 1.1 The Prior Defect (Phase 3.1 Audit Finding)
During the Phase 3.1 architecture audit, a major behavioral defect was discovered in Saki's avatar runtime:
When a user interacted with Saki via standard non-streaming REST (`POST /api/chat`), `UnifiedBrainEngine` planned gestures and facial expressions via `BehaviorPlanner`. However, when users used the primary Next.js web chat interface (`POST /api/chat/stream`), the streaming route bypassed `UnifiedBrainEngine` entirely and ran an independent, duplicate pipeline loop. That loop completely omitted `behavior_planner.plan_behavior()`.

**User-Facing Symptom:** While Saki streamed text responses in the web interface, the Godot 3D avatar stood completely motionless in an idle pose, never gesturing or emoting in response to conversation.

### 1.2 The Phase 3.2 Solution
In Phase 3.2, both streaming and non-streaming modes execute via the single `UnifiedTurnPipeline`. Stage 8 of the pipeline executes deterministic behavior planning **prior** to token generation. Body gestures and facial expressions are emitted immediately on the SSE stream and updated in the avatar state cache, restoring full life and responsiveness to Saki's 3D avatar during streaming interactions.

---

## 2. Integration Architecture & Timing

```mermaid
sequenceDiagram
    autonumber
    actor User as User (Web Chat)
    participant Route as routes/chat.py
    participant Pipeline as UnifiedTurnPipeline
    participant Planner as BehaviorPlanner
    participant SSE as SSE Stream (Client)
    participant Godot as Godot 3D Avatar Runtime
    participant LLM as Resilient LLM Inference

    User->>Route: POST /api/chat/stream {"message": "Namaste Saki!"}
    Route->>Pipeline: execute_stream(turn_req)
    Pipeline->>Pipeline: Stage 1-7: Idempotency, Lang, Routing, Memory
    
    rect rgb(235, 245, 255)
    Note over Pipeline,Planner: Stage 8: Early Behavior Planning (0.023ms)
    Pipeline->>Planner: plan_behavior(user_input, cognitive_state, routing)
    Planner-->>Pipeline: BehaviorCommand(clip="LIB_friendly_greeting", expression="warm_smile")
    Pipeline->>Planner: Update _current_command (for HTTP polling fallback)
    Pipeline->>SSE: Emit assistant.behavior (clip="LIB_friendly_greeting")
    Pipeline->>SSE: Emit assistant.expression (expression="warm_smile")
    SSE->>Godot: Dispatch Animation Playback
    end

    Note over Godot: Avatar begins greeting gesture & smiling immediately!

    rect rgb(240, 255, 240)
    Note over Pipeline,LLM: Stage 9: Streaming Token Inference (~1400ms TTFT)
    Pipeline->>LLM: stream_model()
    loop Every Token Delta
        LLM-->>Pipeline: Chunk ("Namaste")
        Pipeline->>SSE: Emit assistant.text.delta (chunk="Namaste")
    end
    end

    Pipeline->>SSE: Emit assistant.text.completed
    Pipeline->>SSE: Emit turn.completed
```

### Key Timing Advantage
As shown in the sequence diagram above, **Stage 8 executes in ~0.023 ms**, well before the first token delta is yielded by the LLM (Time To First Token averages ~1,488 ms). By dispatching `assistant.behavior` and `assistant.expression` at Stage 8:
- The avatar reacts to the user's intent **instantaneously** (< 1 ms from turn registration).
- Natural conversational rhythm is achieved: Saki smiles and begins a physical gesture before speaking her first word, exactly mirroring human non-verbal communication.

---

## 3. The 18 Canonical Actions Registry

To ensure physical and anatomical safety and prevent invalid animation state exceptions in Godot, `UnifiedTurnPipeline` strictly validates every resolved clip against the frozen 18 canonical action clips defined in [backend/services/avatar/behavior_planner.py](file:///c:/Users/gurus/work/saki/backend/services/avatar/behavior_planner.py):

| Canonical Clip Name | Semantic Category | Typical Trigger / Context |
| :--- | :--- | :--- |
| `LIB_idle` | Baseline Idle | Neutral rest state, default fallback |
| `LIB_friendly_greeting` | Greeting / Welcome | "Hello", "Hi", "Good morning", "Namaste" |
| `LIB_acknowledging` | Affirmation / Nod | "Yes", "Understood", "Right", "I see" |
| `LIB_thoughtful_head_tilt` | Cognitive / Reflective | "Let me think", complex questions, pondering |
| `LIB_explaining` | Instructive / Technical | Technical answers, step-by-step guidance |
| `LIB_warm_reassurance` | Empathetic / Supportive | Emotional support, calming, "Don't worry" |
| `LIB_gentle_nod` | Gentle Agreement | Polite acknowledgment, calm listening |
| `LIB_soft_listening` | Attentive Listening | Multi-turn user listening, receptive pose |
| `LIB_subtle_smile` | Mild Pleasure | Mild positive sentiment, polite exchange |
| `LIB_encouraging_lean` | Engagement / Focus | Deep conversation, encouraging user elaboration |
| `LIB_calm_presence` | Grounding / Serenity | Meditative, reflective, de-escalating topics |
| `LIB_reflective_pause` | Thoughtful Pause | Mid-sentence contemplation, deep memory recall |
| `LIB_subtle_hand_gesture` | Expressive Pointing | Highlighting facts, moderate emphasis |
| `LIB_light_chuckle` | Amusement / Humor | Humor, witty remarks, playful responses |
| `LIB_sympathetic_tilt` | Deep Empathy | User sorrow, hardship, supportive listening |
| `LIB_comforting_gesture` | Comfort / Care | Reassurance during distress, heartfelt guidance |
| `LIB_open_handed_explanation`| Clarity / Transparency| Openness, explaining options, honest guidance |
| `LIB_graceful_acknowledgment`| Cultural Reverence | Formal greetings, respectful appreciation |

### Fail-Safe Enforcement Rule
In `UnifiedTurnPipeline.execute_stream()`:
```python
# Validate against canonical actions
resolved_clip = behavior_cmd.clip
if resolved_clip not in CANONICAL_ACTIONS:
    logger.warning(
        f"Behavior planner produced non-canonical clip '{resolved_clip}'. Falling back to LIB_idle."
    )
    resolved_clip = "LIB_idle"
```
Under no circumstances can an arbitrary string or corrupted model output be transmitted to the 3D runtime.

---

## 4. Dual Delivery Mechanism

To support different frontend and Godot deployment configurations, Saki provides dual-channel behavior delivery:

### 4.1 Real-Time Streaming Channel (Push via SSE)
When the Next.js web client connects via `/api/chat/stream`, events are pushed directly down the HTTP stream:
```
event: assistant.behavior
data: {"event_id": "evt_098f6bcd4621", "schema_version": "3.2.0", "conversation_id": "c1", "turn_id": "t1", "event_type": "assistant.behavior", "timestamp": 1731456789.215, "payload": {"clip": "LIB_friendly_greeting", "parameters": {"speed": 1.0, "intensity": 1.0, "transition": 0.3, "priority": "normal"}}}

event: assistant.expression
data: {"event_id": "evt_098f6bcd4622", "schema_version": "3.2.0", "conversation_id": "c1", "turn_id": "t1", "event_type": "assistant.expression", "timestamp": 1731456789.216, "payload": {"expression": "warm_smile", "intensity": 0.8}}
```
The web client immediately forwards these payloads to the embedded Godot iframe or WebSocket connector.

### 4.2 Polling State Channel (Pull via REST)
For native Godot instances or standalone desktop runtime windows that poll HTTP endpoints, `UnifiedTurnPipeline` updates the singleton state in `behavior_planner`:
```python
behavior_planner._current_command = behavior_cmd
```
The Godot runtime calls `GET /api/avatar/action` or `GET /api/avatar/state` at 10-20 Hz to retrieve the active command and blend shapes. This ensures complete multi-client interoperability.

---

## 5. Empirical Performance & Latency Benchmark

During Phase 3.2 verification, empirical measurements were captured (`scratch/phase3_2_benchmark_results.json`):

| Metric | Measured Value | Standard Deviation | Budget / Target | Status |
| :--- | :--- | :--- | :--- | :--- |
| **Behavior Planning Latency** | **0.023 ms** | $\pm 0.005\text{ ms}$ | $< 5.0\text{ ms}$ | **Optimal** (Sub-millisecond) |
| **Memory Retrieval Latency** | **0.164 ms** | $\pm 0.040\text{ ms}$ | $< 10.0\text{ ms}$ | **Optimal** |
| **Event Envelope Serialization**| **0.012 ms** | $\pm 0.003\text{ ms}$ | $< 1.0\text{ ms}$ | **Optimal** |
| **Time to First Token (TTFT)** | **1488.29 ms** | - | $< 2500\text{ ms}$ | **Passing** |
| **Total Turn Execution** | **625.15 ms** | - | $< 3000\text{ ms}$ | **Passing** |

### Conclusion
Adding full deterministic behavior and facial planning to every streaming turn introduces **less than 0.03 milliseconds** of computational overhead, effectively zero impact on inference latency while completely resolving the avatar freezing defect.

