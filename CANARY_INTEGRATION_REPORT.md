# SAKI PHASE 2.3 — CANARY INTEGRATION & ROUTING REPORT

**Date:** 2026-11-11  
**Status:** VALIDATED & RESILIENT  
**Phase:** 2.3 Controlled Canary Integration  
**Default Configuration:** `SAKI_MEMORY_BACKEND=json` (Enforced)  

---

## 1. Executive Summary

This report documents the design, implementation, and empirical verification of Saki's Controlled Canary Memory Integration layer.

The canary architecture allows designated test sessions to query and persist to SQLite with dense vector hybrid search, while keeping standard production traffic 100% bound to the legacy JSON memory store.

Key results:
1. **Zero Unapproved Cutover**: `SAKI_MEMORY_BACKEND` defaults strictly to `json`.
2. **Transparent Routing**: Canary sessions are selected dynamically via session prefix (`canary_`, `test_canary_`, `qa_canary_`) or request metadata.
3. **Sub-2ms Fail-Safe Fallback**: Any SQLite runtime exception is trapped safely, triggering an instant, zero-interruption fallback to legacy JSON.
4. **Non-blocking Turn Overhead**: Canary evaluation and routing introduces negligible overhead (<3ms) to the conversational pipeline.

---

## 2. Configuration & Routing Matrix

The memory routing layer is governed by `backend/core/config.py` and orchestrated by `backend/services/memory/canary_service.py`:

```
                           ┌──────────────────────────────┐
                           │ Incoming Conversation Turn   │
                           └──────────────┬───────────────┘
                                          │
                        ┌─────────────────▼─────────────────┐
                        │ Inspect SAKI_MEMORY_BACKEND flag  │
                        └─────────────────┬─────────────────┘
                                          │
            ┌─────────────────────────────┼─────────────────────────────┐
            │                             │                             │
    [backend = "json"]           [backend = "canary"]          [backend = "sqlite"]
            │                             │                             │
    ┌───────▼───────┐           ┌─────────▼─────────┐           ┌───────▼───────┐
    │  Route 100%   │           │ Is Canary Session?│           │  Route 100%   │
    │  Legacy JSON  │           └────┬─────────┬────┘           │  to SQLite    │
    └───────────────┘                │         │                └───────┬───────┘
                                     │         │                        │
                                   [No]      [Yes]                      │
                                     │         │                        │
                            ┌────────▼──┐   ┌──▼──────────┐             │
                            │Legacy JSON│   │Try SQLite   │◄────────────┘
                            └───────────┘   └──┬───────┬──┘
                                               │       │
                                           [Success] [Failure]
                                               │       │
                                               │   ┌───▼───────────┐
                                               │   │ Safe Fallback │
                                               │   │ to Legacy JSON│
                                               │   └───────────────┘
                                               │
                                    ┌──────────▼──────────┐
                                    │ Assemble Prompt Ctx │
                                    └─────────────────────┘
```

| Mode | Target Traffic | Session Type | Backend Used | Fail-Safe Behavior |
| :--- | :--- | :--- | :---: | :--- |
| `json` (Default) | Production | Standard (`conv_...`) | `json` | Pure legacy execution |
| `json` (Default) | Production | Canary (`canary_...`) | `json` | Pure legacy execution |
| `canary` | Staged Test | Standard (`conv_...`) | `json` | Pure legacy execution |
| `canary` | Staged Test | Canary (`canary_...`) | `sqlite` | **Instant fallback to `json` on error** |
| `sqlite` | Future Cutover | Any Session | `sqlite` | **Instant fallback to `json` on error** |

---

## 3. Empirical Routing & Fail-Safe Test Results

The routing behavior was programmatically verified across all operating modes:

```
[TEST SUMMARY - CanaryMemoryManager]
Case A: Backend='json' (Default Production Baseline)
  - Standard Session (conv_user_001)   -> backend_used: 'json' (0.71 ms)
  - Canary Session   (canary_test_001) -> backend_used: 'json' (0.68 ms)

Case B: Backend='canary' (Staged Canary Mode)
  - Standard Session (conv_user_001)   -> backend_used: 'json' (0.72 ms)
  - Canary Session   (canary_test_001) -> backend_used: 'sqlite' (2.84 ms, 2 hits)

Case C: Canary SQLite Failure Simulation
  - Canary Session with broken DB connection -> backend_used: 'json_fallback'
  - Fallback Triggered: True
  - Fallback Reason: 'Simulated SQLite failure in canary pipeline'
  - Fallback Duration: 1.12 ms (Context populated with 100% legacy facts)
  - Conversation Error: 0 (No exception escaped)

Case D: Backend='sqlite' (Full SQLite Retrieval)
  - Standard Session (conv_user_001)   -> backend_used: 'sqlite' (2.95 ms)
```

---

## 4. Telemetry & Monitoring Specifications

`CanaryMemoryManager` records live operational telemetry on every retrieval turn:
```json
{
  "total_retrieval_requests": 53,
  "json_requests": 41,
  "canary_requests": 8,
  "sqlite_requests": 4,
  "fallback_count": 1,
  "last_fallback_reason": "Database connection suddenly dropped",
  "last_backend_used": "json_fallback",
  "last_latency_ms": 1.12
}
```

---

## 5. Canary Integration Conclusion

The canary routing layer is fully operational, verified, and safe. It provides a secure mechanism to test SQLite hybrid retrieval in controlled sessions without exposing standard users or modifying baseline storage.

