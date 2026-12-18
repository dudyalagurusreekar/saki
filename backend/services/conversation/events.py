"""
Saki Versioned Conversation Event Contract (Phase 3.3)
======================================================
Defines the authoritative, structured event model across text, streaming text,
and voice turns, ensuring 100% backward compatibility with existing SSE consumers
while providing a rigorous, versioned event contract.
"""

import time
import json
import uuid
from enum import Enum
from typing import Dict, Any, Optional
from dataclasses import dataclass, field

SCHEMA_VERSION = "3.3.0"


class ConversationEventType(str, Enum):
    TURN_STARTED = "turn.started"
    ASSISTANT_THINKING = "assistant.thinking"
    ASSISTANT_TEXT_DELTA = "assistant.text.delta"
    ASSISTANT_TEXT_COMPLETED = "assistant.text.completed"
    ASSISTANT_BEHAVIOR = "assistant.behavior"
    ASSISTANT_EXPRESSION = "assistant.expression"
    ASSISTANT_AUDIO_STARTED = "assistant.audio.started"
    ASSISTANT_AUDIO_CHUNK = "assistant.audio.chunk"
    ASSISTANT_AUDIO_COMPLETED = "assistant.audio.completed"
    ASSISTANT_AUDIO_INTERRUPTED = "assistant.audio.interrupted"
    ASSISTANT_VISEME_STARTED = "assistant.viseme.started"
    ASSISTANT_VISEME_FRAME = "assistant.viseme.frame"
    ASSISTANT_VISEME_COMPLETED = "assistant.viseme.completed"
    CLOUD_CONSENT_REQUIRED = "assistant.consent.required"
    TURN_COMPLETED = "turn.completed"
    TURN_INTERRUPTED = "turn.interrupted"
    TURN_FAILED = "turn.failed"


# Legacy event type mapping for backward-compatible SSE transport
LEGACY_SSE_MAP: Dict[ConversationEventType, str] = {
    ConversationEventType.TURN_STARTED: "state_change",
    ConversationEventType.ASSISTANT_THINKING: "state_change",
    ConversationEventType.ASSISTANT_TEXT_DELTA: "token",
    ConversationEventType.ASSISTANT_TEXT_COMPLETED: "status",
    ConversationEventType.ASSISTANT_BEHAVIOR: "assistant.behavior",
    ConversationEventType.ASSISTANT_EXPRESSION: "assistant.expression",
    ConversationEventType.ASSISTANT_AUDIO_STARTED: "audio_started",
    ConversationEventType.ASSISTANT_AUDIO_CHUNK: "audio_chunk",
    ConversationEventType.ASSISTANT_AUDIO_COMPLETED: "audio_completed",
    ConversationEventType.ASSISTANT_AUDIO_INTERRUPTED: "audio_interrupted",
    ConversationEventType.ASSISTANT_VISEME_STARTED: "viseme_started",
    ConversationEventType.ASSISTANT_VISEME_FRAME: "viseme",
    ConversationEventType.ASSISTANT_VISEME_COMPLETED: "viseme_completed",
    ConversationEventType.CLOUD_CONSENT_REQUIRED: "consent_required",
    ConversationEventType.TURN_COMPLETED: "state_change",
    ConversationEventType.TURN_INTERRUPTED: "state_change",
    ConversationEventType.TURN_FAILED: "error",
}


@dataclass
class ConversationEvent:
    """
    Structured, versioned event representing a discrete occurrence
    during a conversation turn.
    """
    event_type: ConversationEventType
    conversation_id: str
    turn_id: str
    payload: Dict[str, Any] = field(default_factory=dict)
    event_id: str = field(default_factory=lambda: f"evt_{uuid.uuid4().hex[:12]}")
    schema_version: str = SCHEMA_VERSION
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        """Returns standard serialized dictionary representation."""
        return {
            "event_id": self.event_id,
            "schema_version": self.schema_version,
            "conversation_id": self.conversation_id,
            "turn_id": self.turn_id,
            "event_type": self.event_type.value if isinstance(self.event_type, ConversationEventType) else str(self.event_type),
            "timestamp": round(self.timestamp, 4),
            "payload": self.payload,
        }

    def to_sse(self) -> str:
        """
        Serializes event into Server-Sent Events (SSE) wire format.
        Injects backward-compatible top-level properties so existing
        clients (e.g. ChatWindow.tsx) parse tokens and state changes seamlessly.
        """
        evt_type_enum = self.event_type if isinstance(self.event_type, ConversationEventType) else ConversationEventType(str(self.event_type))
        sse_channel = LEGACY_SSE_MAP.get(evt_type_enum, evt_type_enum.value)
        
        base_dict = self.to_dict()

        # Add backward-compatible top-level keys
        if evt_type_enum == ConversationEventType.ASSISTANT_TEXT_DELTA:
            delta = self.payload.get("delta", "")
            base_dict["chunk"] = delta
            base_dict["details"] = {"chunk": delta}
            # Maintain backward compatibility with clients expecting event_type="token"
            base_dict["event_type"] = "token"
        elif evt_type_enum == ConversationEventType.ASSISTANT_THINKING:
            base_dict["state"] = "THINKING"
            base_dict["activity"] = self.payload.get("activity", "Thinking...")
            if self.payload.get("detected_language"):
                base_dict["detected_language"] = self.payload.get("detected_language")
            if self.payload.get("model"):
                base_dict["selected_model"] = self.payload.get("model")
            if self.payload.get("mode"):
                base_dict["mode"] = self.payload.get("mode")
            if self.payload.get("task"):
                base_dict["task"] = self.payload.get("task")
            if self.payload.get("detected_emotion"):
                base_dict["detected_emotion"] = self.payload.get("detected_emotion")
            if "should_switch_model" in self.payload:
                base_dict["should_switch_model"] = bool(self.payload.get("should_switch_model"))
            if self.payload.get("reason"):
                base_dict["reason"] = self.payload.get("reason")
            base_dict["event_type"] = "state_change"
        elif evt_type_enum == ConversationEventType.ASSISTANT_TEXT_COMPLETED:
            base_dict["text"] = self.payload.get("text", "")
            base_dict["final_text"] = self.payload.get("text", "")
            base_dict["event_type"] = "text_completed"
        elif evt_type_enum == ConversationEventType.TURN_STARTED:
            base_dict["state"] = "PROCESSING"
            base_dict["activity"] = self.payload.get("activity", "Turn started")
            base_dict["event_type"] = "state_change"
        elif evt_type_enum == ConversationEventType.TURN_COMPLETED:
            base_dict["state"] = "COMPLETED"
            base_dict["activity"] = "Turn completed successfully"
            base_dict["event_type"] = "state_change"
        elif evt_type_enum == ConversationEventType.TURN_INTERRUPTED:
            base_dict["state"] = "IDLE"
            base_dict["activity"] = "Turn interrupted"
            base_dict["event_type"] = "state_change"
        elif evt_type_enum == ConversationEventType.TURN_FAILED:
            base_dict["state"] = "ERROR"
            base_dict["error"] = self.payload.get("error", "An error occurred during turn processing")
            base_dict["event_type"] = "error"
        elif evt_type_enum == ConversationEventType.ASSISTANT_AUDIO_CHUNK:
            base_dict["audio_base64"] = self.payload.get("audio_base64")
            base_dict["chunk_id"] = self.payload.get("chunk_id")
            base_dict["sequence_number"] = self.payload.get("sequence_number")
            base_dict["duration_seconds"] = self.payload.get("duration_seconds")
            base_dict["is_final"] = self.payload.get("is_final", False)
            base_dict["event_type"] = "audio_chunk"
        elif evt_type_enum == ConversationEventType.ASSISTANT_AUDIO_INTERRUPTED:
            base_dict["state"] = "IDLE"
            base_dict["activity"] = "Audio synthesis interrupted"
            base_dict["interrupted"] = True
            base_dict["event_type"] = "state_change"
        elif evt_type_enum == ConversationEventType.ASSISTANT_VISEME_FRAME:
            base_dict["viseme"] = self.payload.get("viseme")
            base_dict["duration"] = self.payload.get("duration")
            base_dict["start_time"] = self.payload.get("start_time")
            base_dict["blendshape_targets"] = self.payload.get("blendshape_targets", {})
            base_dict["event_type"] = "viseme"
        elif evt_type_enum == ConversationEventType.CLOUD_CONSENT_REQUIRED:
            base_dict["pending_consent"] = self.payload
            base_dict["event_type"] = "consent_required"

        return f"event: {sse_channel}\ndata: {json.dumps(base_dict)}\n\n"


def make_event(
    event_type: ConversationEventType,
    conversation_id: str,
    turn_id: str,
    payload: Optional[Dict[str, Any]] = None
) -> ConversationEvent:
    """Helper factory for instantiating structured conversation events."""
    return ConversationEvent(
        event_type=event_type,
        conversation_id=conversation_id,
        turn_id=turn_id,
        payload=payload or {}
    )

