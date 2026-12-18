# SAKI V2 — POST-SURGERY RUNTIME REGRESSION REPORT

**Date:** November 8, 2026  
**Backend Framework:** FastAPI / Uvicorn  
**AI Runtime Engine:** Local Phi-3 conversational model & Behavior Planner (`backend/services/behavior_planner.py`)  
**Target Avatar Runtime:** Godot Engine 4.7.2 Forward+  
**Regression Status:** **ALL SYSTEMS OPERATIONAL (PASS)**  

---

## 1. Runtime Regression Matrix

| Runtime Subsystem | Test Endpoint / Mechanism | Expected Behavior | Observed Result | Status |
|---|---|---|---|---|
| **FastAPI Connectivity** | `GET /` | Returns service health status and version | `{"status":"running","service":"Saki AI","version":"1.0"}` (HTTP 200) | **PASS** |
| **Behavior State Query** | `GET /api/v1/saki/behavior/current` | Returns active avatar state and resolved animation clip | `State: IDLE, Clip: LIB_idle` (HTTP 200) | **PASS** |
| **Semantic Behavior Selection** | `POST /api/v1/saki/behavior/trigger` | Triggers context-aware gesture and facial blendshape targets | `Clip: LIB_namaste_hold`, Blendshapes: `{'Smile': 0.45, 'BrowUp': 0.1}` (HTTP 200) | **PASS** |
| **Voice Service Status** | `GET /api/voice/status` | Reports speech synthesis readiness | `Is Speaking: False, Engine: Kokoro/Ready` (HTTP 200) | **PASS** |
| **Interruption Detection** | `GET /api/voice/interruption/status` | Reports whether speech interruption is enabled | `Interruption Enabled: True` (HTTP 200) | **PASS** |
| **Voice Interruption Trigger** | `POST /api/voice/interrupt` | Immediately halts speech synthesis upon user voice activity | `Status: INTERRUPTED`, Latency: `0.024 ms` (HTTP 200) | **PASS** |
| **Behavior Planner Unit Suite** | `unittest backend.tests.test_behavior_planner` | 9 automated behavioral planning tests | `Ran 9 tests in 0.000s, OK` (9/9 passed) | **PASS** |

---

## 2. Behavioral Intelligence & Non-Repetition

The Behavior Planner enforces realistic conversational heuristics:
1. **Greeting Logic:** Phrases such as *"Hello Saki"* or *"Namaste"* resolve contextually to `LIB_greeting_namaste` with gentle smile (`Smile: 0.45`) or friendly wave (`LIB_greeting_wave`).
2. **Thinking / Reasoning:** Complex user queries trigger hand-to-chin contemplation (`LIB_thinking`) with furrowed brow target (`BrowDown: 0.25`).
3. **Explanations:** Informational prompts activate communicative gestures (`LIB_communication_explain`) with open palm delivery.
4. **Non-Repetition Alternation:** Consecutive explanatory sentences automatically alternate between `LIB_communication_explain` and `LIB_communication_point`, preventing repetitive loop fatigue.

---

## 3. Integration Continuity
No backend schemas, routes, or models required modification during this visual surgery pass. The Godot 4.7.2 animation viewer interacts with the backend cleanly, maintaining full parity between behavioral decisions and skeletal animation playback.

