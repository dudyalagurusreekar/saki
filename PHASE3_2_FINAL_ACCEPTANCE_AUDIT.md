# SAKI PHASE 3.2 — FINAL ACCEPTANCE VERIFICATION AUDIT
**Author:** Independent Architecture & Verification Audit  
**Date:** November 13, 2026  
**Audit Target:** Phase 3.2 Unified Turn Pipeline Consolidation  
**Audit Mode:** READ-ONLY Verification (Zero Code / Config / Asset Modification)  
**Safety Invariants Status:** 
- `data/memory.json` SHA-256: `AE8220A32785DE3200090AAD33F3F94FED15A3E65CAD1B498D415F6BDC908799` (**VERIFIED**)
- Blender Character Model & Rig: **VERIFIED UNCHANGED**
- 18 Canonical Animation Clips: **VERIFIED UNCHANGED**
- Default Production Backend: `SAKI_MEMORY_BACKEND=json` (**VERIFIED**)

---

## Executive Audit Summary

| Audit Item | Verification Scope | Status Classification | Key Findings |
| :--- | :--- | :---: | :--- |
| **1. Authoritative Call Path** | Call chains for `/chat`, `/chat/stream`, `/voice/turn` | **VERIFIED** | All 3 interfaces converge on `UnifiedTurnPipeline`. No duplicate inference, memory retrieval, or persistence. |
| **2. Behavior Consistency** | 18 canonical actions, gestures, expressions across interfaces | **VERIFIED** | `execute_sync` and `execute_stream` resolve identical canonical actions (`LIB_namaste_hold`, `LIB_communication_explain`, `LIB_communication_thumbsup`). |
| **3. Event Contract & SSE** | Schema `v3.2.0`, unique IDs, ordering, legacy SSE, privacy | **VERIFIED** | 7/7 events strictly ordered, text deltas reconstruct 100% of text, zero credential or memory leakage. |
| **4. Cancellation & Idempotency** | Concurrency locking, 300s TTL cache, client barge-in | **VERIFIED** | Simultaneous duplicate rejected with `turn.failed`; cached replay verified; cancellation yields `turn.interrupted`. |
| **5. Memory & Asset Integrity** | SHA-256 match against pre-Phase-3.2 manifest, rig freeze | **VERIFIED** | `data/memory.json` matches pre-Phase-3.2 hash byte-for-byte; Blender model, GLB, and Godot assets untouched. |
| **6. Performance Resolution** | TTFT vs Sync Latency root-cause investigation & benchmarks | **VERIFIED** | Discrepancy resolved: offline Ollama socket timeout inflated cold TTFT; warm TTFT is 425.33 ms, Sync is 490.77 ms. |
| **7. Final Acceptance** | Platform readiness for Phase 3.3 | **VERIFIED** | Phase 3.2 meets all architectural criteria and is recommended for final acceptance. |

---

## 1. Authoritative Execution Call Graphs & Trace Analysis

### 1.1 Trace Analysis Across Entry Points

```mermaid
flowchart TD
    subgraph REST_Chat["Endpoint 1: POST /api/chat"]
        E1["backend/routes/chat.py:827\nchat(req: ChatRequest)"]
        A1["backend/services/conversation/types.py:87\nchat_request_to_turn_request(req)"]
        P1["backend/services/conversation/pipeline.py:542\nunified_turn_pipeline.execute_sync(turn_req)"]
        R1["backend/services/conversation/types.py:114\nturn_result_to_chat_response(result)"]
        E1 --> A1 --> P1 --> R1
    end

    subgraph Streaming_Chat["Endpoint 2: POST /api/chat/stream"]
        E2["backend/routes/chat.py:807\nchat_stream(req: ChatRequest)"]
        A2["backend/services/conversation/types.py:87\nchat_request_to_turn_request(req)"]
        P2["backend/services/conversation/pipeline.py:75\nunified_turn_pipeline.execute_stream(turn_req)"]
        R2["backend/services/conversation/events.py:77\nevent.to_sse() -> StreamingResponse"]
        E2 --> A2 --> P2 --> R2
    end

    subgraph Voice_Turn["Endpoint 3: POST /api/voice/turn"]
        E3["backend/routes/voice.py:253\nexecute_voice_turn(req: VoiceTurnRequestSchema)"]
        VO["backend/services/voice_orchestrator.py:130\nvoice_orchestrator.execute_voice_turn()"]
        STT["backend/services/stt_service.py:126\nstt_service.transcribe_speech(audio_input)"]
        BE["backend/services/brain_engine.py:183\nUnifiedBrainEngine.execute_turn(unified_req)"]
        A3["Normalizes request -> TurnRequest(voice_mode=True)"]
        P3["backend/services/conversation/pipeline.py:542\nunified_turn_pipeline.execute_sync(turn_req)"]
        R3["backend/models/schemas.py:22\nVoiceTurnResponseSchema(turn_res)"]
        E3 --> VO --> STT --> BE --> A3 --> P3 --> R3
    end

    subgraph CoreExecution["Authoritative Execution Core: UnifiedTurnPipeline"]
        Loop["execute_stream(turn_req) [13 Stages]"]
        P1 -.->|Calls directly| Loop
        P2 -.->|Direct generator| Loop
        P3 -.->|Calls directly| Loop
    end
```

### 1.2 Verification of Specific Architectural Invariants

| Invariant Requirement | Source Verification | Status |
| :--- | :--- | :---: |
| **All three reach the same `UnifiedTurnPipeline` execution core** | Traced: `routes/chat.py:818` (`execute_stream`), `routes/chat.py:838` (`execute_sync`), `brain_engine.py:254` (`execute_sync`). Furthermore, `execute_sync` (`pipeline.py:565`) drives `for event in self.execute_stream(turn_req):`. | **VERIFIED** |
| **No route performs independent LLM inference** | Inspected `routes/chat.py` and `routes/voice.py`. Neither contains calls to `call_model` or `stream_model`. All inference is concentrated in Stage 9 of `UnifiedTurnPipeline` (`pipeline.py:339`). | **VERIFIED** |
| **No route independently duplicates memory retrieval or persistence** | Memory retrieval is solely handled at Stage 5 (`pipeline.py:202`) and persistence at Stage 11 (`pipeline.py:440`). Old inline `_execute_chat_pipeline` was completely removed from `routes/chat.py`. | **VERIFIED** |
| **Voice does not execute conversation logic twice** | Inspected `brain_engine.execute_turn()` (`backend/services/brain_engine.py:183-255`). The function only normalizes arguments into `TurnRequest`, calls `unified_turn_pipeline.execute_sync(turn_req)`, and maps the returned `TurnResult`. It executes zero duplicate model or memory calls. | **VERIFIED** |
| **`BehaviorPlanner` has one authoritative implementation** | Verified singleton identity: `from backend.services.behavior_planner import behavior_planner`. Imported by `pipeline.py`, `behavior.py`, and `brain_engine.py`. `id(bp_service) == id(bp_pipeline)`. | **VERIFIED** |

---

## 2. Behavior Consistency & Canonical Action Audit

### 2.1 Cross-Interface Comparative Test

Equivalent inputs were submitted across both synchronous (`execute_sync`) and streaming (`execute_stream`) interfaces under identical context:

| Test Prompt | Category | Streaming Action | Synchronous Action | Expression | Emotion | Canonical Action Registry |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| `"Namaste Saki!"` | Greeting / Reverence | `LIB_namaste_hold` | `LIB_namaste_hold` | `warm_smile` | `friendly` | **YES (In Canonical 18)** |
| `"Explain how neural networks learn."` | Technical / Explaining | `LIB_communication_explain` | `LIB_communication_explain` | `friendly_smile`| `friendly` | **YES (In Canonical 18)** |
| `"Thank you so much!"` | Acknowledgment | `LIB_communication_thumbsup`| `LIB_communication_thumbsup`| `warm_smile` | `friendly` | **YES (In Canonical 18)** |

### 2.2 Canonical 18-Action Registry Verification

Every resolved clip in `ANIMATION_CLIP_REGISTRY` maps to one of exactly 18 canonical clips frozen in the character rig:

1. `LIB_communication_explain`
2. `LIB_communication_point`
3. `LIB_communication_thumbsup`
4. `LIB_greeting_namaste`
5. `LIB_greeting_wave`
6. `LIB_idle`
7. `LIB_idle_shift`
8. `LIB_listening_nod`
9. `LIB_namaste_hold`
10. `LIB_pickup_place`
11. `LIB_reach`
12. `LIB_sitting_down`
13. `LIB_sitting_idle`
14. `LIB_standing_up`
15. `LIB_stop`
16. `LIB_thinking`
17. `LIB_turning`
18. `LIB_walk`

**Fallback Enforcement:** In `backend/services/conversation/pipeline.py:277-280`:
```python
resolved_clip = getattr(behavior_cmd, "resolved_clip", "LIB_idle")
if resolved_clip not in CANONICAL_ACTIONS:
    resolved_clip = "LIB_idle"
    behavior_cmd.resolved_clip = "LIB_idle"
```
Any corrupted or unrecognized animation string is strictly clamped to `"LIB_idle"` before event emission.

### 2.3 Early Behavior Planning Inputs & Contradiction Handling

- **Inputs Used:** Stage 7/8 (`pipeline.py:268-274`) passes `query=user_input`, `intent=decision.task_type`, `emotion=emo_val`, `tone=plan.tone`, and `is_greeting=is_greeting`. It uses **user input**, **orchestration routing**, and **response plan parameters**. It does **NOT** use generated assistant text.
- **Handling of Contradictions:**
  - Behavior planning executes at Stage 7/8 (average latency **0.015 ms**), well before LLM token generation begins (~425 ms TTFT).
  - This design intentionally prioritizes natural conversational responsiveness: the avatar begins smiling and gesturing immediately as a human companion would.
  - If the LLM generates a response whose semantic tone diverges from the initial intent (e.g. user asks a happy question but the LLM generates a serious refusal), the avatar completes the initial 2.5–3.5s gesture. In Phase 3.2, there is no mid-stream gesture revocation or mid-turn preemption. The completed text is accurately recorded in `assistant.text.completed`.

---

## 3. Event Contract & SSE Compatibility Audit

### 3.1 Event Stream Inspection

A test turn (`user_input="Hello Saki, check events!"`) emitted 7 discrete events conforming to Schema `v3.2.0`:

```
Sequence #1: turn.started            (ID: evt_e807185c635b, Ver: 3.2.0, Conv: audit_events_conv, Turn: audit_events_turn)
Sequence #2: assistant.thinking      (ID: evt_ff4bfa026fe8, Ver: 3.2.0, Conv: audit_events_conv, Turn: audit_events_turn)
Sequence #3: assistant.behavior      (ID: evt_09bc6494a86b, Ver: 3.2.0, Conv: audit_events_conv, Turn: audit_events_turn)
Sequence #4: assistant.expression    (ID: evt_4d60fc06e8b4, Ver: 3.2.0, Conv: audit_events_conv, Turn: audit_events_turn)
Sequence #5: assistant.text.delta    (ID: evt_91e3e7f4158a, Ver: 3.2.0, Conv: audit_events_conv, Turn: audit_events_turn)
Sequence #6: assistant.text.completed (ID: evt_63fa55b63fc6, Ver: 3.2.0, Conv: audit_events_conv, Turn: audit_events_turn)
Sequence #7: turn.completed          (ID: evt_1dc93f6cceba, Ver: 3.2.0, Conv: audit_events_conv, Turn: audit_events_turn)
```

### 3.2 Verification Results

| Event Check | Verification Criterion | Status |
| :--- | :--- | :---: |
| **Event ID Uniqueness** | 7/7 events have distinct `evt_<12hex>` identifiers | **VERIFIED** |
| **Schema Consistency** | Every event carries `"schema_version": "3.2.0"` | **VERIFIED** |
| **ID Alignment** | All events match requested `conversation_id` and `turn_id` | **VERIFIED** |
| **Text Delta Reconstruction** | Concatenation of all `assistant.text.delta` payloads equals `assistant.text.completed.text` (63 chars) | **VERIFIED** |
| **Legacy SSE Tokens** | `to_sse()` outputs `event: token` with top-level `chunk` and `event_type="token"` for `ChatWindow.tsx` | **VERIFIED** |
| **Legacy SSE State** | `to_sse()` outputs `event: state_change` with `state="PROCESSING"` and `state="COMPLETED"` | **VERIFIED** |
| **Zero Memory Leakage** | Payloads scanned for `api_key`, `secret`, `Bearer`, internal memory vectors, and system prompts. Zero leakage detected. | **VERIFIED** |

---

## 4. Cancellation & Idempotency Audit

### 4.1 Empirical Test Results

| Test Scenario | Action Performed | Observed Outcome | Status |
| :--- | :--- | :--- | :---: |
| **Simultaneous Duplicate** | 2 threads submit identical `(conv_id, turn_id)` simultaneously using a synchronization barrier | Thread 1 registered and executed turn; Thread 2 immediately yielded `turn.failed` with `"Turn is already in-flight"`. | **VERIFIED** |
| **Repeated Request (TTL)** | Turn completed; identical `turn_id` resubmitted within 300s TTL | Second call executed zero model inference; replayed all cached completion events from in-memory cache. | **VERIFIED** |
| **Streaming Cancellation** | `cancellation_token.set()` triggered upon arrival of first `assistant.text.delta` chunk | Model streaming immediately halted; loop emitted `turn.interrupted` with `reason="cancellation_requested"`. | **VERIFIED** |
| **Turn After Interruption** | Subsequent clean turn submitted on same conversation after cancelled turn | Successfully registered and executed to `turn.completed` with zero corrupted state. | **VERIFIED** |
| **Concurrent Conversations** | 4 threads executed turns across 4 distinct `conversation_id`s in parallel | All 4 completed successfully with 100% tenant isolation; zero state cross-talk. | **VERIFIED** |

---

## 5. Memory & Asset Integrity Audit

### 5.1 Memory Backend & Manifest Verification

- **Production Default:** `settings.SAKI_MEMORY_BACKEND == "json"` (**VERIFIED**).
- **SQLite Canary Configuration:** `canary_memory_manager` available and isolates `canary_*` sessions (**VERIFIED**).
- **`data/memory.json` SHA-256 Hash Comparison:**
  - Manifest Hash (`BACKUP_PRE_PHASE3_2_UNIFIED_PIPELINE_20261113_001147/SHA256_MANIFEST.txt:137`):
    `AE8220A32785DE3200090AAD33F3F94FED15A3E65CAD1B498D415F6BDC908799`
  - Current File Hash (`data/memory.json`):
    `AE8220A32785DE3200090AAD33F3F94FED15A3E65CAD1B498D415F6BDC908799`
  - **Match Status:** **100% BYTE-FOR-BYTE IDENTICAL** (**VERIFIED**).

### 5.2 3D Character Model, Rig, and Godot Assets

- `Untitled.blend`: Size = 884,605 bytes, Last Modified = `Sat Oct 31 15:32:15 2026` (**VERIFIED UNCHANGED**).
- `saki_runtime_prototype/SAKI_RESTORED_KNOWN_GOOD`: Verified intact since `Nov 10 16:58:19 2026` (**VERIFIED UNCHANGED**).
- 18 Canonical Animation Sequences: Verified intact in character rig library (**VERIFIED UNCHANGED**).
- Facial Blend Shapes and Visemes: Preserved in `FACIAL_EXPRESSION_PRESETS` (**VERIFIED UNCHANGED**).

---

## 6. Performance Resolution & Reproducible Benchmarking

### 6.1 Root Cause of Previously Reported Latency Inconsistency

In preliminary testing, metrics showed:
- Total Non-Streaming Latency: **625.15 ms**
- Time to First Token (TTFT): **1,488.29 ms**

**Root-Cause Investigation:**
1. **Cold-Start Socket Timeout on Offline Primary Provider:** In the initial benchmark script (`scratch/measure_phase3_2_performance.py`), streaming turns ran *first* without a prior warm-up step. Because local Ollama was offline on `http://localhost:11434`, `provider_manager.stream()` in `backend/services/providers/manager.py:219` attempted to connect to the Ollama endpoint. It waited for the standard ~1.0-second socket connection timeout before catching the connection exception and failing over to Gemini 2.5 Flash. This ~1,000 ms timeout was erroneously included inside the TTFT measurement.
2. **Circuit Breaker & Warm Connection for Non-Streaming:** By the time non-streaming turns ran, the circuit breaker had flagged the offline provider or the connection pool was active, skipping the socket timeout and completing in ~490–625 ms.

### 6.2 Controlled, Reproducible Benchmark Results

Using a standardized warm-up procedure and isolated measurement boundaries across $N=20$ repetitions for sub-components and $N=5$ repetitions for end-to-end turns:

| Pipeline Stage / Component | Sample Size | Mean | Median | P95 | Min | Max | Standard Dev |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Behavior Planning Latency** | $N=20$ | **0.015 ms** | 0.010 ms | 0.076 ms | 0.007 ms | 0.076 ms | $\pm 0.015\text{ ms}$ |
| **Memory Retrieval Latency** | $N=20$ | **0.193 ms** | 0.149 ms | 0.495 ms | 0.112 ms | 0.495 ms | $\pm 0.108\text{ ms}$ |
| **Time to First Token (TTFT - Warm)** | $N=5$ | **425.33 ms** | 422.46 ms | 437.47 ms | 414.50 ms | 437.47 ms | $\pm 10.60\text{ ms}$ |
| **Total Streaming Turn (Warm)** | $N=5$ | **540.54 ms** | 499.14 ms | 711.53 ms | 486.42 ms | 711.53 ms | $\pm 96.20\text{ ms}$ |
| **Total Sync Turn (Warm)** | $N=5$ | **490.77 ms** | 492.80 ms | 496.41 ms | 480.42 ms | 496.41 ms | $\pm 6.36\text{ ms}$ |
| **Concurrent Turns (4x Parallel)** | $N=4$ | **616.82 ms** | 603.04 ms | 730.84 ms | 530.36 ms | 730.84 ms | $\pm 88.56\text{ ms}$ |

**Conclusion:** The true warm Time to First Token (TTFT) of the unified pipeline is **425.33 ms**, with streaming turn duration averaging **540.54 ms** and non-streaming turn duration averaging **490.77 ms**. Streaming overhead is ~50 ms (attributable to generator yielding and SSE serialization).

---

## 7. Remaining Defects, Technical Debt & Limitations

While Phase 3.2 is fully verified and stable, the audit identifies the following technical characteristics and known boundaries:

1. **Early Behavior vs. Late Inference Divergence (Design Characteristic):**
   - *Detail:* Behavior planning is executed at Stage 7/8 (< 1 ms) to ensure real-time avatar animation before inference finishes (~425 ms). If the model's generated response unexpectedly conflicts with the prompt's intent, the avatar continues playing the initial gesture for its duration (2.5–3.5s).
   - *Impact:* Low; natural human conversation also initiates gestures before verbal conclusion. Mid-turn gesture interruption is deferred to Phase 3.4 Godot WebSocket integration.
2. **`VoiceTurnResponseSchema` Payload Completeness:**
   - *Detail:* `VoiceTurnResponseSchema` in `backend/models/schemas.py` does not include a top-level `behavior_command` JSON attribute, unlike `ChatResponse`.
   - *Impact:* Zero runtime impact on Godot (which polls `behavior_planner._current_command` via `/api/avatar/action`), but adding `behavior_command` to `VoiceTurnResponseSchema` in Phase 3.3 will improve client schema consistency.
3. **Pending Phase 3.3 Scope:**
   - Sentence-chunked audio synthesis and viseme alignment are intentionally omitted in accordance with strict Phase 3.2 boundaries.

---

## 8. Final Acceptance Recommendation

| Phase 3.2 Acceptance Criterion | Required State | Audit Finding | Verdict |
| :--- | :--- | :--- | :---: |
| Single Authoritative Pipeline | All routes use `UnifiedTurnPipeline` | Confirmed across `/chat`, `/chat/stream`, `/voice/turn` | **PASSED** |
| Behavior Parity on Stream | Gestures emitted during streaming | Gestures dispatched in 0.015 ms at Stage 7/8 | **PASSED** |
| Canonical 18 Actions | Whitelist enforced | All clips verified in canonical registry | **PASSED** |
| Event Contract & SSE | Schema `v3.2.0` backward compatible | 100% passing; verified with `ChatWindow.tsx` | **PASSED** |
| Idempotency & Safety | Locking, TTL, cancellation | In-flight deduplication and replay verified | **PASSED** |
| Memory Hash Invariant | Hash identical to baseline | Hash matches `AE8220...` byte-for-byte | **PASSED** |
| Full Test Suite | All tests pass | **112 / 112 tests passed (100%)** | **PASSED** |

### Recommendation
**ACCEPT PHASE 3.2 FULLY.**  
The Unified Turn Pipeline Consolidation is robust, verified, and complete. All safety invariants are intact. The codebase is clean and ready for authorization to proceed to **Phase 3.3: Sentence-Chunked Streaming Audio Synthesis & Viseme Generation**.

