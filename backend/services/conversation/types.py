"""
Saki Conversation Pipeline Types & Schema Mappings (Phase 3.2)
==============================================================
Standard dataclasses and conversion utilities unifying requests and results
across non-streaming text, streaming text, and voice interfaces.
"""

import uuid
import threading
from typing import Optional, List, Dict, Any
from dataclasses import dataclass, field

from backend.models.schemas import (
    ChatRequest,
    ChatResponse,
    ResponsePlanSchema,
    EvaluationResultSchema,
    SakiAwarenessSchema,
    SakiEventSchema,
    EvidenceItemSchema,
    EvidencePackageSchema,
    ResearchResultSchema
)
from backend.services.conversation.events import ConversationEvent


@dataclass
class TurnRequest:
    """Canonical internal request payload for any conversation turn."""
    user_input: str
    conversation_id: str = "default-session"
    turn_id: str = field(default_factory=lambda: f"turn_{uuid.uuid4().hex[:12]}")
    request_id: Optional[str] = None
    attachments: Optional[List[Dict[str, Any]]] = None
    language_mode: str = "AUTO"
    language_hint: Optional[str] = None
    stt_language: Optional[str] = None
    stt_language_confidence: Optional[float] = None
    asr_metadata: Optional[Dict[str, Any]] = None
    voice_mode: bool = False
    voice_name: Optional[str] = "af_heart"
    voice_speed: Optional[float] = 1.0
    is_canary: bool = False
    user_id: str = ""
    enable_tts: bool = False
    cancellation_token: Optional[threading.Event] = None
    client_id: Optional[str] = None
    broadcast_avatar_audio_visemes: bool = True
    consent_id: Optional[str] = None
    consent_action: Optional[str] = None
    consent_location: Optional[str] = None
    share_location: bool = False
    enable_cloud_consent_gate: bool = False

    def __post_init__(self):
        if not self.request_id:
            self.request_id = self.turn_id


@dataclass
class TurnResult:
    """Canonical internal result payload returned after turn completion."""
    turn_id: str
    conversation_id: str
    response_text: str
    intent: str = "chat"
    conversation_mode: str = "casual"
    selected_model: str = "phi3:latest"
    detected_language: str = "en"
    output_language: Optional[str] = None
    language_profile: Optional[Dict[str, Any]] = None
    asr_metadata: Optional[Dict[str, Any]] = None
    routing_decision: Optional[Dict[str, Any]] = None
    awareness: Optional[Dict[str, Any]] = None
    plan: Optional[Dict[str, Any]] = None
    evaluation: Optional[Dict[str, Any]] = None
    behavior_command: Optional[Dict[str, Any]] = None
    action_decision: Optional[Dict[str, Any]] = None
    evidence_items: Optional[List[Dict[str, Any]]] = None
    evidence_package: Optional[Dict[str, Any]] = None
    research_result: Optional[Dict[str, Any]] = None
    memory_admission: Optional[Dict[str, Any]] = None
    has_audio: bool = False
    audio_base64: Optional[str] = None
    audio_duration_sec: float = 0.0
    tts_latency_ms: float = 0.0
    voice_used: Optional[str] = None
    audio_chunks: List[Dict[str, Any]] = field(default_factory=list)
    viseme_frames: List[Dict[str, Any]] = field(default_factory=list)
    ttfpa_ms: float = 0.0
    events: List[ConversationEvent] = field(default_factory=list)
    capability_route: Optional[Dict[str, Any]] = None
    pending_consent: Optional[Dict[str, Any]] = None
    grounding_sources: Optional[List[Dict[str, Any]]] = None
    retrieved_at: Optional[str] = None
    success: bool = True
    error: Optional[str] = None


def chat_request_to_turn_request(req: ChatRequest, turn_id: Optional[str] = None) -> TurnRequest:
    """Converts a public ChatRequest Pydantic model into an internal TurnRequest."""
    assigned_turn_id = (
        turn_id
        or getattr(req, "turn_id", None)
        or getattr(req, "request_id", None)
        or f"turn_{uuid.uuid4().hex[:12]}"
    )
    return TurnRequest(
        user_input=req.message.strip() if req.message else "",
        conversation_id=req.conversation_id or "default-session",
        turn_id=assigned_turn_id,
        request_id=getattr(req, "request_id", None) or getattr(req, "turn_id", None) or assigned_turn_id,
        attachments=req.attachments,
        language_mode=getattr(req, "language_mode", "AUTO"),
        voice_mode=getattr(req, "is_voice_mode", False),
        voice_name=getattr(req, "voice", "af_heart"),
        voice_speed=getattr(req, "speed", 1.0),
        is_canary=getattr(req, "is_canary", False),
        user_id=getattr(req, "user_id", "") or "",
        enable_tts=getattr(req, "enable_tts", False),
        consent_id=getattr(req, "consent_id", None),
        consent_action=getattr(req, "consent_action", None),
        consent_location=getattr(req, "consent_location", None),
        share_location=bool(getattr(req, "share_location", False)),
        enable_cloud_consent_gate=bool(getattr(req, "enable_cloud_consent_gate", True)),
    )


def turn_result_to_chat_response(result: TurnResult) -> ChatResponse:
    """Maps canonical TurnResult into the public ChatResponse Pydantic schema."""
    def _to_event_schema(evt: ConversationEvent) -> SakiEventSchema:
        return SakiEventSchema(
            event_id=evt.event_id,
            event_type=evt.event_type.value,
            conversation_id=evt.conversation_id,
            request_id=evt.turn_id,
            state="COMPLETED",
            timestamp=evt.timestamp,
            details=evt.payload
        )

    plan_schema = None
    if result.plan:
        plan_schema = ResponsePlanSchema(
            goal=result.plan.get("goal", ""),
            tone=result.plan.get("tone", "warm_collaborative"),
            depth=result.plan.get("depth", "concise"),
            acknowledge_emotion=result.plan.get("acknowledge_emotion", False),
            use_humor=result.plan.get("use_humor", False),
            ask_question=result.plan.get("ask_question", False),
            technical_detail=result.plan.get("technical_detail", "low")
        )

    eval_schema = None
    if result.evaluation:
        eval_schema = EvaluationResultSchema(
            passed=result.evaluation.get("passed", True),
            score=result.evaluation.get("score", 1.0),
            persona_issues=result.evaluation.get("persona_issues", [])
        )

    evidence_items_schema = None
    if result.evidence_items:
        evidence_items_schema = [EvidenceItemSchema(**item) for item in result.evidence_items if isinstance(item, dict)]

    evidence_package_schema = None
    if result.evidence_package and isinstance(result.evidence_package, dict):
        evidence_package_schema = EvidencePackageSchema(**result.evidence_package)

    research_result_schema = None
    if result.research_result and isinstance(result.research_result, dict):
        research_result_schema = ResearchResultSchema(**result.research_result)

    return ChatResponse(
        response=result.response_text,
        intent=result.intent,
        mode=result.conversation_mode,
        routing=result.routing_decision,
        awareness=result.awareness,
        plan=plan_schema,
        evaluation=eval_schema,
        action_decision=result.action_decision,
        world_access_evidence=evidence_items_schema,
        evidence_package=evidence_package_schema,
        research_result=research_result_schema,
        memory_admission=result.memory_admission,
        behavior_command=result.behavior_command,
        has_audio=result.has_audio,
        audio_base64=result.audio_base64,
        audio_chunks=result.audio_chunks if result.audio_chunks else None,
        visemes=result.viseme_frames if result.viseme_frames else None,
        ttfpa_ms=result.ttfpa_ms if result.ttfpa_ms > 0 else None,
        tts_telemetry=(
            {
                "latency_ms": round(float(result.tts_latency_ms or 0.0), 2),
                "duration_seconds": round(float(result.audio_duration_sec or 0.0), 2),
                "voice": result.voice_used or "af_heart",
                "provider": (
                    (result.audio_chunks[-1].get("provider") if result.audio_chunks and isinstance(result.audio_chunks[-1], dict) else None)
                    or "kokoro"
                ),
                "ttfpa_ms": round(float(result.ttfpa_ms or 0.0), 2),
            }
            if (result.has_audio or float(result.tts_latency_ms or 0.0) > 0.0)
            else None
        ),
        turn_id=result.turn_id,
        request_id=result.turn_id,
        conversation_id=result.conversation_id,
        detected_language=result.detected_language,
        capability_route=result.capability_route,
        pending_consent=result.pending_consent,
        grounding_sources=result.grounding_sources,
        retrieved_at=result.retrieved_at,
        events=[_to_event_schema(e) for e in result.events],
        final_state="COMPLETED" if result.success else "ERROR",
        error=result.error
    )
