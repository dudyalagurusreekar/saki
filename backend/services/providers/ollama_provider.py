"""
Saki Local Ollama Provider Implementation
Handles local model inference, bounded retries, connection health probes,
and circuit-breaker integration.
"""

import os
import json
import time
import base64
import httpx
from typing import Dict, Any, List, Optional, Generator

from backend.core.config import settings
from backend.services.providers.base import (
    BaseLLMProvider,
    ProviderType,
    ProviderHealth,
    FailureCategory,
    LLMRequest,
    LLMResponse
)
from backend.services.providers.circuit_breaker import CircuitBreaker


class OllamaProvider(BaseLLMProvider):
    """
    Local inference engine powered by Ollama on localhost.
    Provides low-latency private processing with zero cloud data transmission.
    """

    def __init__(
        self,
        base_url: Optional[str] = None,
        connect_timeout: float = 2.0,
        read_timeout: float = 60.0,
        max_retries: int = 1
    ):
        super().__init__(provider_name=ProviderType.OLLAMA.value)
        self.base_url = (base_url or getattr(settings, "OLLAMA_BASE_URL", "http://localhost:11434")).rstrip("/")
        self.connect_timeout = float(getattr(settings, "OLLAMA_CONNECT_TIMEOUT", connect_timeout))
        self.read_timeout = float(getattr(settings, "OLLAMA_REQUEST_TIMEOUT", read_timeout))
        self.max_retries = max_retries
        self.circuit_breaker = CircuitBreaker(
            failure_threshold=3,
            recovery_timeout_sec=30.0,
            name="OllamaCircuitBreaker"
        )
        self.default_model = getattr(settings, "MODEL_DEFAULT", "qwen3:8b")

    def _prepare_images(self, images: Optional[List[Any]]) -> Optional[List[str]]:
        """Encodes images to base64 expected by Ollama."""
        if not images:
            return None
        encoded = []
        for img in images:
            if isinstance(img, str):
                if os.path.exists(img):
                    try:
                        with open(img, "rb") as f:
                            encoded.append(base64.b64encode(f.read()).decode("utf-8"))
                    except Exception:
                        pass
                else:
                    encoded.append(img)
            elif isinstance(img, bytes):
                encoded.append(base64.b64encode(img).decode("utf-8"))
        return encoded if encoded else None

    def check_health(self) -> ProviderHealth:
        """Lightweight probe checking if Ollama daemon is active and responsive."""
        try:
            with httpx.Client(timeout=httpx.Timeout(1.5, connect=1.0)) as client:
                res = client.get(f"{self.base_url}/api/tags")
                if res.status_code == 200:
                    self.health = ProviderHealth.HEALTHY
                    self.circuit_breaker.record_success()
                    return ProviderHealth.HEALTHY
                else:
                    self.health = ProviderHealth.DEGRADED
                    return ProviderHealth.DEGRADED
        except Exception:
            self.health = ProviderHealth.UNAVAILABLE
            return ProviderHealth.UNAVAILABLE

    def generate(self, request: LLMRequest) -> LLMResponse:
        """Executes a single non-streaming completion with circuit breaker and bounded retries."""
        self.total_requests += 1
        if request.model and not request.model.lower().startswith("gemini"):
            model = request.model
        else:
            model = self.default_model
        start_time = time.time()

        # Circuit breaker check
        if not self.circuit_breaker.allow_request():
            self.failed_requests += 1
            return LLMResponse(
                text="",
                provider=self.provider_name,
                model=model,
                request_id=request.request_id,
                latency_ms=0.0,
                success=False,
                error_category=FailureCategory.CIRCUIT_OPEN,
                error_message=f"Ollama circuit breaker is OPEN (consecutive failures: {self.circuit_breaker.consecutive_failures})."
            )

        payload = self._build_payload(request, model, stream=False)

        endpoint = f"{self.base_url}/api/generate"
        attempt = 0
        fallback_attempted = False
        last_error_category = FailureCategory.UNKNOWN
        last_error_msg = ""

        # Fail fast: do not retry if connection is refused (daemon offline)
        while attempt <= self.max_retries:
            attempt += 1
            try:
                with httpx.Client(timeout=httpx.Timeout(self.read_timeout, connect=self.connect_timeout)) as client:
                    resp = client.post(endpoint, json=payload)
                    duration_ms = (time.time() - start_time) * 1000

                    if resp.status_code == 200:
                        data = resp.json()
                        reply_text = data.get("response", "").strip()

                        if not reply_text:
                            last_error_category = FailureCategory.EMPTY_RESPONSE
                            last_error_msg = "Ollama returned an empty response string."
                            # Bounded retry on empty response
                            continue

                        input_tokens = data.get("prompt_eval_count", len(request.prompt.split()))
                        output_tokens = data.get("eval_count", len(reply_text.split()))

                        self.successful_requests += 1
                        self.health = ProviderHealth.HEALTHY
                        self.circuit_breaker.record_success()

                        return LLMResponse(
                            text=reply_text,
                            provider=self.provider_name,
                            model=model,
                            request_id=request.request_id,
                            latency_ms=duration_ms,
                            input_tokens=input_tokens,
                            output_tokens=output_tokens,
                            success=True,
                            is_mock=self.is_mock,
                            error_category=FailureCategory.NONE
                        )
                    elif resp.status_code == 404:
                        if not fallback_attempted:
                            resolved_model = self._resolve_installed_model(model)
                            if resolved_model and resolved_model != model:
                                model = resolved_model
                                payload = self._build_payload(request, model, stream=False)
                                fallback_attempted = True
                                attempt -= 1
                                continue
                        last_error_category = FailureCategory.BAD_REQUEST
                        last_error_msg = f"Model '{model}' not found in Ollama repository."
                        break # No point in retrying missing model
                    else:
                        last_error_category = FailureCategory.SERVER_ERROR
                        last_error_msg = f"Ollama HTTP {resp.status_code}"
            except (httpx.ConnectError, httpx.ConnectTimeout) as conn_err:
                last_error_category = FailureCategory.CONNECTION_ERROR
                last_error_msg = f"Could not connect to Ollama at {self.base_url}: {str(conn_err)}"
                self.circuit_breaker.record_failure()
                self.health = ProviderHealth.UNAVAILABLE
                # Connection refused: fail immediately to allow cloud fallback without waiting
                break
            except (httpx.ReadTimeout, httpx.WriteTimeout) as timeout_err:
                last_error_category = FailureCategory.TIMEOUT
                last_error_msg = f"Ollama request timed out after {self.read_timeout}s: {str(timeout_err)}"
                self.circuit_breaker.record_failure()
                self.health = ProviderHealth.DEGRADED
            except (json.JSONDecodeError, ValueError) as json_err:
                last_error_category = FailureCategory.MALFORMED_RESPONSE
                last_error_msg = f"Ollama returned malformed JSON: {str(json_err)}"
            except Exception as unk_err:
                last_error_category = FailureCategory.UNKNOWN
                last_error_msg = f"Unexpected error during Ollama inference: {str(unk_err)}"
                self.circuit_breaker.record_failure()

        # If loop finished without returning
        self.failed_requests += 1
        self.circuit_breaker.record_failure()
        duration_ms = (time.time() - start_time) * 1000

        return LLMResponse(
            text="",
            provider=self.provider_name,
            model=model,
            request_id=request.request_id,
            latency_ms=duration_ms,
            success=False,
            error_category=last_error_category,
            error_message=last_error_msg
        )

    def _build_payload(self, request: LLMRequest, model: str, stream: bool) -> Dict[str, Any]:
        """Builds Ollama /api/generate payload with optional system prompt, images, and fast Qwen3 mode."""
        payload: Dict[str, Any] = {
            "model": model,
            "prompt": request.prompt,
            "stream": stream,
            "keep_alive": getattr(settings, "MODEL_KEEP_ALIVE_SESSION", "5m")
        }
        if "qwen3" in (model or "").lower():
            # Prevent Qwen3 from stalling stream output on hidden chain-of-thought tokens.
            payload["think"] = False
        if request.system_instruction:
            payload["system"] = request.system_instruction
        prepared_imgs = self._prepare_images(request.images)
        if prepared_imgs:
            payload["images"] = prepared_imgs
        return payload

    def _resolve_installed_model(self, requested_model: str, timeout: float = 2.0) -> Optional[str]:
        """Queries /api/tags to find an installed local Ollama model when a requested model returns 404."""
        try:
            with httpx.Client(timeout=httpx.Timeout(timeout, connect=min(timeout, self.connect_timeout))) as client:
                res = client.get(f"{self.base_url}/api/tags")
                if res.status_code != 200:
                    return None
                data = res.json()
        except Exception:
            return None

        installed = [m.get("name", "").strip() for m in data.get("models", []) if m.get("name")]
        if not installed:
            return None

        candidates = [
            requested_model,
            getattr(settings, "MODEL_QWEN3", None),
            getattr(settings, "MODEL_DEFAULT", None),
            getattr(settings, "MODEL_GEMMA", None),
            getattr(settings, "MODEL_PHI3", None),
            getattr(settings, "MODEL_HERMES", None),
            getattr(settings, "MODEL_CODER", None),
        ]
        for cand in candidates:
            if not cand:
                continue
            cand_lower = cand.lower()
            if cand != requested_model:
                for name in installed:
                    if name.lower() == cand_lower:
                        return name
            cand_base = cand_lower.split(":", 1)[0]
            for name in installed:
                name_base = name.lower().split(":", 1)[0]
                if name != requested_model and name_base == cand_base:
                    return name

        for name in installed:
            if name != requested_model:
                return name
        return None

    def stream(self, request: LLMRequest) -> Generator[str, None, None]:
        """Streams tokens from Ollama with real-time yielding, model-404 fallback, and circuit breaker tracking."""
        self.total_requests += 1
        if request.model and not request.model.lower().startswith("gemini"):
            model = request.model
        else:
            model = self.default_model

        if not self.circuit_breaker.allow_request():
            self.failed_requests += 1
            raise RuntimeError("Local AI circuit breaker is OPEN.")

        endpoint = f"{self.base_url}/api/generate"
        fallback_attempted = False

        while True:
            payload = self._build_payload(request, model, stream=True)
            try:
                with httpx.stream(
                    "POST",
                    endpoint,
                    json=payload,
                    timeout=httpx.Timeout(self.read_timeout, connect=self.connect_timeout)
                ) as r:
                    if r.status_code == 404 and not fallback_attempted:
                        resolved_model = self._resolve_installed_model(model)
                        if resolved_model and resolved_model != model:
                            model = resolved_model
                            fallback_attempted = True
                            continue
                    if r.status_code != 200:
                        self.failed_requests += 1
                        self.circuit_breaker.record_failure()
                        self.health = ProviderHealth.DEGRADED if r.status_code >= 500 else self.health
                        raise RuntimeError(f"Ollama stream failed with HTTP {r.status_code}.")

                    for line in r.iter_lines():
                        if line:
                            data = json.loads(line)
                            chunk = data.get("response", "")
                            if chunk:
                                yield chunk

                    self.successful_requests += 1
                    self.health = ProviderHealth.HEALTHY
                    self.circuit_breaker.record_success()
                    return
            except (httpx.ConnectError, httpx.ConnectTimeout):
                self.failed_requests += 1
                self.circuit_breaker.record_failure()
                self.health = ProviderHealth.UNAVAILABLE
                raise RuntimeError("Local AI service is offline or unreachable.")
            except (httpx.ReadTimeout, httpx.WriteTimeout, httpx.TimeoutException):
                self.failed_requests += 1
                self.circuit_breaker.record_failure()
                self.health = ProviderHealth.DEGRADED
                raise RuntimeError("Local AI response timed out.")
            except RuntimeError:
                raise
            except (json.JSONDecodeError, ValueError):
                self.failed_requests += 1
                self.circuit_breaker.record_failure()
                raise RuntimeError("Local AI returned an invalid response stream.")
            except Exception:
                self.failed_requests += 1
                self.circuit_breaker.record_failure()
                raise RuntimeError("Local AI stream interrupted unexpectedly.")
