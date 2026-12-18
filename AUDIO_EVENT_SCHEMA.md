# SAKI VERSIONED CONVERSATION EVENT CONTRACT & SSE SCHEMA (v3.3.0)

**Author:** Saki Core AI & Architecture Team  
**Date:** November 15, 2026  
**Schema Version:** `3.3.0`  
**Module:** `backend/services/conversation/events.py`  
**Test Suite:** `backend/tests/test_phase3_3_streaming_audio.py` (TestAudioEventContract)  

---

## 1. Executive Contract Overview

The Saki Conversation Event Contract provides a single, versioned event stream across text, streaming text, and voice interaction modes.
In **Schema v3.3.0**, first-class support for **sentence-chunked audio streaming**, **real-time viseme synchronization**, and **cooperative audio cancellation** is introduced, while maintaining 100% wire-format backward compatibility with existing frontends (`ChatWindow.tsx`) and legacy SSE parsers.

---

## 2. Event Catalog & Taxonomy

| Event Type Enum | Schema Value | SSE Channel | Lifecycle Role |
| :--- | :--- | :--- | :--- |
| `TURN_STARTED` | `turn.started` | `state_change` | Emitted immediately when turn registration passes. |
| `ASSISTANT_THINKING` | `assistant.thinking` | `state_change` | Model routing, memory backend, and cognitive task classification. |
| `ASSISTANT_BEHAVIOR` | `assistant.behavior` | `assistant.behavior` | Initial Godot animation clip, posture, and facial expression. |
| `ASSISTANT_EXPRESSION`| `assistant.expression`| `assistant.expression`| Initial facial expression and baseline blend shapes. |
| `ASSISTANT_TEXT_DELTA` | `assistant.text.delta` | `token` | Incremental LLM token deltas as generated. |
| `ASSISTANT_AUDIO_STARTED`| `assistant.audio.started`| `audio_started` | **Phase 3.3:** Emitted when the first sentence chunk begins synthesis. |
| `ASSISTANT_VISEME_STARTED`| `assistant.viseme.started`| `viseme_started` | **Phase 3.3:** Emitted when viseme trajectory begins. |
| `ASSISTANT_AUDIO_CHUNK` | `assistant.audio.chunk` | `audio_chunk` | **Phase 3.3:** Incremental 24kHz Base64 audio chunk with duration & TTFPA. |
| `ASSISTANT_VISEME_FRAME` | `assistant.viseme.frame` | `viseme` | **Phase 3.3:** Aligned viseme frame with Godot blend shape weights. |
| `ASSISTANT_TEXT_COMPLETED`| `assistant.text.completed`| `status` | Full repaired and translated text completed. |
| `ASSISTANT_AUDIO_COMPLETED`| `assistant.audio.completed`| `audio_completed`| **Phase 3.3:** All chunks synthesized; total duration & TTFPA summary. |
| `ASSISTANT_VISEME_COMPLETED`| `assistant.viseme.completed`| `viseme_completed`| **Phase 3.3:** All viseme frames aligned. |
| `ASSISTANT_AUDIO_INTERRUPTED`| `assistant.audio.interrupted`| `audio_interrupted`| **Phase 3.3:** Synthesis cancelled mid-flight by client. |
| `TURN_COMPLETED` | `turn.completed` | `state_change` | Turn finalized successfully; caches result. |
| `TURN_INTERRUPTED` | `turn.interrupted` | `state_change` | Turn halted by cancellation token. |
| `TURN_FAILED` | `turn.failed` | `error` | Unhandled error during turn processing. |

---

## 3. Phase 3.3 Event Schemas & Wire Payloads

### 3.1. `assistant.audio.chunk`
Emitted immediately when an individual sentence chunk finishes Kokoro TTS synthesis.

**Wire Format (SSE):**
```
event: audio_chunk
data: {
  "event_id": "evt_9c18d8bf62a1",
  "schema_version": "3.3.0",
  "conversation_id": "conv_demo",
  "turn_id": "turn_001",
  "event_type": "audio_chunk",
  "timestamp": 1794721110.1234,
  "chunk_id": "chk_8d7e6f5a",
  "sequence_number": 1,
  "duration_seconds": 2.048,
  "is_final": false,
  "audio_base64": "UklGRu52AABXQVZFZm10IBAAAAABAAEAwF0AAIC7AAACABAAZGF0YXJ2...",
  "payload": {
    "chunk_id": "chk_8d7e6f5a",
    "sequence_number": 1,
    "text": "Namaste! Welcome back to Saki.",
    "duration_seconds": 2.048,
    "sample_rate": 24000,
    "is_final": false,
    "latency_ms": 1190.43,
    "ttfpa_ms": 1190.43,
    "audio_size_bytes": 98348,
    "viseme_count": 28,
    "audio_base64": "UklGRu52AABXQVZF..."
  }
}
```

### 3.2. `assistant.viseme.frame`
Emitted for each aligned mouth shape associated with an audio chunk.

**Wire Format (SSE):**
```
event: viseme
data: {
  "event_id": "evt_4b2c1d0e8f7a",
  "schema_version": "3.3.0",
  "conversation_id": "conv_demo",
  "turn_id": "turn_001",
  "event_type": "viseme",
  "timestamp": 1794721110.1245,
  "viseme": "AA",
  "start_time": 0.08,
  "duration": 0.145,
  "blendshape_targets": {
    "Viseme_AA": 0.85,
    "viseme_aa": 0.85,
    "AA": 0.85
  },
  "payload": {
    "viseme": "AA",
    "start_time": 0.08,
    "duration": 0.145,
    "confidence": 0.90,
    "chunk_id": "chk_8d7e6f5a",
    "blendshape_targets": {
      "Viseme_AA": 0.85,
      "viseme_aa": 0.85,
      "AA": 0.85
    }
  }
}
```

### 3.3. `assistant.audio.completed`
Emitted when all sentence chunks in the turn have been synthesized.

**Wire Format (SSE):**
```
event: audio_completed
data: {
  "event_id": "evt_7f8e9d0c1b2a",
  "schema_version": "3.3.0",
  "conversation_id": "conv_demo",
  "turn_id": "turn_001",
  "event_type": "audio_completed",
  "timestamp": 1794721112.5432,
  "payload": {
    "duration_seconds": 6.82,
    "voice": "af_heart",
    "has_audio": true,
    "chunk_count": 3,
    "ttfpa_ms": 1190.43
  }
}
```

### 3.4. `assistant.audio.interrupted`
Emitted immediately when cooperative cancellation aborts in-flight synthesis.

**Wire Format (SSE):**
```
event: state_change
data: {
  "event_id": "evt_1a2b3c4d5e6f",
  "schema_version": "3.3.0",
  "conversation_id": "conv_demo",
  "turn_id": "turn_001",
  "event_type": "state_change",
  "state": "IDLE",
  "activity": "Audio synthesis interrupted",
  "interrupted": true,
  "timestamp": 1794721110.8901,
  "payload": {
    "reason": "cancelled_by_client"
  }
}
```

---

## 4. Backward Compatibility Layer

Existing clients listening to legacy SSE channels receive top-level fields injected transparently by `ConversationEvent.to_sse()`:
- `assistant.text.delta`: Injects `chunk` and `event_type="token"` for token accumulators.
- `assistant.audio.chunk`: Injects `audio_base64`, `chunk_id`, `sequence_number`, `duration_seconds`.
- `assistant.thinking`, `turn.started`, `turn.completed`: Inject `state` and `activity` for HUD badges.
- `assistant.audio.interrupted`: Injects `state="IDLE"` and `interrupted=true`.
