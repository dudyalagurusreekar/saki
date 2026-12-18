# SAKI CONVERSATION EVENT SCHEMA (v3.2.0)
**Document Version:** 3.2.0  
**Phase:** 3.2 Unified Turn Pipeline Consolidation  
**Date:** November 13, 2026  
**Status:** Authoritative Standard  

---

## 1. Overview & Objectives

In Saki Phase 3.2, all user interaction modes (streaming text via Server-Sent Events, non-streaming REST chat, and voice conversation) are consolidated under one authoritative execution engine: `UnifiedTurnPipeline`.

To provide deterministic observability, client synchronization, and seamless multi-modal animation, the system emits a standardized stream of structured, versioned **Conversation Events**.

### Core Invariants:
1. **Schema Versioning:** Every event envelope explicitly carries `"schema_version": "3.2.0"`.
2. **Backward Compatibility:** Modern structured events serialize to SSE format with legacy top-level fields (`chunk`, `event_type`, `state`) so existing web chat clients (`ChatWindow.tsx`) function without modification.
3. **Multi-Modal Synchronization:** Avatar body gestures (`assistant.behavior`) and facial expressions (`assistant.expression`) are planned and dispatched *early* before LLM tokens stream, eliminating avatar freezing.
4. **Data Privacy & Zero Memory Leakage:** Internal prompts, raw memory vectors, and private tenant data are strictly prohibited from event payloads.

---

## 2. Event Envelope Specification

Every event emitted across the turn lifecycle conforms to the standard envelope structure:

```json
{
  "event_id": "evt_7f8a9b1c2d3e",
  "schema_version": "3.2.0",
  "conversation_id": "conv_987654321",
  "turn_id": "turn_123456789",
  "event_type": "assistant.text.delta",
  "timestamp": 1731456789.1234,
  "payload": { ... }
}
```

### Top-Level Fields

| Field Name | Type | Description |
| :--- | :--- | :--- |
| `event_id` | `string` | Unique identifier prefixed with `evt_` (12 hex characters). |
| `schema_version` | `string` | Semver string; currently `"3.2.0"`. |
| `conversation_id` | `string` | The active conversation session identifier. |
| `turn_id` | `string` | The active turn identifier. Used for idempotency and tracing. |
| `event_type` | `string` | Enumerated event type dot-path (e.g. `assistant.behavior`). |
| `timestamp` | `number` | Unix epoch timestamp in seconds with millisecond precision (rounded to 4 decimals). |
| `payload` | `object` | Event-specific data dictionary. |

---

## 3. Event Catalog & Payload Specifications

The schema defines **12 authoritative event types** spanning the full lifecycle of a conversation turn.

```mermaid
flowchart TD
    Start([Turn Ingestion]) --> TurnStarted["turn.started"]
    TurnStarted --> AssistantThinking["assistant.thinking"]
    AssistantThinking --> AssistantBehavior["assistant.behavior"]
    AssistantThinking --> AssistantExpression["assistant.expression"]
    AssistantBehavior --> AssistantDelta["assistant.text.delta (Streaming)"]
    AssistantExpression --> AssistantDelta
    AssistantDelta --> AssistantCompleted["assistant.text.completed"]
    AssistantCompleted --> AudioStarted["assistant.audio.started (Voice Mode)"]
    AudioStarted --> AudioChunk["assistant.audio.chunk (Chunks)"]
    AudioChunk --> AudioCompleted["assistant.audio.completed"]
    AudioCompleted --> TurnCompleted["turn.completed"]
    AssistantCompleted -->|Text Mode| TurnCompleted

    AssistantDelta -.->|User Barge-In / Cancel| TurnInterrupted["turn.interrupted"]
    AssistantThinking -.->|Exception / Failure| TurnFailed["turn.failed"]
```

---

### 3.1 Lifecycle & State Events

#### `turn.started`
Emitted immediately when a turn is registered, validated, and accepted by the idempotency gate.
- **Legacy SSE Mapping:** `event: state_change` (`state: "PROCESSING"`)
- **Payload Schema:**
  ```json
  {
    "user_id": "default_user",
    "mode": "chat",
    "input_length": 24,
    "activity": "Turn started"
  }
  ```

#### `assistant.thinking`
Emitted when orchestration and routing have resolved, before inference begins.
- **Legacy SSE Mapping:** `event: state_change` (`state: "THINKING"`)
- **Payload Schema:**
  ```json
  {
    "model": "phi3:latest",
    "route": "general_knowledge",
    "cognitive_state": "focused",
    "memory_backend": "json",
    "activity": "Thinking..."
  }
  ```

#### `turn.completed`
Emitted after all inference, evaluation, memory updates, and audio generation are complete.
- **Legacy SSE Mapping:** `event: state_change` (`state: "COMPLETED"`)
- **Payload Schema:**
  ```json
  {
    "latency_ms": 625.15,
    "tokens_generated": 42,
    "clip": "LIB_friendly_greeting",
    "expression": "warm_smile",
    "memory_backend": "json"
  }
  ```

#### `turn.interrupted`
Emitted when an in-flight turn is cancelled via client barge-in or cancellation token.
- **Legacy SSE Mapping:** `event: state_change` (`state: "IDLE"`)
- **Payload Schema:**
  ```json
  {
    "reason": "cancellation_requested",
    "tokens_emitted": 15
  }
  ```

#### `turn.failed`
Emitted if an unrecoverable exception occurs during turn processing.
- **Legacy SSE Mapping:** `event: error` (`state: "ERROR"`)
- **Payload Schema:**
  ```json
  {
    "error": "Error message describing the failure",
    "error_type": "InferenceException",
    "stage": "model_streaming"
  }
  ```

---

### 3.2 Animation & Expression Events

#### `assistant.behavior`
Emitted at turn onset (Stage 8) directly following behavior planning. Instructs Godot 3D runtime which skeletal clip to play.
- **Legacy SSE Mapping:** `event: assistant.behavior`
- **Validation:** Resolved clip **must** belong to the canonical 18-action registry (`CANONICAL_ACTIONS`). Non-canonical clips automatically fall back to `"LIB_idle"`.
- **Payload Schema:**
  ```json
  {
    "clip": "LIB_friendly_greeting",
    "parameters": {
      "speed": 1.0,
      "intensity": 1.0,
      "transition": 0.3,
      "priority": "normal"
    }
  }
  ```

#### `assistant.expression`
Emitted simultaneously with behavior to set facial blend shape targets on the avatar.
- **Legacy SSE Mapping:** `event: assistant.expression`
- **Payload Schema:**
  ```json
  {
    "expression": "warm_smile",
    "intensity": 0.8
  }
  ```

---

### 3.3 Text Inference Events

#### `assistant.text.delta`
Emitted on every generated token chunk from Ollama or Gemini.
- **Legacy SSE Mapping:** `event: token`
- **Backward Compatibility:** Top-level `chunk` and `event_type="token"` are injected to satisfy legacy `ChatWindow.tsx` listeners.
- **Payload Schema:**
  ```json
  {
    "delta": "Hello",
    "index": 0
  }
  ```

#### `assistant.text.completed`
Emitted once streaming inference finishes, response quality is verified, and native language translation (if requested) is applied.
- **Legacy SSE Mapping:** `event: status`
- **Payload Schema:**
  ```json
  {
    "full_text": "Hello! It is wonderful to speak with you today.",
    "language": "en",
    "eval_passed": true,
    "char_count": 47
  }
  ```

---

### 3.4 Voice & Audio Events

#### `assistant.audio.started`
Emitted when speech synthesis begins.
- **Legacy SSE Mapping:** `event: audio_started`
- **Payload Schema:**
  ```json
  {
    "voice_id": "af_heart",
    "sample_rate": 24000
  }
  ```

#### `assistant.audio.chunk`
Emitted for streaming audio synthesis chunks.
- **Legacy SSE Mapping:** `event: audio_chunk`
- **Payload Schema:**
  ```json
  {
    "chunk_index": 1,
    "duration_ms": 350.0,
    "audio_bytes_base64": "<base64_encoded_pcm>"
  }
  ```

#### `assistant.audio.completed`
Emitted when speech synthesis concludes.
- **Legacy SSE Mapping:** `event: audio_completed`
- **Payload Schema:**
  ```json
  {
    "total_duration_ms": 1420.5,
    "total_chunks": 4
  }
  ```

---

## 4. Server-Sent Events (SSE) Wire Format

To guarantee zero regression across legacy web chat clients while enabling advanced versioned consumers, `ConversationEvent.to_sse()` synthesizes dual-format wire frames:

```
event: token
data: {"event_id": "evt_a1b2c3d4e5f6", "schema_version": "3.2.0", "conversation_id": "conv_1", "turn_id": "turn_1", "event_type": "token", "timestamp": 1731456789.215, "payload": {"delta": "Hello"}, "chunk": "Hello", "details": {"chunk": "Hello"}}

event: assistant.behavior
data: {"event_id": "evt_b2c3d4e5f6a1", "schema_version": "3.2.0", "conversation_id": "conv_1", "turn_id": "turn_1", "event_type": "assistant.behavior", "timestamp": 1731456789.218, "payload": {"clip": "LIB_friendly_greeting", "parameters": {"speed": 1.0, "intensity": 1.0, "transition": 0.3, "priority": "normal"}}}
```

### Compatibility Bridge Matrix

| Event Type | SSE Event Name (`event:`) | Legacy `event_type` Value | Key Legacy Top-Level Fields | Legacy Client Consumer |
| :--- | :--- | :--- | :--- | :--- |
| `turn.started` | `state_change` | `"state_change"` | `state: "PROCESSING"`, `activity` | Status banner |
| `assistant.thinking` | `state_change` | `"state_change"` | `state: "THINKING"`, `activity` | Status banner / indicator |
| `assistant.text.delta` | `token` | `"token"` | `chunk: "..."`, `details: {chunk}` | `ChatWindow.tsx` message buffer |
| `assistant.text.completed` | `status` | `"status"` | None | Completion handler |
| `assistant.behavior` | `assistant.behavior` | `"assistant.behavior"` | `payload: {clip, parameters}` | Godot avatar bridge |
| `assistant.expression` | `assistant.expression` | `"assistant.expression"` | `payload: {expression, intensity}` | Godot avatar bridge |
| `turn.completed` | `state_change` | `"state_change"` | `state: "COMPLETED"` | Status banner |
| `turn.failed` | `error` | `"error"` | `state: "ERROR"`, `error: "..."` | Error toast / banner |

---

## 5. Security & Privacy Guardrails

1. **Zero Raw Memory Leakage:** Long-term memory context retrieved during Stage 6 is strictly internal. It is injected into system prompts for the LLM, but **never** placed into event payloads sent to the client.
2. **System Prompt Redaction:** Internal reasoning prompts, system persona instructions, and routing metadata are never exposed in `payload`.
3. **Tenant & Conversation Isolation:** Events are strictly filtered by `conversation_id` and `turn_id`. SSE connections can only receive events belonging to the active request channel.
4. **Action Whitelist Enforcement:** Only the 18 canonical animations are dispatched in `assistant.behavior`. Any unmapped or potentially malicious clip name is immediately scrubbed to `"LIB_idle"`.

