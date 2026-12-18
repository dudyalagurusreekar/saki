# SAKI PHASE 3.1 — FRONTEND & BACKEND INTEGRATION AUDIT
**Author:** Saki Architecture & Core Engineering  
**Date:** November 12, 2026  
**Status:** Audit & Integration Baseline (Read-Only Analysis)  
**Scope:** Next.js 14 Frontend ↔ FastAPI Backend ↔ Godot Avatar Disconnect  

---

## 1. Executive Summary

This document performs an exhaustive audit of the integration interface between Saki's Next.js 14 frontend ([frontend/](file:///c:/Users/gurus/work/saki/frontend)), the FastAPI backend ([backend/](file:///c:/Users/gurus/work/saki/backend)), and the standalone Godot 4.3 runtime.

### Critical Audit Findings
1. **Streaming vs. REST Pipeline Split:**  
   The primary web chat interaction in [frontend/src/components/ChatWindow.tsx](file:///c:/Users/gurus/work/saki/frontend/src/components/ChatWindow.tsx#L403) invokes `streamChat()` ([frontend/src/lib/api.ts](file:///c:/Users/gurus/work/saki/frontend/src/lib/api.ts#L278)), which hits `/api/chat/stream`. This endpoint runs an isolated pipeline `_execute_chat_pipeline()` ([backend/routes/chat.py](file:///c:/Users/gurus/work/saki/backend/routes/chat.py#L806)) that **omits the call to `behavior_planner.plan_behavior()`**. As a result, when chatting via the web UI, the 3D Godot avatar receives zero behavior updates.
2. **Avatar Viewport Disconnect (Energy Sphere vs. 3D Humanoid):**  
   The web frontend features `SakiCore` ([frontend/src/components/core/SakiCore.tsx](file:///c:/Users/gurus/work/saki/frontend/src/components/core/SakiCore.tsx)), an abstract 2D Canvas/WebGL glowing energy orb visualizer. The restored Pixar-stylized 3D humanoid avatar does **not** render inside the browser. It runs exclusively inside a standalone desktop Godot window (`res://scenes/saki_v2_conversational_runtime.tscn`).
3. **TTS Playback Delay (Non-Pipelined Audio):**  
   When voice output is enabled in the web UI, `ChatWindow.tsx` waits for the complete LLM text stream to finish before calling `fetchSpeechAudio()` ([frontend/src/lib/api.ts](file:///c:/Users/gurus/work/saki/frontend/src/lib/api.ts#L639)). Synthesizing the entire paragraph at once imposes an unnatural 4-7 second silence before any speech is heard.
4. **Memory Transparency UI Gap:**  
   `MemoryModal.tsx` in the frontend binds strictly to `GET /api/memory` (the legacy JSON endpoint). It exposes none of the Phase 2.4 transparency capabilities: confidence scores, category filtering across the 10 domains, temporal decay visibility, user correction (`PUT`), or deletion (`DELETE`).

---

## 2. API Contract & Communication Topology

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant Browser as Next.js Web UI (Port 3000)
    participant Gateway as FastAPI Router (Port 8000)
    participant Pipeline as Chat Stream Pipeline
    participant Brain as UnifiedBrainEngine
    participant Planner as BehaviorPlanner
    participant Godot as Godot 4.3 Desktop Runtime

    Note over User, Browser: Text Turn Flow
    User->>Browser: Types message & submits
    Browser->>Gateway: POST /api/chat/stream (SSE)
    Gateway->>Pipeline: _execute_chat_pipeline(req)
    Pipeline-->>Browser: SSE event: state_change (THINKING)
    Pipeline-->>Browser: SSE event: token ("Hello! ")
    Pipeline-->>Browser: SSE event: token ("I am Saki.")
    Pipeline-->>Browser: SSE event: state_change (COMPLETED)
    Note over Pipeline, Planner: ⚠️ BehaviorPlanner is NEVER called here!
    
    Note over Godot, Gateway: Background Behavior Polling
    loop Every 100ms (10 Hz)
        Godot->>Gateway: GET /api/v1/saki/behavior/current
        Gateway->>Planner: get_current_command()
        Planner-->>Godot: { action: "LIB_idle", emotion: "neutral" }
        Note over Godot: Stays in idle because stream omitted planner!
    end

    Note over User, Browser: Voice Playback Latency
    Browser->>Gateway: POST /api/voice/speak { text: "Hello! I am Saki." }
    Gateway->>Gateway: Kokoro TTS synthesis (1.2s)
    Gateway-->>Browser: WAV Audio Binary
    Browser->>Browser: SakiVoicePlayer plays audio
```

---

## 3. Deep Dive: Frontend ↔ Backend Endpoints

### 3.1 Chat & Streaming (`/api/chat/stream`)
- **Protocol:** HTTP POST with `Accept: text/event-stream`.
- **Client Handler:** `streamChat()` in [frontend/src/lib/api.ts](file:///c:/Users/gurus/work/saki/frontend/src/lib/api.ts#L278).
- **Stream Event Types:**
  - `state_change`: Emits lifecycle changes (`LISTENING` → `THINKING` → `SEARCHING` → `SPEAKING` → `IDLE`). Handled via `onStateChange` callback to update UI status badges.
  - `token`: Contains incremental tokens in `chunk`. Appended directly to the active assistant message buffer in `ChatWindow.tsx`.
  - `error`: Emits structured error payloads.
- **Defects & Limitations:**
  - Does not emit behavior animation commands.
  - Does not emit audio chunks.
  - Does not emit viseme trajectory frames.

### 3.2 Voice Turn Endpoints (`/api/voice/*`)
- **Single Turn Endpoint:** `POST /api/voice/turn`
  - Accepts `VoiceTurnRequestSchema` containing Base64-encoded audio.
  - Handled by `voice_orchestrator.execute_voice_turn()` in [backend/services/voice_orchestrator.py](file:///c:/Users/gurus/work/saki/backend/services/voice_orchestrator.py).
  - STT: Faster-Whisper transcribes Base64 audio into user text.
  - Intelligence: Passes text to `UnifiedBrainEngine.execute_turn()`.
  - Behavior: `UnifiedBrainEngine` invokes `behavior_planner.plan_behavior()`.
  - TTS: Synthesizes Kokoro audio and returns `VoiceTurnResponseSchema` with Base64 audio.
  - **Verdict:** Highly coherent for single-shot voice turns, but completely decoupled from the web UI's real-time streaming text interface.
- **Ad-Hoc Speech Synthesis:** `POST /api/voice/speak`
  - Used by `ChatWindow.tsx` after text streaming finishes.
  - Synthesizes raw WAV. Returns no metadata, no visemes, and no animation cues.

### 3.3 Memory Endpoints (`/api/memory/*`)
- **Current Client Use:** `getMemory()` in `frontend/src/lib/api.ts` queries `GET /api/memory`.
- **Payload Shape:**
  ```json
  {
    "categorized": {
      "projects": [{"content": "...", "confidence": 0.9}],
      "preferences": [{"content": "...", "confidence": 0.85}],
      "decisions": [],
      "facts": [{"content": "...", "confidence": 0.95}],
      "progress": []
    }
  }
  ```
- **Unused Backend Endpoints (Phase 2.4):**
  - `GET /api/memory/items`: Supports pagination, status filtering (`ACTIVE`, `PENDING_REVIEW`, `DECAYED`), and sort by confidence/importance.
  - `GET /api/memory/inferred`: Surfaces unverified inferences for explicit user approval.
  - `POST /api/memory/search`: Vector + FTS5 semantic hybrid retrieval test endpoint.
  - `PUT /api/memory/items/{item_id}`: Allows direct user editing of stored facts.
  - `DELETE /api/memory/items/{item_id}`: Cascading deletion preserving audit compliance.
- **Frontend Impact:** The web UI treats memory as a read-only static list, failing to empower users with the transparency and control built in Phase 2.

---

## 4. The 3D Avatar Viewport & Runtime Discrepancy

### 4.1 Web Visualizer (`SakiCore`) vs. Godot Character
- The Next.js web application renders `SakiCore` ([frontend/src/components/core/SakiCore.tsx](file:///c:/Users/gurus/work/saki/frontend/src/components/core/SakiCore.tsx)).
  - Technologies: HTML5 Canvas, 2D/3D matrix transforms, particle systems.
  - Visual Theme: Futuristic holographic orb representing Saki's "core consciousness".
  - States: Changes color, rotation speed, and particle turbulence based on `SakiState`.
- The Godot 3D Character Runtime (`scenes/saki_v2_conversational_runtime.tscn`).
  - Technologies: Godot 4.3 Vulkan/Forward+ 3D engine.
  - Visuals: Restored Pixar/Disney stylized Indian girl with kurti, continuous face, and 135-bone deformation rig.
  - Execution: Native desktop process, completely outside the web browser.

### 4.2 Runtime Launch Workflow
When the user runs `python start_saki.py`:
1. Virtual environment is verified.
2. Node modules are verified.
3. FastAPI is launched on `localhost:8000`.
4. Next.js is launched on `localhost:3000`.
5. Browser opens to `http://localhost:3000`.
6. **Result:** The user sees the Chat UI and the `SakiCore` orb. **The 3D Godot avatar is NEVER launched!**

To run the 3D avatar, the user must independently execute `run_saki_3d.bat` or `run_saki_v2.bat` in a separate terminal.

---

## 5. Architectural Recommendations for Phase 3

### 5.1 Pipeline Unification (Phase 3.2)
Deprecate the duplicate `_execute_chat_pipeline()` in `backend/routes/chat.py`. Consolidate all turn logic into `UnifiedBrainEngine`:
```
UnifiedBrainEngine.execute_turn_stream(req: ChatRequest) -> Generator[SakiEvent]
```
Ensure that `behavior_planner.plan_behavior()` is executed during pipeline setup and its resulting `SakiBehaviorCommand` is yielded as an SSE event `behavior_command`.

### 5.2 Sentence-Chunked Streaming Speech (Phase 3.3)
Invert the voice synthesis flow:
- As LLM tokens arrive, buffer until sentence punctuation (`.`, `!`, `?`, `\n`).
- Synthesize sentence 1 audio immediately via Kokoro in background worker.
- Yield audio chunk SSE / WebSocket event to frontend.
- Reduces time-to-first-audio-byte from ~5000ms to <800ms.

### 5.3 Avatar Communication Upgrade (Phase 3.4)
- Upgrade Godot runtime communication from 10Hz HTTP polling to a persistent WebSocket client (`ws://localhost:8000/api/v1/saki/avatar/stream`).
- Broadcast synchronized packets: `{ audio_chunk, viseme_frames, gesture_action, facial_emotion }`.

### 5.4 Dual-Experience Coexistence (Phase 3.5)
Support two companion modalities without breaking either:
- **Modality A (Web Companion):** Browser window showing Chat + `SakiCore` orb for lightweight or headless usage.
- **Modality B (Full Desktop Companion):** `start_saki.py --desktop` simultaneously launches FastAPI, Next.js, and the native Godot 3D window, seamlessly synchronized over WebSockets.

---

## 6. Verification Status & Baseline Invariants

- [x] Pre-Phase-3.1 Backup Verified: `BACKUP_PRE_PHASE3_1_INTEGRATION_AUDIT_20261112_233926`
- [x] Memory SHA-256 Verified: `AE8220A32785DE3200090AAD33F3F94FED15A3E65CAD1B498D415F6BDC908799`
- [x] Avatar Rig, Mesh, Textures & Blend Files Unmodified.
- [x] No code modifications applied during audit.

