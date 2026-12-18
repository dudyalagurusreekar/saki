"""
Thread-safe Circuit Breaker for LLM Inference Providers
Prevents continuous connection hammering when a local or remote service is down,
enabling instantaneous failover to secondary providers.
"""

import time
import threading
from enum import Enum
from typing import Optional, Dict, Any


class CircuitState(str, Enum):
    CLOSED = "closed"        # Normal operation: requests pass through
    OPEN = "open"            # Failing: fast-fails immediately without network attempt
    HALF_OPEN = "half_open"  # Testing: allows 1 canary request to see if provider recovered


class CircuitBreaker:
    """
    Stateful circuit breaker tracking consecutive failures and recovery timeouts.
    """

    def __init__(
        self,
        failure_threshold: int = 3,
        recovery_timeout_sec: float = 30.0,
        name: str = "CircuitBreaker"
    ):
        self.name = name
        self.failure_threshold = failure_threshold
        self.recovery_timeout_sec = recovery_timeout_sec
        self.state: CircuitState = CircuitState.CLOSED
        self.consecutive_failures: int = 0
        self.last_failure_time: float = 0.0
        self.total_trips: int = 0
        self._lock = threading.Lock()

    def allow_request(self) -> bool:
        """Determines whether a request should be attempted or fast-failed."""
        with self._lock:
            now = time.time()
            if self.state == CircuitState.OPEN:
                if now - self.last_failure_time >= self.recovery_timeout_sec:
                    self.state = CircuitState.HALF_OPEN
                    return True
                return False
            return True

    def record_success(self) -> None:
        """Records a successful response and resets failure counters."""
        with self._lock:
            self.consecutive_failures = 0
            self.state = CircuitState.CLOSED

    def record_failure(self) -> None:
        """Records a failed attempt and trips the circuit if threshold is reached."""
        with self._lock:
            self.consecutive_failures += 1
            self.last_failure_time = time.time()
            if self.consecutive_failures >= self.failure_threshold:
                if self.state != CircuitState.OPEN:
                    self.total_trips += 1
                self.state = CircuitState.OPEN

    def reset(self) -> None:
        """Forces the circuit breaker back into a closed state."""
        with self._lock:
            self.state = CircuitState.CLOSED
            self.consecutive_failures = 0
            self.last_failure_time = 0.0

    def get_status(self) -> Dict[str, Any]:
        """Returns circuit state telemetry."""
        with self._lock:
            now = time.time()
            remaining_cooldown = max(0.0, self.recovery_timeout_sec - (now - self.last_failure_time)) if self.state == CircuitState.OPEN else 0.0
            return {
                "name": self.name,
                "state": self.state.value,
                "consecutive_failures": self.consecutive_failures,
                "total_trips": self.total_trips,
                "remaining_cooldown_sec": round(remaining_cooldown, 1)
            }

