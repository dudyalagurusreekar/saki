# SAKI PHASE 3.1 — COMPREHENSIVE SYSTEM ARCHITECTURE AUDIT
**Author:** Saki Architecture & Core Engineering  
**Date:** November 12, 2026  
**Status:** Audit & Integration Baseline (Read-Only Analysis)  
**Safety Status:** Avatar Frozen | Memory Hash Verified (`AE8220...`) | Non-Destructive  

---

## 1. Executive Summary & Purpose

Phase 3.1 marks the pivotal transition of Saki from isolated subsystems (Phase 1 conversational core, Phase 2 intelligent SQLite memory, Godot 3D humanoid avatar, and Next.js web frontend) into a **single, unified companion architecture**.

This audit provides an exhaustive architectural inspection across all 5 operational layers of Saki:
1. **Intelligence Layer**: `UnifiedBrainEngine`, `SakiModelOrchestrator`, local Ollama LLMs (Phi-3, Llama 3), Google Gemini 2.5 Flash escalation, context token budgeting, and fallback topologies.
2. **Memory Layer**: Production-ready SQLite dual-path (`saki_memory.db`), legacy JSON fallback (`data/memory.json`), candidate extraction, memory admission gatekeeper, temporal decay, and hybrid retrieval.
3. **Voice Pipeline**: Faster-Whisper STT, Kokoro-82M ONNX TTS (`af_heart`), Silero VAD microphone capture, and sub-30ms interruption/barge-in control.
4. **Avatar & Animation Runtime**: Godot 4.3 desktop runtime, 135-bone `SAKI_RIG`, 18 canonical animation clips (`LIB_*`), 25 facial shape keys, 10 canonical visemes, and `BehaviorPlanner`.
5. **Frontend Layer**: Next.js 14 web client, `ChatWindow`, `SakiCore` 2D canvas visualizer, `MemoryModal`, and state stream subscription.

### Key Audit Finding: The Architectural Bifurcation
The audit identified a primary systemic architectural issue: **pipeline bifurcation between streaming and non-streaming paths**.
- The non-streaming endpoint `/api/chat` and the voice turn endpoint `/api/voice/turn` route through `UnifiedBrainEngine.execute_turn()` in [backend/services/brain_engine.py](file:///c:/Users/gurus/work/saki/backend/services/brain_engine.py#L793-L803), which properly plans 3D avatar behaviors via `BehaviorPlanner`.
- The streaming endpoint `/api/chat/stream`, which powers the web chat UI in [frontend/src/components/ChatWindow.tsx](file:///c:/Users/gurus/work/saki/frontend/src/components/ChatWindow.tsx#L403), completely bypasses `UnifiedBrainEngine` and runs an inline clone `_execute_chat_pipeline()` in [backend/routes/chat.py](file:///c:/Users/gurus/work/saki/backend/routes/chat.py#L806). This path **never invokes `BehaviorPlanner`**, causing the 3D avatar to freeze in idle during web chat.

---

## 2. System Architecture Topology

The following diagram illustrates the current topology of Saki, highlighting both active communication paths and current points of disconnection:

```mermaid
flowchart TD
    subgraph Clients["User Interaction Surfaces"]
        WebUI["Next.js Web Frontend (Port 3000)\nChatWindow + SakiCore 2D Canvas"]
        GodotApp["Godot 4.3 3D Character Runtime\n135-Bone SAKI_RIG + 18 Clips"]
        LocalMic["Host Hardware Microphone\n(PyAudio / WASAPI)"]
        LocalSpeaker["Host Hardware Speakers\n(SoundDevice / Winsound)"]
    end

    subgraph FastAPIGateway["FastAPI Gateway (Port 8000)"]
        ChatStreamRoute["/api/chat/stream\n(SSE Token Stream)"]
        ChatRESTRoute["/api/chat\n(Non-Streaming JSON)"]
        VoiceTurnRoute["/api/voice/turn\n(Audio -> STT -> Brain -> TTS)"]
        BehaviorRoute["/api/v1/saki/behavior/current\n(Polling Endpoint)"]
        MemoryRoute["/api/memory/*\n(JSON + SQLite Transparency)"]
    end

    subgraph CoreEngines["Core Processing & Intelligence Engines"]
        ChatPipelineInline["_execute_chat_pipeline()\n(Inline in chat.py - 500 LOC)"]
        BrainEngine["UnifiedBrainEngine\n(brain_engine.py - 876 LOC)"]
        BehaviorPlanner["BehaviorPlanner\n(18 Canonical Gestures)"]
        LipSyncEngine["saki_lipsync_engine.py\n(UNCONNECTED - Phase 13)"]
    end

    subgraph Providers["Model & Audio Providers"]
        OllamaLocal["Ollama Local LLM\n(Phi-3 Mini / Llama 3)"]
        GeminiCloud["Google Gemini 2.5 Flash\n(Escalation / Multimodal)"]
        WhisperLocal["Faster-Whisper STT\n(int8 / CPU)"]
        KokoroLocal["Kokoro-82M ONNX TTS\n(af_heart / 24kHz PCM)"]
        SileroVAD["Silero VAD\n(Voice Activity Detection)"]
    end

    subgraph Persistence["Storage & Memory"]
        MemoryJSON["data/memory.json\n(Legacy Default Backend)"]
        MemorySQLite["data/saki_memory.db\n(FTS5 + Vector SQLite)"]
        ConvsJSON["data/conversations.json\n(Session History)"]
    end

    %% Client to Gateway connections
    WebUI -->|SSE /api/chat/stream| ChatStreamRoute
    WebUI -->|REST /api/voice/turn| VoiceTurnRoute
    WebUI -->|REST /api/memory| MemoryRoute
    GodotApp -->|HTTP Poll (10Hz)| BehaviorRoute
    LocalMic --> SileroVAD --> WhisperLocal

    %% Gateway to Core Engines
    ChatStreamRoute --> ChatPipelineInline
    ChatRESTRoute --> BrainEngine
    VoiceTurnRoute --> BrainEngine

    %% Core Engines to Behavior
    BrainEngine -->|Invokes plan_behavior()| BehaviorPlanner
    ChatPipelineInline -.->|MISSING CALL| BehaviorPlanner
    BehaviorPlanner --> BehaviorRoute

    %% Intelligence to Providers
    ChatPipelineInline --> OllamaLocal
    ChatPipelineInline --> GeminiCloud
    BrainEngine --> OllamaLocal
    BrainEngine --> GeminiCloud
    BrainEngine --> KokoroLocal

    %% Memory Persistence
    BrainEngine --> MemoryJSON
    BrainEngine --> MemorySQLite
    ChatPipelineInline --> MemoryJSON
    ChatPipelineInline --> MemorySQLite

    %% Unconnected Elements
    KokoroLocal -.->|No Viseme Output| LipSyncEngine
    LipSyncEngine -.->|Not Wired| GodotApp
```

---

## 3. Subsystem Audit: Intelligence Layer

### 3.1 Component Inventory
- **Core Orchestrator:** `UnifiedBrainEngine` ([backend/services/brain_engine.py](file:///c:/Users/gurus/work/saki/backend/services/brain_engine.py)), `SakiModelOrchestrator` ([backend/services/orchestrator.py](file:///c:/Users/gurus/work/saki/backend/services/orchestrator.py)).
- **Primary LLM:** Local Ollama (`phi3:latest` default, 3.8B parameter, 4k context window).
- **Secondary / Fallback LLM:** Ollama `llama3:latest` (8B parameter) or Google Gemini 2.5 Flash (`gemini-2.5-flash`).
- **Prompt Architecture:** `build_saki_system_prompt()` in [backend/core/saki_persona.py](file:///c:/Users/gurus/work/saki/backend/core/saki_persona.py). Injects persona, emotional awareness, time of day, active memory facts, and tone directives.
- **Context Management:** Token budgeting and rolling conversation history truncation (Phase 1 hardening). Truncates message history to preserve a strict 4096-token boundary.

### 3.2 Routing & Fallback Logic
The orchestrator classifies user queries into task types:
- `CASUAL_CHAT`: Routed to local `phi3:latest`.
- `DEEP_REASONING` or `TECHNICAL`: Routed to `llama3:latest` or Gemini if cloud access is enabled.
- `CURRENT_EXTERNAL_FACT`: Gated via web search; if local search fails or evidence status is `INSUFFICIENT`, escalated to Gemini Grounded Search via `GeminiEscalationEngine`.
- **Local-Only Privacy Enclosure:** Under `SAKI_LOCAL_ONLY=true` or when cloud privacy is active, all Gemini escalation is bypassed, forcing strict local generation with fallback to Ollama.

### 3.3 Critical Intelligence Gaps
1. **Duplicate Execution Logic:** `_execute_chat_pipeline()` in [backend/routes/chat.py](file:///c:/Users/gurus/work/saki/backend/routes/chat.py#L400-L800) and `UnifiedBrainEngine.execute_turn()` in [backend/services/brain_engine.py](file:///c:/Users/gurus/work/saki/backend/services/brain_engine.py#L600-L870) perform 90% identical tasks (routing, memory retrieval, prompt construction, event logging), but maintain separate codebases. Any fix applied to one must be manually ported to the other.
2. **Behavior Planning Omission:** As noted, `_execute_chat_pipeline()` omits the call to `behavior_planner.plan_behavior()`, severing the avatar from the primary chat interface.

---

## 4. Subsystem Audit: Memory Layer

### 4.1 Component Inventory
- **Backend Selection:** Configurable via `SAKI_MEMORY_BACKEND=json|sqlite|canary` in [backend/core/config.py](file:///c:/Users/gurus/work/saki/backend/core/config.py).
  - Default production setting: `json` (strictly preserved per Phase 2.6).
- **SQLite Database:** `data/saki_memory.db` governed by `SQLiteMemoryManager` ([backend/services/sqlite_memory_manager.py](file:///c:/Users/gurus/work/saki/backend/services/sqlite_memory_manager.py)) with WAL mode, foreign keys, and schema version v3.
- **Schema Architecture:**
  1. `memories`: Primary record table (id, user_id, category, content, confidence, status, created_at, last_accessed_at, access_count, decay_factor).
  2. `memories_fts`: SQLite FTS5 full-text search index over content and category.
  3. `memory_embeddings`: 384-dimensional vector storage linked to memory records.
  4. `conversation_summaries`: Rolling turn summaries for long-term compression.
  5. `memory_conflicts`: Resolution ledger for contradicted user facts.
  6. `memory_audit_log`: Cryptographic audit trail of all insertions, updates, and soft deletions.
- **Candidate Extraction Engine:** `MemoryExtractionEngine` ([backend/services/memory_extraction_engine.py](file:///c:/Users/gurus/work/saki/backend/services/memory_extraction_engine.py)) categorizing inputs into 10 structured domains.
- **Admission Gatekeeper:** `MemoryAdmissionGatekeeper` ([backend/services/memory_admission_policy.py](file:///c:/Users/gurus/work/saki/backend/services/memory_admission_policy.py)) evaluating confidence thresholds (0.75 for identity, 0.70 for preferences) and preventing noise pollution.
- **Hybrid Retrieval:** Reciprocal Rank Fusion (RRF) combining vector similarity (via `saki-local-embed-384`) and FTS5 keyword matching with half-life temporal decay.

### 4.2 Legacy Compatibility & Verification
- `data/memory.json` baseline SHA-256: `AE8220A32785DE3200090AAD33F3F94FED15A3E65CAD1B498D415F6BDC908799`.
- Verified 100% byte-for-byte identical across all Phase 2.1 - 2.6 operations and pre-Phase-3.1 backup.
- Dual-read/shadow-write infrastructure thoroughly validated across 74 automated tests.

---

## 5. Subsystem Audit: Voice Pipeline

### 5.1 Speech Recognition (STT)
- **Engine:** Faster-Whisper (`backend/services/stt_service.py`), leveraging CTranslate2 with `base.en` or `small.en` models.
- **Input Channels:**
  1. REST payload: Base64-encoded audio uploaded to `/api/voice/turn` or `/api/voice/transcribe`.
  2. Hardware Microphone: Server-side capture via `MicrophoneService` ([backend/services/microphone_service.py](file:///c:/Users/gurus/work/saki/backend/services/microphone_service.py)) using PyAudio and Silero VAD.
- **Performance:** STT transcription latency is ~180ms - 320ms on modern x86_64 CPU with int8 quantization.

### 5.2 Speech Synthesis (TTS)
- **Engine:** Kokoro-82M ONNX model ([backend/services/tts_service.py](file:///c:/Users/gurus/work/saki/backend/services/tts_service.py)).
- **Voice Profile:** `af_heart` (stylized, pleasant English female voice).
- **Audio Output:** 24,000 Hz, 16-bit Mono PCM WAV.
- **Hardware Profile:** Real-Time Factor (RTF) of ~0.22 - 0.28 on CPU, zero GPU VRAM requirement.

### 5.3 Interruption & Barge-In
- Governed by `InterruptionController` ([backend/services/interruption_controller.py](file:///c:/Users/gurus/work/saki/backend/services/interruption_controller.py)).
- Employs an atomic `threading.Event` cancellation token.
- Hardware playback abortion via `sounddevice.stop()` or `winsound` handle cancellation achieves verified latency <30ms (measured at 12ms - 18ms).

### 5.4 The Voice-Text Latency Bottleneck
In `ChatWindow.tsx`, when speech is requested for streamed responses, the client waits for the entire text stream to complete before invoking `/api/voice/speak`:
$$\text{Total Latency} = T_{\text{LLM Generation}} (3-5\text{s}) + T_{\text{TTS Synthesis}} (1-2\text{s}) = 4-7\text{s}$$
This represents the single largest barrier to companion intimacy and fluid conversation.

---

## 6. Subsystem Audit: Avatar & Animation Runtime

### 6.1 Character Asset Baseline
- **Protected Master Model:** `saki_v2_base.blend` / `Untitled.blend`.
- **Skeleton:** 135-Bone `SAKI_RIG` (deform bones, facial bone chains, kurti physics helpers, root motion controllers).
- **Mesh Integrity:** Continuous face blueprint, zero sticker masks, harmonized Indian skin tone, slender feminine silhouette.
- **Animations:** 18 canonical clips (`LIB_idle`, `LIB_namaste_hold`, `LIB_thinking`, `LIB_explaining_open_hands`, etc.).
- **Shape Keys:** 25 facial drivers including 10 canonical visemes (`Viseme_AA` to `Viseme_TH`).

### 6.2 Godot 4.3 Runtime
- **Scene File:** `res://scenes/saki_v2_conversational_runtime.tscn` in `C:\Users\gurus\work\saki_runtime_prototype`.
- **Executable:** `Godot_v4.7.2-stable_win64.exe`.
- **Communication Protocol:** HTTP Polling against `http://localhost:8000/api/v1/saki/behavior/current` at 10 Hz.
- **Limitation:** Polling creates 50-100ms jitter, adds constant backend load, and cannot receive synchronous audio or viseme streams.

### 6.3 The Lip-Sync Engine Disconnect
- Phase 13 produced `saki_lipsync_engine.py`, featuring complete phonetic-to-viseme mapping for Saki's 10 canonical visemes and coarticulation curves.
- **Audit Finding:** `saki_lipsync_engine.py` is an unintegrated standalone file. Kokoro TTS does not return phoneme timestamps, and no viseme events are broadcast to Godot. The 3D avatar currently exhibits body gestures and facial emotions, but lacks synchronized phonetic lip movement.

---

## 7. Subsystem Audit: Frontend Layer

### 7.1 Architecture & Tech Stack
- **Framework:** Next.js 14 (React 18, TypeScript, TailwindCSS).
- **Core Viewport:** [frontend/src/app/page.tsx](file:///c:/Users/gurus/work/saki/frontend/src/app/page.tsx) hosting `ChatWindow` and toggling `SakiCorePage`.
- **Visualizer Discrepancy:** The web UI visualizer `SakiCorePage` is a 2D HTML Canvas / WebGL glowing energy orb. It has **no connection or integration with the 3D Godot humanoid character**.
- **Desktop Runtime Isolation:** The user must run Godot as an external native Windows window alongside their browser. `start_saki.py` only starts FastAPI and Next.js, completely omitting Godot.

---

## 8. Summary of Architectural Gaps & Directives for Phase 3

| ID | Domain | Identified Gap | Severity | Target Phase |
|---|---|---|---|---|
| **GAP-01** | Orchestration | Dual pipeline: `/api/chat/stream` duplicates brain engine and omits `BehaviorPlanner`. | Critical | Phase 3.2 |
| **GAP-02** | Voice Latency | Web UI waits for full text generation before requesting TTS audio (4-7s delay). | High | Phase 3.3 |
| **GAP-03** | Lip-Sync | `saki_lipsync_engine.py` unintegrated; Kokoro generates raw audio without visemes. | High | Phase 3.4 |
| **GAP-04** | Avatar Comm | Godot relies on HTTP polling (`GET /behavior/current`) instead of push events. | Medium | Phase 3.4 |
| **GAP-05** | Companion UX | Godot 3D avatar is not launched by `start_saki.py` and is disconnected from Web UI. | High | Phase 3.5 |
| **GAP-06** | UI Transparency | `MemoryModal.tsx` only reads legacy `memory.json`, ignoring Phase 2 SQLite data. | Medium | Phase 3.5 |

This concludes the Phase 3.1 Comprehensive System Architecture Audit.

