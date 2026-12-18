"""
Saki Conversation Package (Phase 3.2)
=====================================
Unified conversation execution layer.
"""

from backend.services.conversation.events import (
    ConversationEvent,
    ConversationEventType,
    make_event,
    SCHEMA_VERSION
)
from backend.services.conversation.types import (
    TurnRequest,
    TurnResult,
    chat_request_to_turn_request,
    turn_result_to_chat_response
)
from backend.services.conversation.idempotency import idempotency_manager, TurnIdempotencyManager
from backend.services.conversation.pipeline import unified_turn_pipeline, UnifiedTurnPipeline, CANONICAL_ACTIONS

__all__ = [
    "ConversationEvent",
    "ConversationEventType",
    "make_event",
    "SCHEMA_VERSION",
    "TurnRequest",
    "TurnResult",
    "chat_request_to_turn_request",
    "turn_result_to_chat_response",
    "idempotency_manager",
    "TurnIdempotencyManager",
    "unified_turn_pipeline",
    "UnifiedTurnPipeline",
    "CANONICAL_ACTIONS"
]

