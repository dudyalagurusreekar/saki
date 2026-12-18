# SAKI PHASE 3.1 — UNIFIED CONVERSATION ARCHITECTURE
**Author:** Saki Architecture & Core Engineering  
**Date:** November 12, 2026  
**Status:** Architecture Specification (Phase 3 Integration Target)  
**Safety Status:** Avatar Frozen | Memory Invariants Guaranteed | Backward Compatible  

---

## 1. Executive Vision & Architectural Objective

The goal of Phase 3 is to elevate Saki from a collection of isolated subsystems into a **cohesive, real-time multimodal AI companion**. 

In the target architecture, a conversation turn—whether initiated via typing in the web UI, speaking through a headset microphone, or interacting in a desktop window—flows through **one single, unified companion pipeline**. 

### Core Architectural Principles:
1. **Single Source of Truth:** Unify `/api/chat/stream`, `/api/chat`, and `/api/voice/turn` into a single `UnifiedTurnPipeline`.
2. **Universal Behavior Dispatch:** Every turn, regardless of input modality, resolves 3D gestures and facial expressions via `BehaviorPlanner`.
3. **Pipelined Multimodal Streaming:** LLM tokens, sentence-chunked audio, viseme trajectories, and behavioral actions stream concurrently.
4. **Push-Based Avatar Bridge:** Replace high-overhead 10 Hz HTTP polling with a real-time WebSocket avatar bridge.
5. **Zero Disruption to Memory Invariants:** Preserve SQLite dual-path (`saki_memory.db`) and legacy JSON fallback (`SAKI_MEMORY_BACKEND=json`).

---

## 2. Unified Turn Lifecycle: End-to-End Pipeline

```mermaid
flowchart TD
    subgraph Inputs["1. Multimodal Input Ingestion"]
        TextInput["Web Text Stream\n(POST /api/chat/stream)"]
        VoiceInput["Browser Audio Upload\n(POST /api/voice/turn)"]
        MicInput["Host Hardware Mic\n(PyAudio + Silero VAD)"]
    end

    subgraph Perception["2. Perception & Transcription"]
        WhisperSTT["Faster-Whisper STT\n(int8 / CPU)"]
        VoiceInput --> WhisperSTT
        MicInput --> WhisperSTT
    end

    subgraph UnifiedCore["3. UnifiedTurnPipeline (UnifiedBrainEngine)"]
        LangIntent["Language & Intent Router\n(MultilingualService + Orchestrator)"]
        MemRecall["Memory Recall Gate\n(SQLite Hybrid RRF or JSON Fallback)"]
        ContextPlan["Awareness & Response Planner\n(SakiAwareness + Prompt Assembler)"]
        BehavPlan["Behavior Action Resolver\n(BehaviorPlanner -> 18 Clips + 25 Shapes)"]
        
        TextInput --> LangIntent
        WhisperSTT -->|Transcribed Text| LangIntent
        LangIntent --> MemRecall --> ContextPlan --> BehavPlan
    end

    subgraph Generation["4. Pipelined Generation & Streaming"]
        LLMStream["Ollama / Gemini Stream Generator\n(Yields Raw Tokens)"]
        SentenceSplit["Sentence-Boundary Splitter\n(Buffers to [.!?\n])"]
        KokoroStream["Kokoro-82M TTS Worker Pool\n(Synthesizes Audio per Sentence)"]
        LipSyncAlign["Lip-Sync & Viseme Mapper\n(Generates 60 FPS Viseme Curves)"]
        
        BehavPlan --> LLMStream
        LLMStream --> SentenceSplit
        SentenceSplit --> KokoroStream
        SentenceSplit --> LipSyncAlign
    end

    subgraph Dispatch["5. Multimodal Event Bus (SSE & WebSocket)"]
        EventBus["Saki Multimodal Dispatcher\n(Tokens, Audio Chunks, Visemes, Gestures)"]
        LLMStream -->|Text Tokens| EventBus
        KokoroStream -->|Audio Chunks| EventBus
        LipSyncAlign -->|Viseme Packets| EventBus
        BehavPlan -->|Behavior Command| EventBus
    end

    subgraph Clients["6. Synchronized Companion Clients"]
        WebClient["Next.js Web UI\n(ChatWindow + SakiCore)"]
        GodotClient["Godot 4.3 3D Character Runtime\n(SAKI_RIG + Audio + LipSync)"]
        
        EventBus -->|SSE Stream| WebClient
        EventBus -->|WebSocket Stream| GodotClient
    end

    subgraph PostTurn["7. Post-Turn Persistence & Audit"]
        AdmissionGate["Memory Admission Gatekeeper\n(Confidence >= 0.70)"]
        SQLitePersist["SQLite Insertion & WAL Commit\n(memories, embeddings, audit_log)"]
        EventBus --> PostTurn
        PostTurn --> AdmissionGate --> SQLitePersist
    end
```

---

## 3. Detailed Stage Specifications

### Stage 1: Perception & Ingestion
- Accepts text strings (`ChatRequest`) or binary audio payloads (`VoiceTurnRequest`).
- If audio is received, Faster-Whisper transcribes speech into text in $\sim 200\text{ms}$.
- Emits `SakiEventType.STATE_CHANGE` $\rightarrow$ `SakiState.THINKING`.

### Stage 2: Intent, Language & Memory Recall
- `MultilingualService` identifies the source language (defaulting to `en` if confidence is low).
- `SakiModelOrchestrator` determines task category (`CASUAL_CHAT`, `DEEP_REASONING`, `CURRENT_EXTERNAL_FACT`).
- **Memory Retrieval:**
  - If `SAKI_MEMORY_BACKEND=sqlite` (or `canary`): executes hybrid vector + FTS5 retrieval with temporal decay.
  - If `SAKI_MEMORY_BACKEND=json`: loads structured categorized JSON facts from `data/memory.json`.
- Injects recalled memories, emotional state, and user preferences into `build_saki_system_prompt()`.

### Stage 3: Behavior Planning & Avatar Coordination
- Prior to LLM generation, `behavior_planner.plan_behavior()` evaluates:
  $$\text{Action} = f(\text{QueryIntent}, \text{EmotionalState}, \text{ConversationalTone})$$
- Selects the target animation clip (e.g., `LIB_communication_explain`, `LIB_namaste_hold`, `LIB_thinking`).
- Computes baseline facial expression shape weights (smile, eyebrow raise, eye squint).
- **Critical Fix:** Broadcasts `behavior_command` event immediately so the avatar begins reacting *while* the model generates speech!

### Stage 4: Streaming LLM Generation & Sentence-Chunked TTS
- Initiates Ollama streaming generator (`phi3:latest` default).
- Emits raw `token` events over the event bus for immediate web chat display.
- **Sentence Splitter Worker:**
  - Accumulates tokens until reaching a sentence terminator (`.`, `!`, `?`, or newline).
  - Immediately dispatches the completed sentence to Kokoro-82M in an asynchronous worker thread.
  - Synthesizes 24kHz PCM WAV in $\sim 200\text{ms}$.

### Stage 5: Lip-Sync & Viseme Trajectory Generation
- Synthesized sentence phonemes are passed to `saki_lipsync_engine.py`.
- Generates 60 FPS interpolated viseme trajectories for Saki's 10 canonical visemes:
  $$\vec{V}(t) = \begin{bmatrix} v_{\text{AA}}(t), v_{\text{EE}}(t), \dots, v_{\text{TH}}(t) \end{bmatrix}$$
- Bundles audio binary chunk and viseme trajectory packet.

### Stage 6: Multimodal Event Dispatch
All client surfaces receive synchronized payloads via SSE or WebSocket:
```json
{
  "event_type": "multimodal_chunk",
  "turn_id": "turn_12345",
  "sequence_index": 1,
  "text": "Hello! It is wonderful to talk with you today.",
  "audio_base64": "UklGRi...",
  "duration_seconds": 2.45,
  "behavior": {
    "action": "LIB_communication_explain",
    "blend_shape_weights": { "Basis_Smile_L": 0.35, "Basis_Smile_R": 0.35 }
  },
  "visemes": [
    { "time_ms": 0.0, "weights": { "AA": 0.0, "EE": 0.0 } },
    { "time_ms": 33.3, "weights": { "AA": 0.8, "EE": 0.1 } }
  ]
}
```

### Stage 7: Post-Turn Persistence & Audit
- `MemoryExtractionEngine` extracts candidate facts from the user's turn.
- `MemoryAdmissionGatekeeper` evaluates candidate confidence and updates SQLite or JSON memory.
- Emits `SakiEventType.STATE_CHANGE` $\rightarrow$ `SakiState.IDLE`.

---

## 4. Avatar Bridge Protocol: WebSocket Upgrade

To eliminate the inefficiencies and latency of 10 Hz HTTP polling, Phase 3 establishes a dedicated WebSocket bridge:

- **Endpoint:** `ws://localhost:8000/api/v1/saki/avatar/stream`
- **Direction:** Full-duplex bidirectional stream between FastAPI and Godot.
- **Payloads from Server $\rightarrow$ Godot:**
  - `BEHAVIOR_TRIGGER`: Triggers body animation clip transitions.
  - `EXPRESSION_UPDATE`: Sets facial blend shape targets.
  - `AUDIO_VISEME_CHUNK`: Delivers synchronized audio buffer and 60 FPS viseme tracks.
  - `INTERRUPT`: Orders immediate cessation of current speech animation and returns avatar to listening pose.
- **Payloads from Godot $\rightarrow$ Server:**
  - `HEARTBEAT`: Runtime status and FPS.
  - `USER_INTERACTION`: Window focus, camera orbit angles, or user click cues.

---

## 5. Backward Compatibility & Rollback Safety

1. **REST & Streaming Coexistence:** Existing legacy endpoints (`/api/chat`, `/api/voice/turn`, `/api/v1/saki/behavior/current`) will be retained as thin wrappers around `UnifiedTurnPipeline`.
2. **Memory Safety:** `SAKI_MEMORY_BACKEND=json` remains fully supported and 100% compliant with existing tests.
3. **Asset Immutability:** Godot scenes and Blender master files (`saki_v2_base.blend`) require zero re-rigging or geometry alterations; all improvements hook into existing exposed blend shapes and animation names.

---

## 6. Baseline Verification & Invariants

- [x] Pre-Phase-3.1 Backup Verified: `BACKUP_PRE_PHASE3_1_INTEGRATION_AUDIT_20261112_233926`
- [x] Memory SHA-256 Verified: `AE8220A32785DE3200090AAD33F3F94FED15A3E65CAD1B498D415F6BDC908799`
- [x] Avatar Rig, Mesh, Textures & Blend Files Unmodified.
- [x] Non-destructive architecture specification.

