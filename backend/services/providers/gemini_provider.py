"""
Saki Cloud Gemini Provider Implementation
Provides high-performance, grounded intelligence through Google Generative AI (Gemini 2.5 Flash),
with robust failure classification, API key masking, and conversation context formatting.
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


GEMINI_REST_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
GEMINI_STREAM_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:streamGenerateContent"


def mask_secret(secret: Optional[str]) -> str:
    """Masks secret key strings so they can never leak into logs or telemetry."""
    if not secret:
        return "<UNCONFIGURED>"
    if len(secret) <= 8:
        return "****"
    return f"{secret[:4]}...{secret[-4:]}"


class GeminiProvider(BaseLLMProvider):
    """
    Cloud inference engine powered by Google Gemini API.
    Acts as resilient secondary/primary provider with advanced multimodal capabilities.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        model_name: Optional[str] = None,
        timeout_sec: float = 25.0,
        max_retries: int = 2
    ):
        super().__init__(provider_name=ProviderType.GEMINI.value)
        self.api_key = api_key or getattr(settings, "GEMINI_API_KEY", os.environ.get("GEMINI_API_KEY", ""))
        self.model_name = model_name or getattr(settings, "GEMINI_MODEL", os.environ.get("GEMINI_MODEL", "gemini-2.5-flash"))
        self.timeout_sec = float(getattr(settings, "GEMINI_TIMEOUT_SEC", timeout_sec))
        self.max_retries = max_retries
        self.circuit_breaker = CircuitBreaker(
            failure_threshold=3,
            recovery_timeout_sec=45.0,
            name="GeminiCircuitBreaker"
        )

    def is_configured(self) -> bool:
        """Verifies whether an API key has been provided and is not placeholder text."""
        return bool(self.api_key and self.api_key != "your_gemini_api_key_here" and len(self.api_key) > 10)

    def check_health(self) -> ProviderHealth:
        """Validates API configuration and probes endpoint connectivity."""
        if not self.is_configured():
            self.health = ProviderHealth.UNAVAILABLE
            return ProviderHealth.UNAVAILABLE

        try:
            url = GEMINI_REST_ENDPOINT.format(model=self.model_name)
            payload = {
                "contents": [{"parts": [{"text": "ping"}]}],
                "generationConfig": {"maxOutputTokens": 1}
            }
            with httpx.Client(timeout=httpx.Timeout(4.0, connect=2.0), headers={"x-goog-api-key": self.api_key}) as client:
                res = client.post(url, json=payload)
                if res.status_code == 200:
                    self.health = ProviderHealth.HEALTHY
                    self.circuit_breaker.record_success()
                    return ProviderHealth.HEALTHY
                elif res.status_code in (401, 403):
                    self.health = ProviderHealth.UNAVAILABLE
                    return ProviderHealth.UNAVAILABLE
                else:
                    self.health = ProviderHealth.DEGRADED
                    return ProviderHealth.DEGRADED
        except Exception:
            self.health = ProviderHealth.UNAVAILABLE
            return ProviderHealth.UNAVAILABLE

    def _build_payload(self, request: LLMRequest) -> Dict[str, Any]:
        """Translates an LLMRequest into Gemini's contents and generationConfig structure."""
        contents: List[Dict[str, Any]] = []

        # 1. Bounded Conversation History
        bounded_hist = request.get_bounded_history()
        for turn in bounded_hist:
            if "role" in turn and "content" in turn:
                role = turn.get("role", "user")
                gemini_role = "model" if role in ("assistant", "saki", "model") else "user"
                content_text = turn.get("content", "").strip()
                if content_text:
                    contents.append({
                        "role": gemini_role,
                        "parts": [{"text": content_text}]
                    })
            elif "user" in turn or "saki" in turn:
                u_text = str(turn.get("user", "")).strip()
                s_text = str(turn.get("saki", turn.get("assistant", ""))).strip()
                if u_text:
                    contents.append({"role": "user", "parts": [{"text": u_text}]})
                if s_text:
                    contents.append({"role": "model", "parts": [{"text": s_text}]})

        # 2. Current Prompt & Multimodal Parts
        current_parts: List[Dict[str, Any]] = [{"text": request.prompt}]
        if request.images:
            for img in request.images:
                try:
                    if isinstance(img, str) and os.path.exists(img):
                        with open(img, "rb") as f:
                            b64_data = base64.b64encode(f.read()).decode("utf-8")
                        mime = "image/png" if img.endswith(".png") else "image/jpeg"
                        current_parts.append({
                            "inline_data": {"mime_type": mime, "data": b64_data}
                        })
                    elif isinstance(img, str) and img.startswith("data:image/"):
                        # Data URI format
                        header, b64_part = img.split(",", 1)
                        mime = header.split(";")[0].replace("data:", "")
                        current_parts.append({
                            "inline_data": {"mime_type": mime, "data": b64_part}
                        })
                except Exception:
                    pass

        # If previous turns existed, append current prompt as user role
        if contents:
            # Ensure alternating roles
            if contents[-1]["role"] == "user":
                contents[-1]["parts"].extend(current_parts)
            else:
                contents.append({"role": "user", "parts": current_parts})
        else:
            contents.append({"role": "user", "parts": current_parts})

        payload: Dict[str, Any] = {"contents": contents}

        # 3. System Instruction
        if request.system_instruction:
            payload["system_instruction"] = {
                "parts": [{"text": request.system_instruction}]
            }

        # 4. Generation Config
        gen_config: Dict[str, Any] = {
            "temperature": request.temperature
        }
        if request.max_tokens:
            gen_config["maxOutputTokens"] = request.max_tokens
        payload["generationConfig"] = gen_config

        return payload

    def generate(self, request: LLMRequest) -> LLMResponse:
        """Executes a single non-streaming completion through Gemini REST API."""
        self.total_requests += 1
        # Resolve model: if request.model is a local ollama model, fallback to configured Gemini model
        if request.model and request.model.lower().startswith("gemini"):
            model = request.model
        else:
            model = self.model_name
        start_time = time.time()

        # Check configuration
        if not self.is_configured():
            self.failed_requests += 1
            return LLMResponse(
                text="",
                provider=self.provider_name,
                model=model,
                request_id=request.request_id,
                latency_ms=0.0,
                success=False,
                error_category=FailureCategory.AUTHENTICATION_ERROR,
                error_message="Gemini API key is not configured or contains placeholder text."
            )

        # Check circuit breaker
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
                error_message=f"Gemini circuit breaker is OPEN (consecutive failures: {self.circuit_breaker.consecutive_failures})."
            )

        url = GEMINI_REST_ENDPOINT.format(model=model)
        payload = self._build_payload(request)

        attempt = 0
        last_error_category = FailureCategory.UNKNOWN
        last_error_msg = ""

        while attempt <= self.max_retries:
            attempt += 1
            try:
                with httpx.Client(
                    timeout=httpx.Timeout(self.timeout_sec, connect=5.0),
                    headers={"x-goog-api-key": self.api_key},
                ) as client:
                    resp = client.post(url, json=payload)
                    duration_ms = (time.time() - start_time) * 1000

                    if resp.status_code == 200:
                        data = resp.json()
                        candidates = data.get("candidates", [])
                        if not candidates:
                            last_error_category = FailureCategory.EMPTY_RESPONSE
                            last_error_msg = f"Gemini returned 0 candidates (prompt feedback: {data.get('promptFeedback')})"
                            continue

                        cand = candidates[0]
                        parts = cand.get("content", {}).get("parts", [])
                        reply_text = "".join(p.get("text", "") for p in parts).strip()

                        if not reply_text:
                            finish_reason = cand.get("finishReason", "UNKNOWN")
                            last_error_category = FailureCategory.EMPTY_RESPONSE
                            last_error_msg = f"Candidate contained no text (finishReason: {finish_reason})"
                            continue

                        usage = data.get("usageMetadata", {})
                        in_tok = usage.get("promptTokenCount", len(request.prompt.split()))
                        out_tok = usage.get("candidatesTokenCount", len(reply_text.split()))

                        self.successful_requests += 1
                        self.health = ProviderHealth.HEALTHY
                        self.circuit_breaker.record_success()

                        return LLMResponse(
                            text=reply_text,
                            provider=self.provider_name,
                            model=model,
                            request_id=request.request_id,
                            latency_ms=duration_ms,
                            input_tokens=in_tok,
                            output_tokens=out_tok,
                            success=True,
                            is_mock=self.is_mock,
                            error_category=FailureCategory.NONE
                        )

                    elif resp.status_code in (400, 401, 403):
                        err_json = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
                        err_msg = err_json.get("error", {}).get("message", resp.text[:200])
                        # Sanitize any leak of key in error message
                        if self.api_key in err_msg:
                            err_msg = err_msg.replace(self.api_key, mask_secret(self.api_key))

                        if "API_KEY_INVALID" in err_msg or "API key not valid" in err_msg or resp.status_code in (401, 403):
                            last_error_category = FailureCategory.AUTHENTICATION_ERROR
                            last_error_msg = f"Gemini authentication failed: {err_msg}"
                            self.circuit_breaker.record_failure()
                            self.health = ProviderHealth.UNAVAILABLE
                            break # Never retry auth errors
                        else:
                            last_error_category = FailureCategory.BAD_REQUEST
                            last_error_msg = f"Gemini bad request (400): {err_msg}"
                            break

                    elif resp.status_code == 429:
                        last_error_category = FailureCategory.RATE_LIMIT
                        last_error_msg = "Gemini API quota or rate limit exceeded (429)."
                        self.health = ProviderHealth.DEGRADED
                        time.sleep(1.5 * attempt)

                    elif resp.status_code >= 500:
                        last_error_category = FailureCategory.SERVER_ERROR
                        last_error_msg = f"Gemini server error HTTP {resp.status_code}: {resp.text[:150]}"
                        self.circuit_breaker.record_failure()
                        self.health = ProviderHealth.DEGRADED

            except (httpx.ConnectError, httpx.ConnectTimeout):
                last_error_category = FailureCategory.CONNECTION_ERROR
                last_error_msg = "Failed to connect to Google Gemini API (network or DNS unavailable)."
                self.circuit_breaker.record_failure()
                self.health = ProviderHealth.UNAVAILABLE
                break
            except (httpx.ReadTimeout, httpx.WriteTimeout):
                last_error_category = FailureCategory.TIMEOUT
                last_error_msg = f"Gemini request timed out after {self.timeout_sec}s."
                self.circuit_breaker.record_failure()
                self.health = ProviderHealth.DEGRADED
            except (json.JSONDecodeError, ValueError):
                last_error_category = FailureCategory.MALFORMED_RESPONSE
                last_error_msg = "Gemini returned invalid JSON payload."
            except Exception:
                last_error_category = FailureCategory.UNKNOWN
                last_error_msg = "Unexpected Gemini service error."
                self.circuit_breaker.record_failure()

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

    def stream(self, request: LLMRequest) -> Generator[str, None, None]:
        """Streams tokens from Gemini API using SSE streamGenerateContent with circuit breaker & safe errors."""
        self.total_requests += 1
        if request.model and request.model.lower().startswith("gemini"):
            model = request.model
        else:
            model = self.model_name
        if not self.is_configured():
            self.failed_requests += 1
            raise RuntimeError("Gemini API key is not configured.")
        if not self.circuit_breaker.allow_request():
            self.failed_requests += 1
            raise RuntimeError("Gemini circuit breaker is OPEN.")

        url = f"{GEMINI_STREAM_ENDPOINT.format(model=model)}?alt=sse"
        payload = self._build_payload(request)

        try:
            with httpx.stream(
                "POST",
                url,
                json=payload,
                headers={"x-goog-api-key": self.api_key},
                timeout=httpx.Timeout(self.timeout_sec, connect=5.0),
            ) as r:
                if r.status_code != 200:
                    # Drain briefly to ensure response socket closes cleanly, never surfacing raw JSON/URLs
                    try:
                        r.read()
                    except Exception:
                        pass
                    self.failed_requests += 1
                    self.circuit_breaker.record_failure()
                    if r.status_code == 429:
                        self.health = ProviderHealth.DEGRADED
                        raise RuntimeError("Cloud backup quota or rate limit exceeded (HTTP 429).")
                    if r.status_code in (401, 403):
                        self.health = ProviderHealth.UNAVAILABLE
                        raise RuntimeError("Cloud backup authentication failed (invalid or unauthorized key).")
                    if r.status_code >= 500:
                        self.health = ProviderHealth.DEGRADED
                        raise RuntimeError(f"Cloud backup service error (HTTP {r.status_code}).")
                    raise RuntimeError(f"Cloud backup rejected request (HTTP {r.status_code}).")

                for line in r.iter_lines():
                    if line.startswith("data: "):
                        json_str = line[6:].strip()
                        if not json_str or json_str == "[DONE]":
                            continue
                        data = json.loads(json_str)
                        cands = data.get("candidates", [])
                        if cands:
                            parts = cands[0].get("content", {}).get("parts", [])
                            for p in parts:
                                txt = p.get("text", "")
                                if txt:
                                    yield txt

                self.successful_requests += 1
                self.health = ProviderHealth.HEALTHY
                self.circuit_breaker.record_success()
        except (httpx.ConnectError, httpx.ConnectTimeout):
            self.failed_requests += 1
            self.circuit_breaker.record_failure()
            self.health = ProviderHealth.UNAVAILABLE
            raise RuntimeError("Cloud backup is unreachable (network or DNS unavailable).")
        except (httpx.ReadTimeout, httpx.WriteTimeout, httpx.TimeoutException):
            self.failed_requests += 1
            self.circuit_breaker.record_failure()
            self.health = ProviderHealth.DEGRADED
            raise RuntimeError("Cloud backup request timed out.")
        except RuntimeError:
            raise
        except (json.JSONDecodeError, ValueError):
            self.failed_requests += 1
            self.circuit_breaker.record_failure()
            raise RuntimeError("Cloud backup returned an invalid response stream.")
        except Exception:
            self.failed_requests += 1
            self.circuit_breaker.record_failure()
            raise RuntimeError("Cloud backup stream interrupted unexpectedly.")
