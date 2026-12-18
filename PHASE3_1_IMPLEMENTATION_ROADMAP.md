# SAKI PHASE 3.1 — IMPLEMENTATION ROADMAP & RISK MATRIX
**Author:** Saki Architecture & Core Engineering  
**Date:** November 12, 2026  
**Status:** Implementation Roadmap (Actionable Engineering Plan)  
**Safety Status:** Avatar Frozen | Memory Invariants Guaranteed | Phased Rollout  

---

## 1. Executive Summary & Phased Strategy

Following the comprehensive architecture audit of Phase 3.1, this roadmap defines the actionable, sequenced engineering plan to unify Saki into a single cohesive AI companion.

The implementation is broken down into 4 discrete, verifiable sub-phases (Phases 3.2 through 3.5). Each phase introduces zero breaking changes to existing capabilities, maintains complete test coverage, and respects all memory and character asset baselines.

```mermaid
gantt
    title Saki Phase 3 Implementation Roadmap
    dateFormat  YYYY-MM-DD
    section Phase 3.1
    Architecture & Integration Audit    :done, 2026-11-12, 1d
    section Phase 3.2
    Unified Turn Pipeline Consolidation :active, 2026-11-13, 3d
    section Phase 3.3
    Sentence-Chunked Streaming Voice    :2026-11-16, 3d
    section Phase 3.4
    Viseme Alignment & WebSocket Bridge :2026-11-19, 4d
    section Phase 3.5
    Companion UX & Memory Transparency  :2026-11-23, 3d
```

---

## 2. Phase-by-Phase Implementation Plan

### Phase 3.2: Unified Turn Pipeline Consolidation
**Objective:** Eliminate code duplication and bridge the critical gap where streaming web chat fails to plan 3D avatar behaviors.

- **Milestone 3.2.1: UnifiedTurnPipeline Core**
  - Refactor `UnifiedBrainEngine` to introduce `execute_turn_stream(req: ChatRequest)`.
  - Reconcile the duplicate logic in `backend/routes/chat.py` (`_execute_chat_pipeline`) and `backend/services/brain_engine.py` into a single shared execution kernel.
- **Milestone 3.2.2: Universal Behavior Planning**
  - Integrate `behavior_planner.plan_behavior()` into the start of the streaming turn pipeline.
  - Emit `behavior_command` as an authoritative SSE event on `/api/chat/stream`.
  - Ensure the current behavior queue (`GET /api/v1/saki/behavior/current`) immediately reflects streaming turns.
- **Milestone 3.2.3: Verification & Invariant Audit**
  - Run all 74 existing tests across Phase 1, 2.1 - 2.6.
  - Verify `data/memory.json` hash remains intact.

### Phase 3.3: Sentence-Chunked Streaming Voice Synthesis
**Objective:** Reduce speech output latency from 5.3 seconds to under 1.1 seconds by streaming audio incrementally as sentences complete.

- **Milestone 3.3.1: Sentence Stream Splitter**
  - Implement an asynchronous token buffer in the streaming generator that splits tokens at natural punctuation boundaries (`.`, `!`, `?`, `\n`).
- **Milestone 3.3.2: Asynchronous Kokoro Synthesis Worker**
  - Dispatch completed sentences to a worker pool running Kokoro-82M ONNX in parallel with ongoing LLM token generation.
- **Milestone 3.3.3: Incremental Audio Streaming**
  - Broadcast synthesized audio chunks via SSE (`event: audio_chunk`) or WebSocket.
  - Enhance `SakiVoicePlayer` in the web frontend to play audio chunks sequentially via an in-memory queue.
- **Milestone 3.3.4: Barge-In Safety**
  - Verify that `InterruptionController` immediately clears both the pending sentence queue and the frontend audio buffer upon speech onset.

### Phase 3.4: Viseme Alignment & Godot WebSocket Avatar Bridge
**Objective:** Connect Saki's canonical lip-sync engine and replace 10 Hz HTTP polling with a real-time push connection.

- **Milestone 3.4.1: Integrate `saki_lipsync_engine.py`**
  - Connect Kokoro phoneme outputs to `saki_lipsync_engine.PhonemeToVisemeMapper`.
  - Compute 60 FPS viseme trajectories across Saki's 10 canonical visemes (`Viseme_AA` to `Viseme_TH`).
- **Milestone 3.4.2: WebSocket Avatar Bridge**
  - Implement `ws://localhost:8000/api/v1/saki/avatar/stream`.
  - Implement a GDScript WebSocket client in Godot (`saki_v2_conversational_runtime.gd`) to receive synchronized audio, visemes, gestures, and expressions.
- **Milestone 3.4.3: Synchronized Playback in Godot**
  - Drive Godot's `FaceController` blend shapes directly from the viseme trajectory stream.
  - Eliminate 10 Hz polling timer.

### Phase 3.5: Desktop Companion UX & Memory Transparency
**Objective:** Deliver an integrated companion experience and surface full SQLite memory control in the web UI.

- **Milestone 3.5.1: Unified Master Launcher**
  - Update `start_saki.py` with an optional `--companion` / `--desktop` flag that automatically launches FastAPI, Next.js, and the native Godot 3D window.
- **Milestone 3.5.2: Memory Transparency UI Upgrade**
  - Upgrade `frontend/src/components/MemoryModal.tsx`:
    - Display SQLite items from `/api/memory/items` alongside legacy categories.
    - Surface confidence scores, importance ratings, and temporal decay status.
    - Provide UI actions for user fact correction (`PUT`) and cascading deletion (`DELETE`).
- **Milestone 3.5.3: End-to-End System Validation**
  - Comprehensive multi-turn evaluation of typed chat, voice turns, avatar gesturing, lip-sync accuracy, and memory retention.

---

## 3. Technical Risk Matrix & Mitigation Strategies

| Risk Description | Probability | Impact | Mitigation Strategy |
|---|---|---|---|
| **R1: Audio & Viseme Desynchronization**<br>Audio plays faster or slower than viseme animation in Godot. | Medium | High | Viseme frames will carry relative timestamps (`time_ms`). Godot will synchronize viseme frames against the active `AudioStreamPlayer.get_playback_position()`. |
| **R2: Token Generation Outpaces / Underpaces TTS**<br>Ollama generates tokens faster than Kokoro can synthesize sentences, or vice versa. | Low | Medium | Kokoro RTF is ~0.08 on CPU (~200ms per sentence). A 15-word sentence takes ~2.5s to speak, leaving ample headroom (>2s) for Kokoro to finish subsequent sentences. |
| **R3: Barge-In Queue Leakage**<br>User interrupts Saki, but queued sentence audio continues playing. | Medium | High | The cancellation token in `InterruptionController` atomically clears both the server-side synthesis queue and dispatches an immediate `ABORT_PLAYBACK` frame to clients. |
| **R4: Avatar Asset Degradation**<br>Modifying runtime scripts inadvertently alters character appearance. | Low | Critical | **Hard Rule:** Zero modifications to `Untitled.blend`, `saki_v2_base.blend`, skeleton bones, kurti weights, or materials. Only GDScript network/controller code is touched. |
| **R5: Memory Corruption / Hash Drift**<br>Pipeline refactoring writes to `data/memory.json`. | Low | Critical | `SAKI_MEMORY_BACKEND=json` hash verification (`AE8220...`) is enforced as a mandatory test precondition and git hook. |

---

## 4. Phase Acceptance Criteria & Gatekeeper Checklist

```mermaid
flowchart LR
    P31["Phase 3.1 Audit\n(APPROVED)"] --> P32["Phase 3.2 Unified Pipeline\n(Behavior on Stream)"]
    P32 --> P33["Phase 3.3 Streaming Speech\n(TTFB < 1.1s)"]
    P33 --> P34["Phase 3.4 Lip-Sync & WS\n(60 FPS Visemes)"]
    P34 --> P35["Phase 3.5 Full Companion\n(Unified Launch + UI)"]
```

### Gatekeeper Checklist:
1. **Pre-Phase Verification:**
   - Pre-Phase-3.1 backup verified: `BACKUP_PRE_PHASE3_1_INTEGRATION_AUDIT_20261112_233926`.
   - `data/memory.json` SHA-256 confirmed: `AE8220A32785DE3200090AAD33F3F94FED15A3E65CAD1B498D415F6BDC908799`.
2. **Phase 3.2 Acceptance:**
   - Web chat `/api/chat/stream` triggers `behavior_planner` and updates avatar command queue.
   - All 74 automated tests pass without modification.
3. **Phase 3.3 Acceptance:**
   - Sentence-chunked audio starts playing within $\le 1,200\text{ms}$ of turn completion.
   - Barge-in halts speech in $<30\text{ms}$.
4. **Phase 3.4 Acceptance:**
   - 10 canonical visemes animate synchronously with Kokoro speech in Godot.
   - 10 Hz HTTP polling removed; WebSocket bridge operating at $<5\text{ms}$ dispatch latency.
5. **Phase 3.5 Acceptance:**
   - Single command launches full companion ecosystem.
   - Memory modal displays complete SQLite transparency data and allows corrections.

---

## 5. Summary of Phase 3.1 Deliverables

| Deliverable Name | File Path | Status |
|---|---|---|
| **System Architecture Audit** | [PHASE3_1_SYSTEM_ARCHITECTURE_AUDIT.md](file:///c:/Users/gurus/work/saki/PHASE3_1_SYSTEM_ARCHITECTURE_AUDIT.md) | Verified Complete |
| **Frontend/Backend Audit** | [FRONTEND_BACKEND_INTEGRATION_AUDIT.md](file:///c:/Users/gurus/work/saki/FRONTEND_BACKEND_INTEGRATION_AUDIT.md) | Verified Complete |
| **Voice Pipeline Audit** | [VOICE_PIPELINE_AUDIT.md](file:///c:/Users/gurus/work/saki/VOICE_PIPELINE_AUDIT.md) | Verified Complete |
| **Avatar Runtime Audit** | [AVATAR_RUNTIME_INTEGRATION_AUDIT.md](file:///c:/Users/gurus/work/saki/AVATAR_RUNTIME_INTEGRATION_AUDIT.md) | Verified Complete |
| **Unified Conversation Architecture** | [UNIFIED_CONVERSATION_ARCHITECTURE.md](file:///c:/Users/gurus/work/saki/UNIFIED_CONVERSATION_ARCHITECTURE.md) | Verified Complete |
| **Implementation Roadmap** | [PHASE3_1_IMPLEMENTATION_ROADMAP.md](file:///c:/Users/gurus/work/saki/PHASE3_1_IMPLEMENTATION_ROADMAP.md) | Verified Complete |

This concludes the Saki Phase 3.1 Comprehensive Architecture Audit and Implementation Roadmap.

