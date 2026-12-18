# SAKI PHASE 3.2 — UNIFIED TURN PIPELINE ARCHITECTURE
**Author:** Saki Architecture & Core Engineering  
**Date:** November 13, 2026  
**Status:** Completed & Production Validated  
**Safety Invariants:** Avatar Rig Frozen | Memory Hash Verified (`AE8220...`) | 112/112 Tests Passing  

---

## 1. Executive Summary & Objective

In Phase 3.1, the architectural audit identified a critical system flaw: **pipeline bifurcation between streaming and non-streaming conversation paths**. Streaming text chat bypassed `UnifiedBrainEngine`, executing a duplicate 500-line routine that completely omitted `BehaviorPlanner`. Consequently, web chat users experienced a frozen, non-reactive 3D avatar.

In **Phase 3.2**, we have established a single, authoritative execution pipeline: `UnifiedTurnPipeline` located in [backend/services/conversation/](file:///c:/Users/gurus/work/saki/backend/services/conversation/). 

### Key Accomplishments:
1. **Consolidated Execution Kernel:** All conversation turns—non-streaming text (`POST /api/chat`), streaming text (`POST /api/chat/stream`), and voice conversation (`POST /api/voice/turn`)—now execute through the same underlying `UnifiedTurnPipeline` instance.
2. **Behavior Planning on Every Turn:** Body gestures and facial expressions are planned deterministically at the onset of every turn, verified against the canonical 18-action registry, and emitted immediately in the event stream.
3. **Structured Versioned Events (`v3.2.0`):** Replaced ad-hoc events with a formal versioned event schema (`ConversationEvent`) that supports both modern structured payloads and legacy SSE format for existing frontend consumers (`ChatWindow.tsx`).
4. **Idempotency & Concurrency Management:** Unified request deduplication and in-flight locking in `TurnIdempotencyManager`.
5. **Zero Breaking Changes:** All 100 previous automated tests plus 12 new Phase 3.2 integration tests pass (112/112 passing in 40.19s), and `data/memory.json` hash remains 100% byte-for-byte identical.

---

## 2. Architecture Topology

```mermaid
flowchart TD
    subgraph ClientSurfaces["Client Interaction Surfaces"]
        WebChat["Next.js Web Chat\n(/api/chat/stream - SSE)"]
        RestChat["REST Client\n(/api/chat - JSON)"]
        VoiceClient["Voice Turn Client\n(/api/voice/turn - Audio)"]
    end

    subgraph Adapters["Transport Adapters & Normalization"]
        ChatStreamRoute["chat_stream(req)\nroutes/chat.py"]
        ChatRestRoute["chat(req)\nroutes/chat.py"]
        VoiceRoute["execute_voice_turn(req)\nroutes/voice.py"]
        VoiceOrch["voice_orchestrator.py\n(Faster-Whisper STT)"]
        BrainEngineAdapter["brain_engine.py\n(Legacy UnifiedBrainEngine)"]
    end

    subgraph SharedExecution["Authoritative Execution Layer (backend/services/conversation/)"]
        Pipeline["UnifiedTurnPipeline\n(pipeline.py)"]
        Idempotency["TurnIdempotencyManager\n(idempotency.py)"]
        Events["ConversationEvent (v3.2.0)\n(events.py)"]
        Persistence["ConversationPersistence\n(persistence.py)"]
    end

    subgraph CoreServices["Unified Subsystem Services"]
        Multilingual["MultilingualService\n(Language Detection)"]
        Orchestrator["SakiModelOrchestrator\n(Routing Decision)"]
        CanaryMem["CanaryMemoryManager\n(SQLite / JSON Gate)"]
        Planner["BehaviorPlanner\n(18 Canonical Actions)"]
        ModelInference["stream_model() / call_model()\n(Ollama / Gemini Resilient Provider)"]
        Evaluator["evaluate_response()\n(Quality & Persona Check)"]
        Admission["MemoryAdmissionEngine\n(Admission Gatekeeper)"]
        TTS["tts_service.py\n(Kokoro-82M ONNX)"]
    end

    %% Wiring
    WebChat --> ChatStreamRoute
    RestChat --> ChatRestRoute
    VoiceClient --> VoiceRoute --> VoiceOrch --> BrainEngineAdapter

    ChatStreamRoute -->|TurnRequest| Pipeline
    ChatRestRoute -->|TurnRequest| Pipeline
    BrainEngineAdapter -->|TurnRequest| Pipeline

    Pipeline --> Idempotency
    Pipeline --> Multilingual
    Pipeline --> Orchestrator
    Pipeline --> CanaryMem
    Pipeline --> Planner
    Pipeline --> ModelInference
    Pipeline --> Evaluator
    Pipeline --> Admission
    Pipeline --> Persistence
    Pipeline --> TTS

    Pipeline -->|Yields ConversationEvent| Events
    Events -->|to_sse()| WebChat
    Pipeline -->|TurnResult| ChatRestRoute
    Pipeline -->|TurnResult| BrainEngineAdapter
```

---

## 3. Package & Module Structure

The shared conversation architecture is organized within `backend/services/conversation/`:

```
backend/services/conversation/
├── __init__.py           # Public exports: pipeline, events, types, idempotency
├── events.py             # Versioned ConversationEvent contract (v3.2.0) & SSE serializer
├── types.py              # Canonical TurnRequest & TurnResult dataclasses + schema mappers
├── idempotency.py        # Thread-safe request deduplication & turn caching with TTL
├── persistence.py        # Thread-safe conversation thread storage (data/conversations.json)
└── pipeline.py           # UnifiedTurnPipeline implementation
```

---

## 4. End-to-End Pipeline Execution Flow

Every turn undergoes 13 standardized execution stages inside `UnifiedTurnPipeline.execute_stream()`:

1. **Idempotency Gate:** Checks `idempotency_manager.register_turn(conv_id, turn_id)`. If turn is already in-flight, rejects concurrent duplicate. If previously completed within TTL (300s), replays cached events.
2. **Turn Initialization:** Calls `event_manager.start_request()`, emits `ConversationEventType.TURN_STARTED`.
3. **Language Detection & Translation:** Analyzes text with `multilingual_service`. If input is non-English, transparently translates to English for routing and reasoning.
4. **Context & History Assembly:** Loads conversation history from `memory` and attachments via `get_attachment_context()`.
5. **Orchestration & Routing:** Invokes `SakiModelOrchestrator.classify_request()`. Resolves cognitive state, emotional assessment, model selection (`phi3:latest`, `llama3`, or `gemini-2.5-flash`), and task category.
6. **Memory Retrieval:** Invokes `canary_memory_manager.retrieve_context()`. Respects `SAKI_MEMORY_BACKEND` (`json`, `canary`, or `sqlite`) and enforces tenant isolation.
7. **Thinking State:** Emits `ConversationEventType.ASSISTANT_THINKING` with telemetry (model, mode, memory backend).
8. **Behavior & Expression Planning:** Invokes `behavior_planner.plan_behavior()`.
   - Validates resolved clip against `CANONICAL_ACTIONS` (the 18 canonical clips).
   - Updates `behavior_planner._current_command` for polling clients.
   - Emits `ConversationEventType.ASSISTANT_BEHAVIOR` and `ConversationEventType.ASSISTANT_EXPRESSION` immediately so clients begin animating before inference finishes.
9. **Streaming Inference:** Streams tokens via `stream_model()`. Checks `cancellation_token` per chunk for instant barge-in support. Emits `ConversationEventType.ASSISTANT_TEXT_DELTA`.
10. **Quality Evaluation & Controlled Regeneration:** Inspects text via `evaluate_response()`. Repairs persona issues or triggers controlled regeneration if degraded.
11. **Output Translation:** If user spoke a non-English language, translates final response back to native language via `translation_service.from_english()`. Emits `ConversationEventType.ASSISTANT_TEXT_COMPLETED`.
12. **Persistence & Long-Term Memory Admission:**
    - Evaluates candidate facts via `MemoryAdmissionEngine`.
    - Updates long-term memory via `canary_memory_manager.update_turn_memory()`.
    - Appends turn to `conversations.json` via `append_message_to_conversation()`.
13. **Audio Synthesis & Completion:** If voice mode or TTS enabled, synthesizes speech via Kokoro-82M, emitting `ASSISTANT_AUDIO_STARTED` and `ASSISTANT_AUDIO_COMPLETED`. Concludes with `ConversationEventType.TURN_COMPLETED` and caches result in `idempotency_manager`.

---

## 5. Interface Integration

### 5.1 Streaming Text (`POST /api/chat/stream`)
In [backend/routes/chat.py](file:///c:/Users/gurus/work/saki/backend/routes/chat.py):
```python
@router.post("/chat/stream")
def chat_stream(req: ChatRequest):
    turn_req = chat_request_to_turn_request(req)

    def generate():
        for event in unified_turn_pipeline.execute_stream(turn_req):
            yield event.to_sse()

    return StreamingResponse(generate(), media_type="text/event-stream")
```

### 5.2 Non-Streaming Text (`POST /api/chat`)
In [backend/routes/chat.py](file:///c:/Users/gurus/work/saki/backend/routes/chat.py):
```python
@router.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest):
    turn_req = chat_request_to_turn_request(req)
    result = unified_turn_pipeline.execute_sync(turn_req)
    return turn_result_to_chat_response(result)
```

### 5.3 Voice Conversation (`POST /api/voice/turn`)
In [backend/services/voice_orchestrator.py](file:///c:/Users/gurus/work/saki/backend/services/voice_orchestrator.py):
Faster-Whisper transcribes audio, normalizes parameters, and invokes `brain_engine.execute_turn(unified_req)`. Because `brain_engine.execute_turn()` now delegates to `unified_turn_pipeline.execute_sync(turn_req)`, voice turns run through the exact same execution kernel.

---

## 6. Verification Status & Invariant Preservation

- [x] **Pre-Phase-3.2 Backup Created & Verified:** `BACKUP_PRE_PHASE3_2_UNIFIED_PIPELINE_20261113_001147` (226 files, 100% SHA-256 match).
- [x] **Memory Baseline Preserved:** `data/memory.json` hash = `AE8220A32785DE3200090AAD33F3F94FED15A3E65CAD1B498D415F6BDC908799`.
- [x] **Default Backend:** `SAKI_MEMORY_BACKEND=json` preserved.
- [x] **Character Model Immutability:** `saki_v2_base.blend` / `Untitled.blend`, skeleton, kurti weights, and textures untouched.
- [x] **All Automated Tests Passing:** 112 passed out of 112 tests across the complete test suite.

