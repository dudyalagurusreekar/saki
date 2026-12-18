"""
Saki LLM Provider Base Definitions and Data Contracts
Defines standard provider interfaces, request/response models, health states,
and failure categories for production-grade AI inference.
"""

from abc import ABC, abstractmethod
from enum import Enum
from typing import Dict, Any, List, Optional, Generator
from dataclasses import dataclass, field
import uuid
import time


class ProviderType(str, Enum):
    OLLAMA = "ollama"
    GEMINI = "gemini"
    MOCK = "mock"


class ProviderHealth(str, Enum):
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNAVAILABLE = "unavailable"


class FailureCategory(str, Enum):
    NONE = "none"
    CONNECTION_ERROR = "connection_error"
    TIMEOUT = "timeout"
    AUTHENTICATION_ERROR = "authentication_error"
    RATE_LIMIT = "rate_limit"
    BAD_REQUEST = "bad_request"
    SERVER_ERROR = "server_error"
    EMPTY_RESPONSE = "empty_response"
    MALFORMED_RESPONSE = "malformed_response"
    CIRCUIT_OPEN = "circuit_open"
    UNKNOWN = "unknown"


@dataclass
class LLMRequest:
    """Standardized input request for LLM inference."""
    prompt: str
    request_id: str = field(default_factory=lambda: f"req_{uuid.uuid4().hex[:12]}")
    idempotency_key: Optional[str] = None
    conversation_id: str = "default-session"
    system_instruction: Optional[str] = None
    conversation_history: Optional[List[Dict[str, Any]]] = None
    model: Optional[str] = None
    images: Optional[List[str]] = None
    temperature: float = 0.7
    max_tokens: Optional[int] = None
    context_window_limit: int = 8
    max_context_tokens: int = 2048
    stream: bool = False
    selection_reason: Optional[str] = None

    def get_bounded_history(self) -> List[Dict[str, Any]]:
        """
        Returns bounded history adhering to BOTH:
        1. Turn count limit (context_window_limit)
        2. Configurable token budget (max_context_tokens)
        Traverses newest turns backward to prioritize immediate conversational context.
        """
        if not self.conversation_history:
            return []

        turn_limit = max(1, self.context_window_limit * 2)
        candidates = self.conversation_history[-turn_limit:]
        
        bounded: List[Dict[str, Any]] = []
        token_accum = 0

        # Traverse backwards from newest to oldest
        for turn in reversed(candidates):
            turn_str = ""
            if isinstance(turn, dict):
                turn_str = turn.get("content", "") or f"{turn.get('user', '')} {turn.get('saki', turn.get('assistant', ''))}"
            # Standard heuristic: ~4 characters per token
            est_tokens = max(1, len(turn_str) // 4)
            if token_accum + est_tokens > self.max_context_tokens and bounded:
                break
            bounded.insert(0, turn)
            token_accum += est_tokens

        return bounded


@dataclass
class LLMResponse:
    """Standardized output response with transparent performance telemetry."""
    text: str
    provider: str
    model: str
    request_id: str
    latency_ms: float
    input_tokens: int = 0
    output_tokens: int = 0
    success: bool = True
    fallback_triggered: bool = False
    fallback_reason: Optional[str] = None
    error_category: FailureCategory = FailureCategory.NONE
    error_message: Optional[str] = None
    is_mock: bool = False
    telemetry: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        """Safe dictionary representation for logging and frontend telemetry (no secrets or socket errnos)."""
        # User/frontend-safe error description
        safe_err_desc = None
        if not self.success:
            safe_err_desc = self.error_category.value if isinstance(self.error_category, Enum) else str(self.error_category)

        return {
            "request_id": self.request_id,
            "provider": self.provider,
            "model": self.model,
            "latency_ms": round(self.latency_ms, 2),
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "success": self.success,
            "is_mock": self.is_mock,
            "fallback_triggered": self.fallback_triggered,
            "fallback_reason": self.fallback_reason,
            "error_category": self.error_category.value if isinstance(self.error_category, Enum) else str(self.error_category),
            "error_message": safe_err_desc
        }


class BaseLLMProvider(ABC):
    """Abstract base class for all AI intelligence inference providers."""

    def __init__(self, provider_name: str, is_mock: bool = False):
        self.provider_name = provider_name
        self.is_mock = is_mock
        self.health: ProviderHealth = ProviderHealth.HEALTHY
        self.last_health_check: float = 0.0
        self.total_requests: int = 0
        self.successful_requests: int = 0
        self.failed_requests: int = 0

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
        """Performs a lightweight probe to verify service availability."""
        pass

    def get_status(self) -> Dict[str, Any]:
        """Returns provider telemetry and current operational health."""
        return {
            "provider": self.provider_name,
            "health": self.health.value,
            "total_requests": self.total_requests,
            "successful_requests": self.successful_requests,
            "failed_requests": self.failed_requests,
            "success_rate": round(self.successful_requests / max(1, self.total_requests) * 100, 1)
        }

