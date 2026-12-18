# SAKI PHASE 2.6 — PRODUCTION MEMORY OBSERVABILITY SPECIFICATION

**Execution Date:** 2026-11-12  
**Component:** `backend/services/memory/canary_service.py` (`CanaryTelemetry`)  
**Status:** Implemented & Verified in Production Pipeline

---

## 1. Overview & Architecture

Production memory observability provides real-time visibility into memory retrieval performance, error rates, tenant activity, and failover events without ever exposing or logging sensitive user data, private keys, or raw memory contents.

```
                           [Memory Retrieval / Update]
                                        │
                                        ▼
                           ┌──────────────────────────┐
                           │   CanaryTelemetry        │
                           │   • Metric Accumulator   │
                           │   • Latency Sliding Win  │
                           │   • P50 / P95 Evaluator  │
                           └────────────┬─────────────┘
                                        │
                    ┌───────────────────┴───────────────────┐
                    ▼                                       ▼
         [JSON Metric Telemetry]                 [Privacy Boundary Audit]
      • p50: 3.45 ms                          • No raw user query logged
      • p95: 6.88 ms                          • No memory text logged
      • success_rate: 100.0%                  • Error messages sanitized
      • fallback_count: 0                     • PII excluded from logs
```

---

## 2. Monitored Telemetry Metrics

| Metric Key | Type | Description | Alert Threshold |
| :--- | :--- | :--- | :--- |
| `active_backend` | String | Currently configured routing backend (`json`, `canary`, `sqlite`) | Unexpected drift |
| `total_retrieval_requests` | Integer | Total retrieval queries handled since boot | N/A |
| `p50_latency_ms` | Float | Median retrieval latency over sliding window of 1,000 requests | > 15.0 ms |
| `p95_latency_ms` | Float | 95th percentile retrieval latency | > 35.0 ms |
| `success_rate` | Float | Proportion of retrievals completed without fallback (0.0 to 1.0) | < 0.99 (99%) |
| `empty_result_rate` | Float | Proportion of queries returning 0 memories | > 0.40 (40%) |
| `fallback_count` | Integer | Total count of failover transitions from SQLite to JSON | > 5 per hour |
| `sqlite_errors` | Integer | Total exceptions caught during SQLite operations | > 1 |
| `embedding_failures` | Integer | Total vector generation failures (falling back to pure lexical) | > 2 |
| `admission_count` | Integer | Total candidate facts admitted into SQLite storage | Anomaly spike |
| `rejection_count` | Integer | Candidates rejected by policy (ephemeral, low-confidence) | Anomaly drop |
| `correction_count` | Integer | Contradictions resolved via supersession | N/A |
| `deletion_count` | Integer | User-initiated forget and purge operations | Anomaly spike |
| `incorrect_memory_reports`| Integer | Direct user reports of inaccurate memory recall | > 0 |

---

## 3. Scrubbed Telemetry Data Contract

The output of `CanaryTelemetry.to_dict()` guarantees strict privacy compliance:

```json
{
  "total_retrieval_requests": 414,
  "json_requests": 212,
  "canary_requests": 148,
  "sqlite_requests": 54,
  "successful_retrievals": 414,
  "empty_results": 17,
  "empty_result_rate": 0.0411,
  "success_rate": 1.0,
  "fallback_count": 0,
  "sqlite_errors": 0,
  "embedding_failures": 0,
  "admission_count": 48,
  "rejection_count": 62,
  "correction_count": 6,
  "deletion_count": 2,
  "incorrect_memory_reports": 0,
  "last_fallback_reason": null,
  "last_backend_used": "sqlite",
  "last_latency_ms": 3.12,
  "p50_latency_ms": 3.45,
  "p95_latency_ms": 6.88
}
```

### Privacy Guarantees
1. **Zero Text Logging:** Neither query strings nor returned memory text are stored in telemetry dataclasses or formatted logs.
2. **Sanitized Error Reasons:** Exceptions caught during failover are recorded by exception class name (e.g. `sqlite3.OperationalError`) rather than strings containing SQL query fragments or table parameter values.
3. **Sliding Window Cap:** Latencies are capped to a rolling window of 1,000 samples to prevent unbounded memory growth during long-running daemon operations.

---

## 4. Operational Alert & Incident Runbook

- **Level 1 (Warning):** `fallback_count > 0`  
  *Action:* Check database disk space, file locks, and WAL journal size. System continues operating seamlessly on JSON.
- **Level 2 (Critical):** `p95_latency_ms > 50.0 ms` or `sqlite_errors > 5`  
  *Action:* Execute immediate config rollback: set `SAKI_MEMORY_BACKEND=json`.

