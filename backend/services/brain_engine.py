"""
Unified Saki Brain Turn Engine (Sprint 1)
Authoritative central pipeline executing all Text, Voice, Image, and Multimodal turns.

Pipeline sequence:
TEXT / VOICE / IMAGE 
  → Input Normalizer 
  → Conversation Context 
  → Emotion/Support Analysis 
  → Language Analysis 
  → Relevant Memory 
  → Task/Capability Classification 
  → Existing Orchestrator 
  → Specialist Model 
  → Response Quality Check 
  → Unified Response 
  → Chat Display 
  → TTS when voice mode is active 
  → Core Events
"""

import os
import re
import time
import uuid
import base64
import threading
import traceback
from typing import Optional, List, Dict, Any, Union

from backend.core.config import settings
from backend.models.schemas import (
    ChatRequest,
    ChatResponse,
    UnifiedTurnRequestSchema,
    ResponsePlanSchema,
    EvaluationResultSchema,
    SakiAwarenessSchema,
    EvidenceItemSchema,
    EvidencePackageSchema,
    ResearchResultSchema,
    BrowserObservationSchema,
    ComputerObservationSchema,
    DevelopmentTaskSchema,
    GitGitHubTelemetrySchema,
    SakiTaskSchema,
    PersonalContextTelemetrySchema,
    UnifiedKnowledgePackageSchema,
    KnowledgeCandidateSchema,
    FusedKnowledgePackageSchema,
    FusedClaimSchema,
    SourceConflictSchema,
    KnowledgeGraphPackageSchema,
    KnowledgeNodeSchema,
    KnowledgeEdgeSchema,
    WebIntelligenceTelemetrySchema,
    AdaptiveIntelligenceTelemetrySchema,
    WorkflowTelemetrySchema,
    SakiEventSchema
)

from brain.schemas import UnifiedTurnRequest, NormalizedRequest, InputType
from brain.request_normalizer import normalize_request
from backend.core.events import SakiState, SakiEventType, SakiEvent
from backend.services.event_system import event_manager, saki_event_manager
from backend.services.ai_service import call_model, call_model_structured
from backend.services.providers import LLMRequest
from backend.services.orchestrator import SakiModelOrchestrator, RoutingDecision
from backend.services.emotional_intelligence import SakiAwareness
from backend.services.memory_service import build_smart_memory_context, load_memory, update_memory
from backend.services.response_planner import plan_response, ResponsePlan
from backend.services.response_evaluator import evaluate_response, clean_speaker_tags
from backend.services.learning_service import detect_user_correction
from backend.services.search_service import safe_search
from backend.services.model_manager import model_manager
from backend.services.tts_service import tts_service
from backend.services.vision_service import vision_service
from backend.services.multilingual_service import multilingual_service, LanguageProfile
from backend.services.translation_service import translation_service
from backend.core.config import settings
from backend.core.saki_persona import build_saki_system_prompt, format_prompt_for_model
from backend.routes.chat import (
    _load_conversations_data,
    _save_conversations_data,
    append_message_to_conversation,
    get_attachment_context,
    format_history_context,
    build_orchestrated_prompt
)


# -------------------------------------------------------------
# 1. TURN DEDUPLICATOR & CONCURRENCY GUARD
# -------------------------------------------------------------
class TurnDeduplicator:
    """
    Thread-safe registry tracking active and completed turn IDs.
    Prevents duplicate submissions, duplicate assistant messages,
    stale TTS callbacks, and concurrent duplicate turns.
    """
    def __init__(self, ttl_seconds: float = 300.0):
        self._lock = threading.Lock()
        self._in_flight: Dict[str, float] = {}             # turn_key -> start_time
        self._completed_cache: Dict[str, Any] = {}         # turn_key -> (timestamp, ChatResponse)
        self._ttl_seconds = ttl_seconds

    def _make_key(self, conv_id: str, turn_id: str) -> str:
        return f"{conv_id}::{turn_id}"

    def register_turn(self, conv_id: str, turn_id: str) -> bool:
        """
        Attempts to register a new turn.
        Returns True if turn is accepted (not duplicate).
        Returns False if turn is already in-flight or recently processed.
        """
        if not turn_id:
            return True
        key = self._make_key(conv_id, turn_id)
        now = time.time()
        with self._lock:
            # Purge expired cache entries
            expired = [k for k, (ts, _) in self._completed_cache.items() if now - ts > self._ttl_seconds]
            for k in expired:
                del self._completed_cache[k]

            # If already in flight, reject duplicate submission
            if key in self._in_flight:
                return False

            # If already completed recently, check cache
            if key in self._completed_cache:
                return False

            self._in_flight[key] = now
            return True

    def get_cached_response(self, conv_id: str, turn_id: str) -> Optional[ChatResponse]:
        """Returns cached ChatResponse for a previously completed turn ID."""
        if not turn_id:
            return None
        key = self._make_key(conv_id, turn_id)
        with self._lock:
            if key in self._completed_cache:
                _, resp = self._completed_cache[key]
                return resp
            return None

    def complete_turn(self, conv_id: str, turn_id: str, response: ChatResponse):
        """Marks turn as completed and caches response."""
        if not turn_id:
            return
        key = self._make_key(conv_id, turn_id)
        now = time.time()
        with self._lock:
            if key in self._in_flight:
                del self._in_flight[key]
            self._completed_cache[key] = (now, response)

    def release_turn(self, conv_id: str, turn_id: str):
        """Releases an in-flight turn lock on error."""
        if not turn_id:
            return
        key = self._make_key(conv_id, turn_id)
        with self._lock:
            if key in self._in_flight:
                del self._in_flight[key]


turn_deduplicator = TurnDeduplicator()


# -------------------------------------------------------------
# 2. UNIFIED SAKI BRAIN TURN ENGINE
# -------------------------------------------------------------
class UnifiedBrainEngine:
    """
    Unified Saki Brain Execution Pipeline.
    Guarantees all inputs (Text, Voice, Image, Multimodal) flow through
    the identical brain pipeline, sharing memory, persona, emotional state,
    orchestrator routing, and response schemas.
    """

    @staticmethod
    def execute_turn(
        req_input: Union[ChatRequest, UnifiedTurnRequest, UnifiedTurnRequestSchema, Dict[str, Any]],
        override_turn_id: Optional[str] = None
    ) -> ChatResponse:
        """
        Executes a turn via the authoritative UnifiedTurnPipeline.
        Ensures 100% logic and behavior planning consistency between streaming and non-streaming turns.
        """
        norm_req: NormalizedRequest = normalize_request(req_input)
        
        conv_id = (
            getattr(req_input, "conversation_id", None) 
            or (req_input.get("conversation_id") if isinstance(req_input, dict) else None)
            or "default-session"
        )
        turn_id = (
            override_turn_id 
            or getattr(req_input, "turn_id", None) 
            or (req_input.get("turn_id") if isinstance(req_input, dict) else None)
            or norm_req.turn_id 
            or f"turn_{norm_req.id[:12]}"
        )
        req_id = norm_req.id
        input_type_enum = norm_req.input_type
        input_type_str = input_type_enum.value if hasattr(input_type_enum, "value") else str(input_type_enum)
        
        enable_tts = bool(
            getattr(req_input, "enable_tts", False) 
            or (req_input.get("enable_tts") if isinstance(req_input, dict) else False)
            or getattr(req_input, "is_voice_mode", False)
            or (req_input.get("is_voice_mode") if isinstance(req_input, dict) else False)
            or input_type_str == "VOICE"
        )
        is_voice_mode = bool(
            getattr(req_input, "is_voice_mode", False)
            or (req_input.get("is_voice_mode") if isinstance(req_input, dict) else False)
            or input_type_str == "VOICE"
        )
        voice_override = (
            getattr(req_input, "voice", None) 
            or (req_input.get("voice") if isinstance(req_input, dict) else None)
        )
        speed_override = (
            getattr(req_input, "speed", None) 
            or (req_input.get("speed") if isinstance(req_input, dict) else None)
        )
        is_canary = getattr(req_input, "is_canary", False) or conv_id.startswith(tuple(settings.CANARY_SESSION_PREFIXES))
        user_id = getattr(req_input, "user_id", "") or ""

        from backend.services.conversation import (
            unified_turn_pipeline,
            TurnRequest,
            turn_result_to_chat_response
        )

        voice_meta = (
            getattr(req_input, "voice_metadata", None)
            or (req_input.get("voice_metadata") if isinstance(req_input, dict) else None)
            or {}
        )
        raw_lang_hint = (
            getattr(req_input, "language_hint", None)
            or (req_input.get("language_hint") if isinstance(req_input, dict) else None)
            or getattr(norm_req, "language", None)
        )
        stt_lang = (
            voice_meta.get("stt_language") if isinstance(voice_meta, dict) else None
        ) or raw_lang_hint
        stt_lang_conf = (
            voice_meta.get("stt_language_confidence") if isinstance(voice_meta, dict) else None
        )
        asr_meta = (
            voice_meta.get("asr_metadata") if isinstance(voice_meta, dict) else None
        ) or (dict(voice_meta) if isinstance(voice_meta, dict) and voice_meta else None)

        turn_req = TurnRequest(
            user_input=norm_req.query,
            conversation_id=conv_id,
            turn_id=turn_id,
            request_id=req_id,
            attachments=norm_req.attachments,
            language_mode=getattr(norm_req, "language_mode", None) or getattr(req_input, "language_mode", None) or "AUTO",
            language_hint=raw_lang_hint,
            stt_language=stt_lang,
            stt_language_confidence=stt_lang_conf,
            asr_metadata=asr_meta,
            voice_mode=is_voice_mode,
            voice_name=voice_override or "af_heart",
            voice_speed=speed_override or 1.0,
            is_canary=is_canary,
            user_id=user_id,
            enable_tts=enable_tts,
            cancellation_token=getattr(req_input, "cancellation_token", None),
            broadcast_avatar_audio_visemes=bool(
                voice_meta.get("broadcast_avatar_audio_visemes", True)
                if isinstance(voice_meta, dict)
                else True
            ),
        )

        turn_result = unified_turn_pipeline.execute_sync(turn_req)
        return turn_result_to_chat_response(turn_result)


brain_engine = UnifiedBrainEngine()
