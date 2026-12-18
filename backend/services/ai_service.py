"""
Saki AI Service - Unified Intelligence Orchestrator Interface
Routes all reasoning requests through the resilient LLMProviderManager,
providing transparent fallback between local Ollama and Google Gemini.
"""

import os
import re
import base64
import time
from typing import Generator, Optional, List, Union, Dict, Any

from backend.core.config import settings
from backend.services.resource_manager import resource_manager, ResourceState
from backend.services.model_manager import model_manager
from backend.services.providers import (
    provider_manager,
    LLMRequest,
    LLMResponse,
    ProviderType,
    FailureCategory
)


def call_model(
    prompt: str, 
    model: Optional[str] = None, 
    keep_alive: Optional[str] = None,
    images: Optional[list] = None,
    system_instruction: Optional[str] = None,
    conversation_history: Optional[List[Dict[str, str]]] = None,
    conversation_id: str = "default-session",
    _is_retry: bool = False
) -> str:
    """
    Executes a single non-streaming completion call using the unified Provider Manager.
    Primary: Local Ollama (when healthy)
    Fallback: Cloud Gemini (when Ollama is unavailable/overloaded/timing out)
    Failure: Transparent service-unavailable response disclosing exact provider status.
    """
    model = model or settings.MODEL_DEFAULT
    request = LLMRequest(
        prompt=prompt,
        model=model,
        images=images,
        system_instruction=system_instruction,
        conversation_history=conversation_history,
        conversation_id=conversation_id
    )

    response = provider_manager.generate(request)

    # Telemetry registration in model_manager
    try:
        duration_s = max(0.001, response.latency_ms / 1000.0)
        tok_per_sec = response.output_tokens / duration_s if response.output_tokens > 0 else 0.0
        model_manager.record_telemetry(
            model=response.model or model,
            mode=f"direct_call_{response.provider}",
            latency_ms=response.latency_ms,
            first_token_latency=duration_s * 0.35,
            tokens_per_second=tok_per_sec,
            input_tokens=response.input_tokens,
            output_tokens=response.output_tokens
        )
    except Exception:
        pass

    return response.text


def call_model_structured(request: LLMRequest) -> LLMResponse:
    """
    Executes a completion request and returns the structured LLMResponse object
    containing text, provider, model, latency_ms, tokens, and fallback telemetry.
    """
    response = provider_manager.generate(request)

    try:
        duration_s = max(0.001, response.latency_ms / 1000.0)
        tok_per_sec = response.output_tokens / duration_s if response.output_tokens > 0 else 0.0
        model_manager.record_telemetry(
            model=response.model or request.model or settings.MODEL_DEFAULT,
            mode=f"structured_{response.provider}",
            latency_ms=response.latency_ms,
            first_token_latency=duration_s * 0.35,
            tokens_per_second=tok_per_sec,
            input_tokens=response.input_tokens,
            output_tokens=response.output_tokens
        )
    except Exception:
        pass

    return response


def call_model_with(model: str, prompt: str, keep_alive: Optional[str] = None) -> str:
    """Helper wrapper for calling with a specific model name."""
    return call_model(prompt, model=model, keep_alive=keep_alive)


STREAM_ERROR_PREFIX = "Inference engine stream error: "


def _sanitize_stream_error(err: Exception) -> str:
    """Converts stream exceptions into safe user-facing outage messages without leaks."""
    msg = str(err or "").strip()
    api_key = getattr(settings, "GEMINI_API_KEY", "") or ""
    if api_key and api_key in msg:
        msg = msg.replace(api_key, "[REDACTED]")
    lower = msg.lower()
    msg = re.sub(r"https?://\S+", "[redacted-url]", msg)
    msg = re.sub(r"key=[^&\s]+", "key=[redacted]", msg)
    if any(tok in lower for tok in ("getaddrinfo", "winerror", "errno", "aistudio.google.com", "googleapis.com")):
        if "429" in lower or "quota" in lower:
            return "Local AI engine is offline and cloud backup quota is exceeded (HTTP 429)."
        return "Unable to reach local or cloud AI engines right now. Please ensure Ollama is running or check your network connection."
    if "{" in msg and "}" in msg:
        if "429" in lower or "quota" in lower:
            return "Cloud backup quota or rate limit exceeded (HTTP 429)."
        return "AI inference provider returned an error response."
    return msg or "No responsive AI inference provider is currently available."


def is_inference_error_message(text: str) -> bool:
    """Returns True when text represents a sanitized infrastructure inference outage."""
    if not text:
        return False
    return text.strip().startswith(STREAM_ERROR_PREFIX)


def stream_model(
    prompt: str, 
    model: Optional[str] = None, 
    images: Optional[List[Union[str, bytes]]] = None, 
    system_instruction: Optional[str] = None,
    conversation_history: Optional[List[Dict[str, Any]]] = None,
    conversation_id: Optional[str] = None,
    request_id: Optional[str] = None,
    selection_reason: Optional[str] = None,
) -> Generator[str, None, None]:
    """
    Streams generation tokens from the configured primary/fallback provider
    through LLMProviderManager.
    """
    model = model or settings.MODEL_DEFAULT
    req_kwargs: Dict[str, Any] = {
        "prompt": prompt,
        "model": model,
        "images": images,
        "system_instruction": system_instruction,
        "conversation_history": conversation_history,
        "conversation_id": conversation_id or "default-session",
        "stream": True,
        "selection_reason": selection_reason,
    }
    if request_id:
        req_kwargs["request_id"] = request_id
    request = LLMRequest(**req_kwargs)

    try:
        for chunk in provider_manager.stream(request):
            yield chunk
    except Exception as e:
        yield f"{STREAM_ERROR_PREFIX}{_sanitize_stream_error(e)}"


def unload_model(model_name: str) -> bool:
    """Instructs model_manager to unload a local model from VRAM/RAM."""
    return model_manager.unload_model(model_name)
