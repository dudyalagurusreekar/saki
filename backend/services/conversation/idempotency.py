"""
Saki Conversation Turn Idempotency Manager (Phase 3.2)
======================================================
Ensures safe request-level deduplication, in-flight locking, and response caching
without suppressing legitimate sequential turns across text, stream, and voice.
"""

import time
import threading
from typing import Dict, Any, Optional, Tuple
from backend.services.conversation.types import TurnResult


class TurnIdempotencyManager:
    """Thread-safe idempotency and concurrency gate for conversation turns."""

    def __init__(self, ttl_seconds: float = 300.0):
        self._lock = threading.Lock()
        self._in_flight: Dict[str, float] = {}  # key -> start_timestamp
        self._completed_cache: Dict[str, Tuple[float, TurnResult]] = {}  # key -> (completion_time, TurnResult)
        self._ttl_seconds = ttl_seconds

    def _make_key(self, conv_id: str, turn_id: str) -> str:
        return f"{conv_id}::{turn_id}"

    def register_turn(self, conv_id: str, turn_id: str) -> bool:
        """
        Attempts to register a turn for execution.
        Returns True if accepted.
        Returns False if already in flight or recently completed (duplicate).
        """
        if not turn_id:
            return True
        key = self._make_key(conv_id, turn_id)
        now = time.time()
        with self._lock:
            # Purge expired entries
            expired = [k for k, (ts, _) in self._completed_cache.items() if now - ts > self._ttl_seconds]
            for k in expired:
                del self._completed_cache[k]

            # In-flight check
            if key in self._in_flight:
                return False

            # Cache check
            if key in self._completed_cache:
                return False

            self._in_flight[key] = now
            return True

    def get_cached_result(self, conv_id: str, turn_id: str) -> Optional[TurnResult]:
        """Retrieves cached TurnResult if available."""
        if not turn_id:
            return None
        key = self._make_key(conv_id, turn_id)
        with self._lock:
            if key in self._completed_cache:
                _, res = self._completed_cache[key]
                return res
            return None

    def complete_turn(self, conv_id: str, turn_id: str, result: TurnResult):
        """Marks turn as completed and caches the result."""
        if not turn_id:
            return
        key = self._make_key(conv_id, turn_id)
        now = time.time()
        with self._lock:
            if key in self._in_flight:
                del self._in_flight[key]
            self._completed_cache[key] = (now, result)

    def release_turn(self, conv_id: str, turn_id: str):
        """Releases lock on turn error or cancellation."""
        if not turn_id:
            return
        key = self._make_key(conv_id, turn_id)
        with self._lock:
            if key in self._in_flight:
                del self._in_flight[key]

    def clear(self):
        """Resets all idempotency state (useful for test isolation)."""
        with self._lock:
            self._in_flight.clear()
            self._completed_cache.clear()


# Global singleton instance
idempotency_manager = TurnIdempotencyManager()

