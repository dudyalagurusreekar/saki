"""
Saki Unified LLM Provider Manager & Resilient Fallback Orchestrator
Enforces configurable primary/secondary routing, circuit breakers, bounded context windowing,
deduplication, transparent failure disclosure, and empirical latency tracking.
"""

import time
import uuid
import json
import hashlib
import logging
import threading
from collections import deque
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional, Generator

provider_telemetry_logger = logging.getLogger("saki.provider_telemetry")


def _utc_iso(ts: Optional[float] = None) -> Optional[str]:
    if ts is None:
        return None
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()

from backend.core.config import settings
from backend.services.providers.base import (
    BaseLLMProvider,
    ProviderType,
    ProviderHealth,
    FailureCategory,
    LLMRequest,
    LLMResponse
)
from backend.services.providers.ollama_provider import OllamaProvider
from backend.services.providers.gemini_provider import GeminiProvider


class LLMProviderManager:
    """
    Central provider orchestrator for all Saki AI conversations.
    Provides bulletproof fault-tolerance across local (Ollama) and cloud (Gemini) engines.
    """

    def __init__(self):
        self._lock = threading.Lock()
        
        # Instantiate concrete providers
        self.ollama = OllamaProvider()
        self.gemini = GeminiProvider()
        self.providers: Dict[str, BaseLLMProvider] = {
            ProviderType.OLLAMA.value: self.ollama,
            ProviderType.GEMINI.value: self.gemini
        }

        # Strategy settings
        self.primary_provider_name: str = getattr(settings, "PRIMARY_PROVIDER", "ollama").lower()
        self.fallback_provider_name: str = getattr(settings, "FALLBACK_PROVIDER", "none").lower()
        self.enable_fallback: bool = getattr(settings, "ENABLE_FALLBACK", False)

        # Global metrics
        self.total_turns: int = 0
        self.primary_successes: int = 0
        self.fallback_successes: int = 0
        self.total_failures: int = 0
        self.last_active_provider: str = self.primary_provider_name

        # Request deduplication tracker: (hash -> timestamp)
        self._recent_requests: Dict[str, float] = {}
        self._dedup_window_sec: float = 1.5
        self._recent_traces: deque = deque(maxlen=50)

    def get_provider(self, name: str) -> Optional[BaseLLMProvider]:
        """Returns provider instance by name."""
        return self.providers.get(name.lower())

    def set_primary_provider(self, name: str) -> bool:
        """Dynamically reconfigures the primary provider."""
        with self._lock:
            name_lower = name.lower()
            if name_lower in self.providers:
                self.primary_provider_name = name_lower
                return True
            return False

    def is_cloud_fallback_permitted(self) -> bool:
        """Determines whether cloud fallback is permitted by current privacy configuration."""
        if getattr(settings, "LOCAL_ONLY_MODE", False):
            return False
        if not getattr(settings, "ALLOW_CLOUD_FALLBACK", True):
            return False
        if getattr(settings, "PRIVACY_MODE", "MEDIUM").upper() == "HIGH":
            return False
        return self.enable_fallback

    def _clean_old_dedup_records(self, now: float) -> None:
        """Purges expired deduplication records."""
        expired = [k for k, v in self._recent_requests.items() if now - v > self._dedup_window_sec * 3]
        for k in expired:
            del self._recent_requests[k]

    def _is_duplicate_request(self, req: LLMRequest) -> bool:
        """
        Request-level idempotency guard.
        Suppresses redundant re-submissions of the same request_id or idempotency_key
        without suppressing legitimate repeated user messages across distinct turns.
        """
        now = time.time()
        # Key on explicit idempotency_key or request_id
        key = f"{req.conversation_id}:{req.idempotency_key or req.request_id}"
        with self._lock:
            self._clean_old_dedup_records(now)
            if key in self._recent_requests and (now - self._recent_requests[key]) < self._dedup_window_sec:
                return True
            self._recent_requests[key] = now
            return False

    def _record_trace(
        self,
        *,
        request: LLMRequest,
        mode: str,
        selected_provider: str,
        selected_model: str,
        local_start: Optional[float],
        local_end: Optional[float],
        fallback_trigger: str,
        gemini_invoked: bool,
        gemini_status: str,
        final_provider: str,
        total_latency_ms: float,
    ) -> Dict[str, Any]:
        """Records sanitized per-request routing telemetry (zero keys or prompt content)."""
        trace = {
            "request_id": request.request_id,
            "mode": mode,
            "selected_provider": selected_provider,
            "selected_model": selected_model,
            "selection_reason": request.selection_reason or "configured_primary_provider",
            "local_start": _utc_iso(local_start),
            "local_end": _utc_iso(local_end),
            "fallback_trigger": fallback_trigger or "none",
            "gemini_invoked": bool(gemini_invoked),
            "gemini_status": gemini_status,
            "final_provider": final_provider,
            "total_latency_ms": round(float(total_latency_ms), 2),
        }
        with self._lock:
            self._recent_traces.append(trace)
        try:
            provider_telemetry_logger.info("provider_telemetry %s", json.dumps(trace, sort_keys=True))
        except Exception:
            pass
        return trace

    def generate(self, request: LLMRequest) -> LLMResponse:
        """
        Executes a completion request adhering strictly to the production strategy:
        1. Attempt primary provider (Ollama by default).
        2. If unavailable, overloaded, or timing out, safely attempt fallback provider (Gemini)
           ONLY IF permitted by cloud privacy policy (LOCAL_ONLY_MODE / PRIVACY_MODE != HIGH).
        3. If both fail, return a structured, transparent service-unavailable response.
        """
        self.total_turns += 1

        primary = self.get_provider(self.primary_provider_name)
        cloud_permitted = self.is_cloud_fallback_permitted()
        fallback = self.get_provider(self.fallback_provider_name) if cloud_permitted else None

        primary_failed = False
        primary_err_cat = FailureCategory.NONE
        primary_err_msg = ""
        start_time = time.time()
        local_start: Optional[float] = None
        local_end: Optional[float] = None
        gemini_invoked = False
        gemini_status = "not_invoked"
        fallback_trigger = "none"
        selected_model = request.model or getattr(primary, "default_model", None) or getattr(settings, "MODEL_DEFAULT", "unknown")

        # -------------------------------------------------------------
        # STEP 1: ATTEMPT PRIMARY PROVIDER
        # -------------------------------------------------------------
        if primary:
            # Check circuit breaker
            if hasattr(primary, "circuit_breaker") and not primary.circuit_breaker.allow_request():
                primary_failed = True
                primary_err_cat = FailureCategory.CIRCUIT_OPEN
                primary_err_msg = f"{self.primary_provider_name} circuit breaker is OPEN."
                fallback_trigger = f"primary_{self.primary_provider_name}_{primary_err_cat.value}"
            else:
                local_start = time.time()
                resp = primary.generate(request)
                local_end = time.time()
                if resp.success and resp.text.strip():
                    self.primary_successes += 1
                    self.last_active_provider = self.primary_provider_name
                    resp.is_mock = getattr(primary, "is_mock", False)
                    trace = self._record_trace(
                        request=request,
                        mode="generate",
                        selected_provider=self.primary_provider_name,
                        selected_model=resp.model or selected_model,
                        local_start=local_start,
                        local_end=local_end,
                        fallback_trigger="none",
                        gemini_invoked=(self.primary_provider_name == "gemini"),
                        gemini_status="success" if self.primary_provider_name == "gemini" else "not_invoked",
                        final_provider=resp.provider,
                        total_latency_ms=(time.time() - start_time) * 1000.0,
                    )
                    resp.telemetry = trace
                    return resp
                else:
                    primary_failed = True
                    primary_err_cat = resp.error_category
                    primary_err_msg = resp.error_message or "Unknown primary failure"
                    fallback_trigger = f"primary_{self.primary_provider_name}_{primary_err_cat.value}"
        else:
            primary_failed = True
            primary_err_cat = FailureCategory.BAD_REQUEST
            primary_err_msg = f"Configured primary provider '{self.primary_provider_name}' not found."
            fallback_trigger = f"primary_{self.primary_provider_name}_{primary_err_cat.value}"

        # -------------------------------------------------------------
        # STEP 2: ATTEMPT FALLBACK PROVIDER (If permitted by privacy policy)
        # -------------------------------------------------------------
        if primary_failed and cloud_permitted and fallback and fallback.provider_name != self.primary_provider_name:
            if hasattr(fallback, "circuit_breaker") and not fallback.circuit_breaker.allow_request():
                fallback_err_cat = FailureCategory.CIRCUIT_OPEN
                fallback_err_msg = f"{fallback.provider_name} circuit breaker is OPEN."
                if fallback.provider_name == "gemini":
                    gemini_status = FailureCategory.CIRCUIT_OPEN.value
            else:
                gemini_invoked = (fallback.provider_name == "gemini")
                fallback_resp = fallback.generate(request)
                if fallback_resp.success and fallback_resp.text.strip():
                    self.fallback_successes += 1
                    self.last_active_provider = fallback.provider_name
                    fallback_resp.fallback_triggered = True
                    fallback_resp.fallback_reason = fallback_trigger
                    fallback_resp.is_mock = getattr(fallback, "is_mock", False)
                    trace = self._record_trace(
                        request=request,
                        mode="generate",
                        selected_provider=self.primary_provider_name,
                        selected_model=fallback_resp.model or selected_model,
                        local_start=local_start,
                        local_end=local_end,
                        fallback_trigger=fallback_trigger,
                        gemini_invoked=gemini_invoked,
                        gemini_status="success" if gemini_invoked else "not_invoked",
                        final_provider=fallback_resp.provider,
                        total_latency_ms=(time.time() - start_time) * 1000.0,
                    )
                    fallback_resp.telemetry = trace
                    return fallback_resp
                else:
                    fallback_err_cat = fallback_resp.error_category
                    fallback_err_msg = fallback_resp.error_message or "Unknown fallback failure"
                    if gemini_invoked:
                        gemini_status = fallback_err_cat.value if isinstance(fallback_err_cat, FailureCategory) else str(fallback_err_cat)
        else:
            fallback_err_cat = FailureCategory.NONE
            fallback_err_msg = "Fallback disabled by configuration or privacy policy"

        # -------------------------------------------------------------
        # STEP 3: TRANSPARENT SERVICE-UNAVAILABLE DISCLOSURE (NO SENSITIVE LEAKS)
        # -------------------------------------------------------------
        self.total_failures += 1
        duration_ms = (time.time() - start_time) * 1000

        # Construct honest, clear error explanation without raw socket errnos or endpoints
        if not cloud_permitted:
            transparent_msg = (
                f"I am currently unable to reach my local intelligence services [{primary_err_cat.value}]. "
                "Cloud fallback is disabled by your privacy configuration (LOCAL_ONLY_MODE=true or PRIVACY_MODE=HIGH). "
                "Zero data was transmitted externally. Please ensure your local model engine is running."
            )
        else:
            transparent_msg = (
                f"I am currently unable to reach my intelligence services. "
                f"Primary engine ({self.primary_provider_name}) reported: [{primary_err_cat.value}]. "
            )
            if fallback:
                transparent_msg += f"Cloud fallback ({fallback.provider_name}) reported: [{fallback_err_cat.value}]. "
            transparent_msg += "Please verify that your local model daemon or cloud API credentials are valid and active."

        trace = self._record_trace(
            request=request,
            mode="generate",
            selected_provider=self.primary_provider_name,
            selected_model=selected_model,
            local_start=local_start,
            local_end=local_end,
            fallback_trigger=fallback_trigger,
            gemini_invoked=gemini_invoked,
            gemini_status=gemini_status,
            final_provider="none",
            total_latency_ms=duration_ms,
        )

        return LLMResponse(
            text=transparent_msg,
            provider="none",
            model="unavailable",
            request_id=request.request_id,
            latency_ms=duration_ms,
            success=False,
            is_mock=False,
            fallback_triggered=primary_failed,
            fallback_reason=fallback_trigger,
            error_category=primary_err_cat,
            error_message=f"Primary: {primary_err_cat.value}; Fallback: {fallback_err_cat.value}",
            telemetry=trace,
        )

    @staticmethod
    def _sanitize_provider_error(err: Exception) -> str:
        """Converts raw provider exceptions into safe short reasons without URLs, keys, or socket details."""
        msg = str(err or "").strip()
        lower = msg.lower()
        if "429" in lower or "quota" in lower or "rate limit" in lower:
            return "quota/rate limit exceeded (HTTP 429)"
        if "circuit breaker" in lower or "circuit" in lower and "open" in lower:
            return "circuit breaker open"
        if "not configured" in lower or "api key" in lower or "401" in lower or "403" in lower:
            return "authentication/configuration error"
        if "timed out" in lower or "timeout" in lower:
            return "request timed out"
        if any(tok in lower for tok in ("getaddrinfo", "errno", "winerror", "connect", "unreachable", "offline")):
            return "service offline or unreachable"
        if any(tok in lower for tok in ("http://", "https://", "{", "key=")):
            return "provider request failed"
        return msg[:140] if msg else "provider unavailable"

    def stream(self, request: LLMRequest) -> Generator[str, None, None]:
        """
        Streams completion tokens, transparently failing over to fallback
        if the primary provider connection fails before streaming begins,
        while enforcing circuit breakers on both primary and fallback.
        """
        primary = self.get_provider(self.primary_provider_name)
        cloud_permitted = self.is_cloud_fallback_permitted()
        fallback = self.get_provider(self.fallback_provider_name) if cloud_permitted else None

        reasons: list[str] = []
        start_time = time.time()
        local_start: Optional[float] = None
        local_end: Optional[float] = None
        gemini_invoked = False
        gemini_status = "not_invoked"
        fallback_trigger = "none"
        selected_model = request.model or getattr(primary, "default_model", None) or getattr(settings, "MODEL_DEFAULT", "unknown")

        # Check if primary is viable
        primary_cb = getattr(primary, "circuit_breaker", None) if primary else None
        primary_usable = bool(primary and (not primary_cb or primary_cb.allow_request()))

        if primary_usable:
            before_failures = getattr(primary_cb, "consecutive_failures", 0)
            primary_yielded = False
            local_start = time.time()
            try:
                self.last_active_provider = self.primary_provider_name
                for chunk in primary.stream(request):
                    primary_yielded = True
                    yield chunk
                local_end = time.time()
                self._record_trace(
                    request=request,
                    mode="stream",
                    selected_provider=self.primary_provider_name,
                    selected_model=selected_model,
                    local_start=local_start,
                    local_end=local_end,
                    fallback_trigger="none",
                    gemini_invoked=(self.primary_provider_name == "gemini"),
                    gemini_status="success" if self.primary_provider_name == "gemini" else "not_invoked",
                    final_provider=self.primary_provider_name,
                    total_latency_ms=(time.time() - start_time) * 1000.0,
                )
                return
            except Exception as stream_err:
                local_end = time.time()
                if primary_cb and getattr(primary_cb, "consecutive_failures", 0) == before_failures:
                    primary_cb.record_failure()
                sanitized = self._sanitize_provider_error(stream_err)
                fallback_trigger = f"primary_{self.primary_provider_name}_{sanitized}"
                reasons.append(f"{self.primary_provider_name}: {sanitized}")
                if primary_yielded:
                    self._record_trace(
                        request=request,
                        mode="stream",
                        selected_provider=self.primary_provider_name,
                        selected_model=selected_model,
                        local_start=local_start,
                        local_end=local_end,
                        fallback_trigger=fallback_trigger,
                        gemini_invoked=False,
                        gemini_status="not_invoked",
                        final_provider="none",
                        total_latency_ms=(time.time() - start_time) * 1000.0,
                    )
                    raise RuntimeError(f"Primary stream interrupted ({sanitized}).")
        elif primary:
            fallback_trigger = f"primary_{self.primary_provider_name}_circuit_open"
            reasons.append(f"{self.primary_provider_name}: circuit breaker open")

        # If primary stream failed before yielding or circuit is open, fail over to fallback if permitted
        if cloud_permitted and fallback and fallback.provider_name != self.primary_provider_name:
            fallback_cb = getattr(fallback, "circuit_breaker", None)
            fallback_usable = not fallback_cb or fallback_cb.allow_request()
            if fallback_usable:
                before_fb_failures = getattr(fallback_cb, "consecutive_failures", 0)
                fallback_yielded = False
                gemini_invoked = (fallback.provider_name == "gemini")
                fb_model = getattr(fallback, "default_model", None) or selected_model
                try:
                    self.last_active_provider = fallback.provider_name
                    for chunk in fallback.stream(request):
                        fallback_yielded = True
                        yield chunk
                    self._record_trace(
                        request=request,
                        mode="stream",
                        selected_provider=self.primary_provider_name,
                        selected_model=fb_model,
                        local_start=local_start,
                        local_end=local_end,
                        fallback_trigger=fallback_trigger,
                        gemini_invoked=gemini_invoked,
                        gemini_status="success" if gemini_invoked else "not_invoked",
                        final_provider=fallback.provider_name,
                        total_latency_ms=(time.time() - start_time) * 1000.0,
                    )
                    return
                except Exception as fb_err:
                    if fallback_cb and getattr(fallback_cb, "consecutive_failures", 0) == before_fb_failures:
                        fallback_cb.record_failure()
                    fb_sanitized = self._sanitize_provider_error(fb_err)
                    if gemini_invoked:
                        gemini_status = fb_sanitized
                    reasons.append(f"{fallback.provider_name}: {fb_sanitized}")
                    if fallback_yielded:
                        self._record_trace(
                            request=request,
                            mode="stream",
                            selected_provider=self.primary_provider_name,
                            selected_model=fb_model,
                            local_start=local_start,
                            local_end=local_end,
                            fallback_trigger=fallback_trigger,
                            gemini_invoked=gemini_invoked,
                            gemini_status=gemini_status,
                            final_provider="none",
                            total_latency_ms=(time.time() - start_time) * 1000.0,
                        )
                        raise RuntimeError(f"Fallback stream interrupted ({fb_sanitized}).")
            else:
                if fallback.provider_name == "gemini":
                    gemini_status = "circuit_open"
                reasons.append(f"{fallback.provider_name}: circuit breaker open")

        self._record_trace(
            request=request,
            mode="stream",
            selected_provider=self.primary_provider_name,
            selected_model=selected_model,
            local_start=local_start,
            local_end=local_end,
            fallback_trigger=fallback_trigger,
            gemini_invoked=gemini_invoked,
            gemini_status=gemini_status,
            final_provider="none",
            total_latency_ms=(time.time() - start_time) * 1000.0,
        )

        if not cloud_permitted or not self.enable_fallback or self.fallback_provider_name in ("", "none"):
            raise RuntimeError(
                "Local model engine unavailable and external cloud fallback is disabled in local-only mode."
            )
        detail = "; ".join(reasons) if reasons else "no responsive providers"
        raise RuntimeError(f"All configured streaming inference providers are unavailable ({detail}).")

    def check_all_health(self) -> Dict[str, str]:
        """Probes all providers and returns their current health states."""
        return {
            name: provider.check_health().value
            for name, provider in self.providers.items()
        }

    def get_status(self) -> Dict[str, Any]:
        """Returns comprehensive manager telemetry and circuit-breaker metrics."""
        with self._lock:
            traces = list(self._recent_traces)
        return {
            "primary_provider": self.primary_provider_name,
            "fallback_provider": self.fallback_provider_name,
            "fallback_enabled": self.enable_fallback,
            "cloud_fallback_permitted": self.is_cloud_fallback_permitted(),
            "last_active_provider": self.last_active_provider,
            "total_turns": self.total_turns,
            "primary_successes": self.primary_successes,
            "fallback_successes": self.fallback_successes,
            "total_failures": self.total_failures,
            "recent_traces": traces,
            "providers": {
                name: {
                    **provider.get_status(),
                    "circuit_breaker": provider.circuit_breaker.get_status() if hasattr(provider, "circuit_breaker") else None
                }
                for name, provider in self.providers.items()
            }
        }


# Global singleton instance
provider_manager = LLMProviderManager()

