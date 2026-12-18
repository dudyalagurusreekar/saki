# SAKI AI — PHASE 1: PRODUCTION-GRADE INTELLIGENCE ARCHITECTURE

## Executive Summary

Phase 1 transforms the Saki conversational pipeline into a resilient, provider-independent intelligence layer. It replaces fragile, hardcoded direct HTTP calls with an enterprise-grade provider abstraction orchestrating local inference (Ollama) and cloud inference (Google Gemini 2.5 Flash).

All 3D avatar assets, skeletal rigs, facial shape keys, blendshape mappings, and the 18-action animation library remain strictly untouched and preserved at `SAKI_RESTORED_KNOWN_GOOD`.

---

## 1. System Architecture Diagram

```mermaid
flowchart TD
    User([User Prompt / Audio STT]) --> FastAPIChat["FastAPI (/api/chat)"]
    FastAPIChat --> BrainEngine["UnifiedBrainEngine"]
    
    subgraph Saki_Cognitive_Pipeline ["Turn Execution Pipeline"]
        BrainEngine --> Normalizer["1. Normalizer & Translation"]
        Normalizer --> Orchestrator["2. Routing & Intent Orchestrator"]
        Orchestrator --> MemoryCtx["3. Smart Memory & Context Builder"]
        MemoryCtx --> Planner["4. Response Planner"]
        Planner --> LLMReq["5. LLMRequest Builder"]
    end

    subgraph Provider_Resilience_Subsystem ["Unified LLM Provider Subsystem"]
        LLMReq --> ProviderMgr["LLMProviderManager"]
        ProviderMgr --> Dedup{"Deduplicator (1.5s)"}
        Dedup -- New Request --> PrimaryCheck{"Primary Viable? (Ollama)"}
        
        subgraph Primary_Provider ["Primary Engine: Local Ollama"]
            PrimaryCheck -- Viable --> OllamaCircuit{"Circuit Breaker (Closed)"}
            OllamaCircuit -- Allow --> OllamaCall["Ollama /api/generate"]
            OllamaCall -- HTTP 200 --> SuccessResp["LLMResponse (Ollama)"]
        end

        PrimaryCheck -- Offline / Timeout / Err --> FallbackCheck{"Fallback Viable? (Gemini)"}
        OllamaCall -- Failure / Err --> RecordOllamaFail["Record Circuit Failure"] --> FallbackCheck
        
        subgraph Secondary_Provider ["Secondary Engine: Google Gemini Cloud"]
            FallbackCheck -- Viable --> GeminiCircuit{"Circuit Breaker (Closed)"}
            GeminiCircuit -- Allow --> GeminiCall["Gemini REST /stream Endpoint"]
            GeminiCall -- HTTP 200 --> GeminiResp["LLMResponse (Gemini, Fallback=True)"]
        end

        FallbackCheck -- Unconfigured / Auth Fail / Err --> BothFail["Transparent Failure Disclosure"]
    end

    SuccessResp --> QualityCheck["Stage 7: Quality Check & Guardrails"]
    GeminiResp --> QualityCheck
    BothFail --> ServiceUnavailable["Structured Service Unavailable Response"]

    QualityCheck --> BehaviorPlan["Stage 9: Behavior Planner (18-Action Library)"]
    ServiceUnavailable --> BehaviorPlan
    BehaviorPlan --> TTS["Stage 10: Kokoro TTS Audio Synthesis"]
    TTS --> FinalClientResponse["Final ChatResponse (Text + Audio + Behavior + Telemetry)"]
```

---

## 2. Component Design & Responsibilities

### 2.1 Abstract Provider Contract (`BaseLLMProvider`)
Located at `backend/services/providers/base.py`, this class enforces a strict contract across all AI engines:

```python
class BaseLLMProvider(ABC):
    @abstractmethod
    def generate(self, request: LLMRequest) -> LLMResponse:
        """Executes a single non-streaming completion."""
        pass

    @abstractmethod
    def stream(self, request: LLMRequest) -> Generator[str, None, None]:
        """Streams completion tokens as they arrive."""
        pass

    @abstractmethod
    def check_health(self) -> ProviderHealth:
        """Lightweight probe verifying service availability."""
        pass
```

### 2.2 Standard Data Contracts (`LLMRequest` & `LLMResponse`)
- **`LLMRequest`**: Encapsulates user prompt, system instructions, images, conversation history, temperature, session identifiers, and context window boundaries.
- **`LLMResponse`**: Encapsulates model output text, active provider name, model identifier, latency in milliseconds, token usage, fallback flag, fallback reason, failure category, and error message.
- **`to_dict()`**: Sanitized dictionary serializer safe for frontend HUDs and external logs. Secrets and API keys are completely excluded.

### 2.3 Circuit Breaker Pattern (`CircuitBreaker`)
Located at `backend/services/providers/circuit_breaker.py`:
- **State Machine**: Transitions between `CLOSED` (healthy), `OPEN` (tripped after consecutive failures), and `HALF_OPEN` (probing after recovery timeout).
- **Threshold**: Configured by default to trip after 3 consecutive connection or timeout failures.
- **Recovery Timeout**: 30 seconds cooldown before allowing a single trial request in `HALF_OPEN` state.
- **Thread Safety**: Protected with an internal reentrant threading lock.

### 2.4 Concrete Providers

#### A. Local Ollama Provider (`OllamaProvider`)
- Connects to local daemon at `http://localhost:11434`.
- Strict connection timeout (2.0s) and read timeout (30.0s).
- Circuit breaker trips quickly if the local daemon is offline, allowing instant (< 5ms) failover to Gemini cloud fallback without hanging user requests.
- Validates that returned responses are non-empty strings.

#### B. Cloud Gemini Provider (`GeminiProvider`)
- Connects directly to Google Generative Language REST API (`v1beta`).
- Targets `gemini-2.5-flash` for high-throughput, low-latency grounded reasoning.
- Supports multimodal image encoding (`image/png`, `image/jpeg`).
- Automatically formats historical turns into Gemini's multi-turn `contents` schema with alternating `user`/`model` roles.
- Sanitizes API keys using `mask_secret()` (`"AQ.A...ZCsw"`).

### 2.5 Provider Manager (`LLMProviderManager`)
Located at `backend/services/providers/manager.py`:
- Manages routing strategy: Primary $\to$ Fallback $\to$ Transparent Failure Disclosure.
- Tracks turn counts, provider health, circuit breaker states, and empirical latencies.
- Dynamic runtime provider switching via `set_primary_provider()`.
- Deduplication cache preventing accidental double-posts within a 1.5-second window.

---

## 3. Failure Classification Matrix

| Failure Category | Trigger Condition | Provider Manager Action |
| :--- | :--- | :--- |
| `CONNECTION_ERROR` | Socket refused, DNS resolution failed | Trips circuit breaker, executes immediate fallback |
| `TIMEOUT` | Request duration exceeded threshold | Trips circuit breaker, fails over to backup provider |
| `AUTHENTICATION_ERROR` | HTTP 401/403, invalid or missing API key | Marks provider degraded/unavailable, fails over |
| `RATE_LIMIT` | HTTP 429 quota exhaustion | Records degraded state, fails over |
| `EMPTY_RESPONSE` | HTTP 200 with blank text or zero candidates | Rejects response, bounded retry or fallback |
| `MALFORMED_RESPONSE` | Invalid JSON or missing schema payload | Rejects response, fails over |
| `CIRCUIT_OPEN` | Breaker tripped due to repeated failures | Bypasses failed engine immediately without network delay |
| `SERVER_ERROR` | HTTP 500/502/503 from backend server | Records failure, fails over |

---

## 4. Transparent Failure Guarantee (Anti-Canned Disclosure)

Under no circumstances does Saki emit a hardcoded mock greeting (e.g. `"Hello! I am Saki. I am here with you and ready to assist."`) when both providers fail.

When both providers are unreachable, Saki returns an honest, structured diagnostic:
```text
I am currently unable to reach my intelligence services. 
Primary engine (ollama) reported: [connection_error]. 
Cloud fallback (gemini) reported: [connection_error]. 
Please verify that your local model daemon or cloud API credentials are valid and active.
```
This ensures complete developer transparency, eliminates phantom successes, and immediately directs the operator to the true root cause.

