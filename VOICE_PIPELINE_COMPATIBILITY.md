# SAKI VOICE PIPELINE COMPATIBILITY & INTEGRATION
**Document Version:** 1.0.0  
**Phase:** 3.2 Unified Turn Pipeline Consolidation  
**Date:** November 13, 2026  
**Status:** Validated in Production  

---

## 1. Executive Summary

A primary goal of Phase 3.2 is ensuring that voice conversations share the exact same cognitive intelligence, long-term memory retrieval, persona fidelity, and behavior planning as text-based chat. Previously, voice interactions routed through disparate wrapper functions, creating divergence in context injection and memory recording.

Under Phase 3.2, **voice conversation turns are 100% unified with text and streaming turns** through `UnifiedTurnPipeline`. Voice requests entering via `POST /api/voice/turn` transcribe audio with Faster-Whisper, route into `UnifiedTurnPipeline.execute_sync()`, and synthesize high-fidelity speech using Kokoro-82M ONNX.

---

## 2. End-to-End Voice Turn Ingestion Flow

```mermaid
sequenceDiagram
    autonumber
    actor User as Voice User / Audio Client
    participant API as routes/voice.py (/api/voice/turn)
    participant Orch as VoiceOrchestrator
    participant STT as Faster-Whisper STT
    participant Brain as UnifiedBrainEngine
    participant Kernel as UnifiedTurnPipeline
    participant Mem as CanaryMemoryManager
    participant Plan as BehaviorPlanner
    participant LLM as Saki Resilient Model Provider
    participant TTS as Kokoro-82M ONNX TTS

    User->>API: POST /api/voice/turn (Audio Bytes / FormData)
    API->>Orch: execute_voice_turn(audio_input, voice="af_heart")
    
    rect rgb(240, 245, 255)
    Note over Orch,STT: Step 1: Speech-to-Text (STT)
    Orch->>STT: transcribe_speech(audio_input)
    STT-->>Orch: transcript: "Namaste Saki, what is my project?", lang: "en"
    end

    rect rgb(255, 250, 240)
    Note over Orch,Kernel: Step 2: Unified Execution Routing
    Orch->>Brain: execute_turn(UnifiedTurnRequest(VOICE))
    Brain->>Kernel: execute_sync(TurnRequest(voice_mode=True))
    Kernel->>Mem: retrieve_context() (JSON / SQLite backend)
    Kernel->>Plan: plan_behavior() (18 Canonical Actions)
    Kernel->>LLM: call_model() (Resilient Inference)
    Kernel->>Mem: update_turn_memory() (Admission Engine)
    Kernel->>TTS: synthesize_response() (Kokoro-82M)
    TTS-->>Kernel: Audio Bytes (24kHz PCM / WAV)
    Kernel-->>Brain: TurnResult (text, audio, behavior, telemetry)
    Brain-->>Orch: ChatResponse
    end

    Orch-->>API: VoiceTurnResult (transcript, text, audio_base64, clip)
    API-->>User: JSON Response with Audio & Animation Data
```

---

## 3. Subsystem Breakdown & Implementation

### 3.1 Speech-to-Text (Faster-Whisper)
Audio ingestion in [backend/services/voice_orchestrator.py](file:///c:/Users/gurus/work/saki/backend/services/voice_orchestrator.py) relies on `stt_service.transcribe_speech()`.
- **Pre-Processing:** Normalizes sample rates, strips silence, and checks for unvoiced audio frames. If unvoiced, returns an immediate polite fallback ("I didn't catch that. Could you please speak again?") without engaging LLM inference.
- **Language Detection:** Detects spoken language (English, Telugu, Kannada, Hindi) and passes detected language tags into the pipeline.

### 3.2 Delegation to `UnifiedTurnPipeline`
In [backend/services/brain_engine.py](file:///c:/Users/gurus/work/saki/backend/services/brain_engine.py):
```python
# Convert legacy UnifiedTurnRequest / dict to canonical TurnRequest
turn_req = TurnRequest(
    user_input=norm_req.query,
    conversation_id=conv_id,
    turn_id=turn_id,
    request_id=req_id,
    attachments=norm_req.attachments,
    language_mode=norm_req.language_hint or "AUTO",
    voice_mode=True,
    voice_name=voice_override or "af_heart",
    voice_speed=speed_override or 1.0,
    is_canary=is_canary,
    user_id=user_id,
    enable_tts=True
)

turn_result = unified_turn_pipeline.execute_sync(turn_req)
return turn_result_to_chat_response(turn_result)
```

### 3.3 Text-to-Speech (Kokoro-82M ONNX)
- When `enable_tts=True` or `voice_mode=True`, Stage 13 of `UnifiedTurnPipeline` invokes `tts_service.synthesize_response()`.
- Generates 24 kHz high-fidelity synthesized speech.
- Binds audio payload into `TurnResult.audio_bytes` and `TurnResult.audio_base64`.
- Logs discrete performance latencies: `stt_latency_ms`, `llm_latency_ms`, `tts_latency_ms`, and `total_latency_ms`.

---

## 4. Safety Invariants & Boundary Guarantees

1. **Memory Isolation & Invariant Preservation:**
   - Voice turns participate in the identical `CanaryMemoryManager` retrieval and admission lifecycle.
   - Long-term facts learned during voice conversations are persisted to `data/memory.json` (or SQLite canary threads) under strict multi-tenant isolation.
   - Baseline hash of `data/memory.json` (`AE8220A32785...`) remained fully intact across regression test cycles.
2. **Behavior Synchronization:**
   - Every voice turn yields an authoritative skeletal animation clip from `CANONICAL_ACTIONS` (e.g. `LIB_explaining`, `LIB_friendly_greeting`) and facial blend shape, ensuring avatar animation synchronizes with speech.
3. **Turn Locking & Interruption Controller:**
   - `VoiceOrchestrator._turn_lock` guarantees mutual exclusion during audio capture and playback.
   - `interruption_controller.trigger_interruption()` allows immediate client barge-in, aborting ongoing speech playback without corrupting pipeline state.

---

## 5. Phase 3.3 Readiness (Sentence-Chunked Streaming Audio)

While Phase 3.2 implements synchronous turn execution for the legacy `POST /api/voice/turn` endpoint, the architectural foundation has been positioned specifically for **Phase 3.3 (Sentence-Chunked Streaming Audio Synthesis & Viseme Alignment)**:

- **Versioned Audio Events Defined:** `events.py` already includes `assistant.audio.started`, `assistant.audio.chunk`, and `assistant.audio.completed`.
- **Token Stream Interceptor Ready:** In `UnifiedTurnPipeline.execute_stream()`, sentence boundary detection (`[.!?\n]`) can be seamlessly plugged into the token streaming loop to dispatch Kokoro audio chunks incrementally.
- **Zero Premature Implementation:** No premature WebSocket bridges, mock viseme streams, or untested audio streaming loops were introduced, adhering strictly to Phase 3.2 scope boundaries.

