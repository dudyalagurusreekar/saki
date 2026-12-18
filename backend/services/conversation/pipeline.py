"""
Saki Unified Turn Pipeline (Phase 3.2)
======================================
The single authoritative conversation execution pipeline for Saki AI.
Unifies non-streaming text, streaming text, and voice interaction paths,
guaranteeing consistent behavior planning, memory retrieval, response evaluation,
and lifecycle event emission across all interaction surfaces.
"""

import re
import time
import json
import uuid
import io
import wave
import threading
from typing import Dict, Any, List, Optional, Generator, Tuple

from backend.core.config import settings
from backend.core.events import SakiState, SakiEventType, SakiEvent
from backend.services.event_system import event_manager
from backend.services.ai_service import stream_model, call_model_structured, is_inference_error_message
from backend.services.orchestrator import SakiModelOrchestrator, RoutingDecision
from backend.services.providers import LLMRequest
from backend.services.multilingual_service import multilingual_service, LanguageProfile
from backend.services.translation_service import translation_service
from backend.services.memory_service import load_memory
from backend.services.memory.canary_service import canary_memory_manager
from backend.services.memory_admission import MemoryAdmissionEngine, MemoryCandidate, SOURCE_USER, TYPE_PERSONAL_MEMORY
from backend.services.response_planner import plan_response, ResponsePlan
from backend.services.response_evaluator import evaluate_response, clean_speaker_tags
from backend.services.behavior_planner import behavior_planner, ANIMATION_CLIP_REGISTRY
from backend.services.animation_state_manager import animation_state_manager
from backend.services.animation_state_machine import (
    ALL_SUPPORTED_ANIMATION_IDS,
    map_intent_to_state,
)
from backend.services.gesture_coordinator import gesture_coordinator
from backend.services.context_behavior_engine import context_behavior_engine
from backend.services.tts_service import tts_service, normalize_text_for_speech
from backend.services.vision_service import vision_service
from backend.services.audio import (
    SentenceChunk,
    SentenceChunker,
    VisemeFrame,
    AudioChunkResult,
    streaming_synthesizer,
    active_speech_tracker,
    viseme_trajectory_generator
)
from backend.services.audio.avatar_websocket import avatar_stream_manager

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
from backend.services.conversation.idempotency import idempotency_manager
from backend.services.conversation.persistence import append_message_to_conversation, load_conversations_data

# Canonical + Phase 5C + Phase 8 SAKI_* Supported Character Animation Clips
CANONICAL_ACTIONS = set(ALL_SUPPORTED_ANIMATION_IDS)

# ---------------------------------------------------------------------------
# Wire the animation state manager to the existing avatar WebSocket bridge.
# Every validated animation command produced by AnimationStateManager is
# broadcast as a single "avatar.behavior" message (no duplicates). The
# callback is registered once at import; delivery resolves the running
# event loop at call time and never blocks the chat / voice pipeline.
# ---------------------------------------------------------------------------
def _broadcast_animation_command(cmd: Any) -> None:
    """Broadcast a validated animation command to avatar WebSocket subscribers."""
    payload = cmd.to_dict()
    # Frontend-compatible aliases (AvatarWebSocketClient reads clip / blend_time).
    payload.setdefault("clip", cmd.animation_id)
    payload.setdefault("blend_time", cmd.blend_time)
    # Backward-compatible aliases for existing consumers / tests.
    payload.setdefault("action", cmd.animation_id)
    payload.setdefault("duration", cmd.blend_time)
    avatar_stream_manager.sync_broadcast(
        "avatar.behavior",
        payload,
        conversation_id=cmd.conversation_id,
    )


animation_state_manager.set_command_handler(_broadcast_animation_command)


def _dump(obj: Any) -> Any:
    """Safe model serialization helper supporting Pydantic v1 & v2."""
    if obj is None:
        return None
    if hasattr(obj, "model_dump"):
        return obj.model_dump()
    if hasattr(obj, "dict"):
        return obj.dict()
    return obj


def combine_wav_chunks(audio_bytes_list: List[bytes]) -> bytes:
    """Concatenates multiple 16-bit PCM WAV chunks into a single valid WAV file."""
    valid_chunks = [b for b in audio_bytes_list if b and len(b) > 44]
    if not valid_chunks:
        return b""
    if len(valid_chunks) == 1:
        return valid_chunks[0]

    out_io = io.BytesIO()
    try:
        with wave.open(io.BytesIO(valid_chunks[0]), 'rb') as first_wav:
            params = first_wav.getparams()
            frames = [first_wav.readframes(first_wav.getnframes())]

        for b in valid_chunks[1:]:
            with wave.open(io.BytesIO(b), 'rb') as w:
                frames.append(w.readframes(w.getnframes()))

        with wave.open(out_io, 'wb') as wav_out:
            wav_out.setparams(params)
            for f in frames:
                wav_out.writeframes(f)

        return out_io.getvalue()
    except Exception as e:
        return valid_chunks[0]



class UnifiedTurnPipeline:
    """
    Authoritative conversation execution engine.
    Orchestrates the entire turn lifecycle:
      Validation -> Context & Memory Assembly -> Intent & Routing ->
      Behavior Planning -> LLM Generation -> Evaluation & Repair ->
      Memory Admission & Persistence -> Audio Synthesis (optional).
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._active_turns_lock = threading.Lock()
        self._active_turn_tokens: Dict[str, Dict[str, threading.Event]] = {}

    def create_or_register_turn_token(
        self,
        conv_id: str,
        turn_id: str,
        external_token: Optional[threading.Event] = None,
    ) -> threading.Event:
        """Registers and returns a per-turn cancellation Event for non-blocking barge-in."""
        cid = conv_id or "default-session"
        token = external_token if external_token is not None else threading.Event()
        with self._active_turns_lock:
            conv_map = self._active_turn_tokens.setdefault(cid, {})
            conv_map[turn_id] = token
        return token

    def cancel_conversation_turns(self, conv_id: Optional[str] = None) -> int:
        """Signals cancellation on all active turns for conv_id (or all conversations if None)."""
        cancelled = 0
        with self._active_turns_lock:
            if conv_id is None:
                targets = list(self._active_turn_tokens.values())
            else:
                targets = [self._active_turn_tokens.get(conv_id, {})]
            for conv_map in targets:
                for tok in conv_map.values():
                    if not tok.is_set():
                        tok.set()
                        cancelled += 1
        return cancelled

    def _unregister_turn_token(self, conv_id: str, turn_id: str) -> None:
        cid = conv_id or "default-session"
        with self._active_turns_lock:
            conv_map = self._active_turn_tokens.get(cid)
            if conv_map and turn_id in conv_map:
                del conv_map[turn_id]
                if not conv_map:
                    del self._active_turn_tokens[cid]

    def execute_stream(self, turn_req: TurnRequest) -> Generator[ConversationEvent, None, None]:
        """
        Executes a turn as a stream of structured, versioned ConversationEvent objects.
        This generator is the single source of truth for both streaming and non-streaming turns.
        """
        conv_id = turn_req.conversation_id or "default-session"
        turn_id = turn_req.turn_id or f"turn_{uuid.uuid4().hex[:12]}"
        req_id = turn_req.request_id or turn_id
        user_input = turn_req.user_input.strip()
        streamed_events: List[ConversationEvent] = []

        def _emit(evt: ConversationEvent) -> ConversationEvent:
            streamed_events.append(evt)
            return evt

        # -------------------------------------------------------------
        # 1. IDEMPOTENCY & DEDUPLICATION GATE
        # -------------------------------------------------------------
        if not idempotency_manager.register_turn(conv_id, turn_id):
            cached = idempotency_manager.get_cached_result(conv_id, turn_id)
            if cached:
                # Replay cached completion events
                for evt in cached.events:
                    yield _emit(evt)
                return
            else:
                # Turn already in flight
                yield _emit(make_event(
                    event_type=ConversationEventType.TURN_FAILED,
                    conversation_id=conv_id,
                    turn_id=turn_id,
                    payload={"error": f"Turn '{turn_id}' is already in-flight for conversation '{conv_id}'."}
                ))
                return

        # -------------------------------------------------------------
        # 2. TURN STARTED EVENT & SESSION TRACKING
        # -------------------------------------------------------------
        turn_req.cancellation_token = self.create_or_register_turn_token(
            conv_id, turn_id, external_token=turn_req.cancellation_token
        )
        event_manager.start_request(conv_id, req_id)
        yield _emit(make_event(
            event_type=ConversationEventType.TURN_STARTED,
            conversation_id=conv_id,
            turn_id=turn_id,
            payload={
                "message_length": len(user_input),
                "has_attachments": bool(turn_req.attachments),
                "voice_mode": turn_req.voice_mode,
                "is_canary": turn_req.is_canary
            }
        ))

        try:
            # ---------------------------------------------------------
            # 3. LANGUAGE DETECTION, MANUAL OVERRIDE & ASR METADATA
            # ---------------------------------------------------------
            asr_meta = dict(getattr(turn_req, "asr_metadata", None) or {})
            stt_lang_hint = getattr(turn_req, "stt_language", None) or getattr(turn_req, "language_hint", None)
            stt_lang_conf = getattr(turn_req, "stt_language_confidence", None)
            if stt_lang_conf is None and isinstance(asr_meta.get("stt_language_confidence"), (int, float)):
                stt_lang_conf = float(asr_meta["stt_language_confidence"])

            memory_snapshot = load_memory()
            all_history = memory_snapshot.get("conversation_history", [])
            conv_history: List[Dict[str, Any]] = []
            try:
                convs_store = load_conversations_data() or {}
                thread_msgs = (convs_store.get("conversations", {}) or {}).get(conv_id, {}).get("messages", [])
                pending_user = None
                for m in thread_msgs:
                    if not isinstance(m, dict):
                        continue
                    role = m.get("role")
                    content = str(m.get("content", "") or "")
                    if role == "user":
                        pending_user = content
                    elif role == "assistant" and pending_user is not None:
                        conv_history.append({"user": pending_user, "saki": content, "conversation_id": conv_id})
                        pending_user = None
            except Exception:
                conv_history = []
            if not conv_history:
                conv_history = [
                    h for h in all_history
                    if isinstance(h, dict) and h.get("conversation_id") == conv_id
                ]

            input_profile = multilingual_service.classify_text(
                user_input,
                recent_history=conv_history,
                stt_language=stt_lang_hint,
                stt_confidence=stt_lang_conf,
                stt_uncertain=bool(asr_meta.get("is_uncertain", False)),
                script_plausible=asr_meta.get("script_plausible", None),
                language_mode=getattr(turn_req, "language_mode", "AUTO") or "AUTO",
                uncertainty_reason=asr_meta.get("uncertainty_reason"),
            )
            lang_profile = multilingual_service.determine_target_response_language(
                input_profile=input_profile,
                user_query=user_input,
                manual_mode=getattr(turn_req, "language_mode", "AUTO") or "AUTO",
                recent_history=conv_history,
            )
            detected_lang = lang_profile.language

            # Guard: Never forward corrupted/implausible ASR transcripts to Ollama LLM
            if lang_profile.recognition_uncertain and not lang_profile.script_plausible:
                repeat_prompts = {
                    "te": "క్షమించండి, మీ మాట స్పష్టంగా వినిపించలేదు. దయచేసి మళ్ళీ స్పష్టంగా చెప్పగలరా?",
                    "kn": "ಕ್ಷಮಿಸಿ, ನಿಮ್ಮ ಮಾತು ಸ್ಪಷ್ಟವಾಗಿ ಕೇಳಿಸಲಿಲ್ಲ. ದಯವಿಟ್ಟು ಮತ್ತೊಮ್ಮೆ ಸ್ಪಷ್ಟವಾಗಿ ಹೇಳಬಹುದಾ?",
                    "en": "Sorry, I didn't catch that clearly. Could you please repeat it?",
                }
                clarify_text = repeat_prompts.get(detected_lang, repeat_prompts["en"])
                clarify_voice = (
                    getattr(settings, "SAKI_TTS_VOICE_TE", "te_saki")
                    if detected_lang == "te"
                    else getattr(settings, "SAKI_TTS_VOICE_KN", "kn_saki")
                    if detected_lang == "kn"
                    else (turn_req.voice_name or "af_heart")
                )

                yield _emit(make_event(
                    event_type=ConversationEventType.ASSISTANT_THINKING,
                    conversation_id=conv_id,
                    turn_id=turn_id,
                    payload={
                        "model": "clarification_gate",
                        "task": "asr_clarification",
                        "mode": "casual",
                        "detected_emotion": "friendly",
                        "reason": lang_profile.uncertainty_reason or "unreliable_asr_transcript",
                        "detected_language": detected_lang,
                        "asr_uncertain": True,
                    },
                ))
                yield _emit(make_event(
                    event_type=ConversationEventType.ASSISTANT_TEXT_DELTA,
                    conversation_id=conv_id,
                    turn_id=turn_id,
                    payload={"delta": clarify_text, "sequence": 1},
                ))
                yield _emit(make_event(
                    event_type=ConversationEventType.ASSISTANT_TEXT_COMPLETED,
                    conversation_id=conv_id,
                    turn_id=turn_id,
                    payload={"text": clarify_text, "token_count": 1, "eval_score": 1.0, "is_error": False},
                ))

                has_audio = False
                audio_base64 = None
                audio_duration = 0.0
                clarify_tts_ms = 0.0
                if bool(turn_req.enable_tts or turn_req.voice_mode):
                    try:
                        tts_clarify = tts_service.synthesize_response(
                            text=clarify_text,
                            voice=clarify_voice,
                            speed=turn_req.voice_speed or 1.0,
                            conversation_id=conv_id,
                            request_id=req_id,
                            language=detected_lang,
                        )
                        if tts_clarify:
                            clarify_tts_ms = float(getattr(tts_clarify, "latency_ms", 0.0) or 0.0)
                        if tts_clarify and tts_clarify.audio_bytes:
                            import base64 as _b64
                            has_audio = True
                            audio_duration = tts_clarify.duration_seconds
                            clarify_voice = tts_clarify.voice or clarify_voice
                            audio_base64 = _b64.b64encode(tts_clarify.audio_bytes).decode("utf-8")
                    except Exception:
                        pass

                yield _emit(make_event(
                    event_type=ConversationEventType.ASSISTANT_AUDIO_COMPLETED if has_audio else ConversationEventType.TURN_COMPLETED,
                    conversation_id=conv_id,
                    turn_id=turn_id,
                    payload={
                        "duration_seconds": round(audio_duration, 2),
                        "latency_ms": round(clarify_tts_ms, 2),
                        "voice": clarify_voice,
                        "has_audio": has_audio,
                        "status": "success",
                        "model": "clarification_gate",
                        "task": "asr_clarification",
                    },
                ))
                if has_audio:
                    yield _emit(make_event(
                        event_type=ConversationEventType.TURN_COMPLETED,
                        conversation_id=conv_id,
                        turn_id=turn_id,
                        payload={
                            "status": "success",
                            "is_error": False,
                            "total_tokens": 1,
                            "model": "clarification_gate",
                            "task": "asr_clarification",
                        },
                    ))

                clarify_result = TurnResult(
                    turn_id=turn_id,
                    conversation_id=conv_id,
                    response_text=clarify_text,
                    intent="asr_clarification",
                    conversation_mode="casual",
                    selected_model="clarification_gate",
                    detected_language=detected_lang,
                    output_language=detected_lang,
                    language_profile=lang_profile.to_dict(),
                    asr_metadata=asr_meta or None,
                    routing_decision={
                        "selected_model": "clarification_gate",
                        "task_type": "asr_clarification",
                        "conversation_mode": "casual",
                        "reason": lang_profile.uncertainty_reason or "unreliable_asr_transcript",
                    },
                    has_audio=has_audio,
                    audio_base64=audio_base64,
                    audio_duration_sec=audio_duration,
                    tts_latency_ms=round(clarify_tts_ms, 2),
                    voice_used=clarify_voice,
                    events=list(streamed_events),
                    success=True,
                )
                idempotency_manager.complete_turn(conv_id, turn_id, clarify_result)
                return

            english_input = user_input
            if (
                user_input
                and getattr(settings, "ENABLE_TRANSLATION", True)
                and translation_service.needs_translation(input_profile.language)
            ):
                try:
                    translated = translation_service.to_english(user_input, input_profile.language)
                    if translated and not translated.startswith("I am currently unable"):
                        english_input = translated
                except Exception:
                    pass

            # ---------------------------------------------------------
            # 4. MEMORY LOADING & CONTEXT RETRIEVAL
            # ---------------------------------------------------------
            memory = load_memory()
            from backend.routes.chat import get_attachment_context, format_history_context, build_orchestrated_prompt
            from backend.models.schemas import ChatRequest as _InternalChatReq

            chat_req_wrapper = _InternalChatReq(
                message=user_input or "Hello",
                conversation_id=conv_id,
                turn_id=turn_id,
                attachments=turn_req.attachments,
                enable_tts=turn_req.enable_tts,
                voice=turn_req.voice_name,
                speed=turn_req.voice_speed,
                is_voice_mode=turn_req.voice_mode
            )

            attachment_context = get_attachment_context(chat_req_wrapper)
            prompt_input = english_input + attachment_context
            # Isolate history to active conversation and language to prevent cross-language bleeding or stale repeats
            filtered_hist_turns = []
            for _h in conv_history[-6:]:
                if not isinstance(_h, dict):
                    continue
                _u = str(_h.get("user", ""))
                _u_lang = multilingual_service.classify_text(_u).language if _u.strip() else detected_lang
                if detected_lang in ("en", "te", "kn") and _u_lang != detected_lang:
                    continue
                filtered_hist_turns.append(_h)
            history_context = format_history_context(filtered_hist_turns)

            # ---------------------------------------------------------
            # 5. ORCHESTRATION & ROUTING DECISION
            # ---------------------------------------------------------
            recent_turns = filtered_hist_turns
            prev_awareness = memory.get("saki_awareness", None)
            raw_awareness = memory.get("awareness", {}) or {}
            prev_model = (
                getattr(prev_awareness, "last_model", None)
                if prev_awareness is not None
                else (raw_awareness.get("last_model") if isinstance(raw_awareness, dict) else None)
            )
            if not prev_model:
                try:
                    from backend.services.model_manager import model_manager
                    prev_model = model_manager.get_active_model()
                except Exception:
                    prev_model = None
            decision = SakiModelOrchestrator.classify_request(
                query=english_input,
                attachments=turn_req.attachments,
                previous_model=prev_model,
                previous_awareness=prev_awareness,
                memory_data=memory,
                is_voice_mode=turn_req.voice_mode,
                recent_history=recent_turns,
                language=detected_lang,
            )
            selected_model = decision.selected_model
            if not getattr(settings, "ENABLE_TRANSLATION", False):
                # Benchmark-verified per-language local LLM routing (never blindly force gemma3:4b globally):
                # - EN: keep SakiModelOrchestrator task-based routing (phi3 / qwen3 / hermes / coder)
                # - TE / TE+EN: gemma3:4b (0.59-1.00s, clean Telugu script, zero cross-script leakage)
                # - KN / KN+EN: qwen3:8b (1.81-1.89s, zero Telugu glyph leakage unlike gemma3:4b kn)
                if detected_lang == "te":
                    selected_model = getattr(settings, "SAKI_LLM_TE", None) or getattr(settings, "TRANSLATION_MODEL", "gemma3:4b")
                    decision.selected_model = selected_model
                elif detected_lang == "kn":
                    selected_model = getattr(settings, "SAKI_LLM_KN", None) or getattr(settings, "MODEL_QWEN3", "qwen3:8b")
                    decision.selected_model = selected_model
            current_task = decision.task_type
            try:
                from backend.services.model_manager import model_manager
                model_manager.set_model_state(selected_model, "ACTIVE")
            except Exception:
                pass

            # Visual inspection if image attachments exist
            image_paths = []
            if turn_req.attachments:
                for att in turn_req.attachments:
                    if att.get("path") and (
                        att.get("type") == "image"
                        or str(att.get("name", "")).lower().endswith((".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp"))
                    ):
                        image_paths.append(att["path"])

            if image_paths:
                vis_res = vision_service.analyze_image(
                    image_paths[0],
                    user_query=english_input,
                    task_type=decision.task_type
                )
                if vis_res and vis_res.success:
                    prompt_input += f"\n\n{vis_res.to_context_string()}"

            # Memory Context Retrieval via Canary / Backend Gate
            memory_context, mem_routing_info = canary_memory_manager.retrieve_context(
                memory=memory,
                query=english_input,
                limit=settings.MEMORY_CONTEXT_LIMIT,
                active_mode=decision.conversation_mode,
                active_project=decision.awareness.current_project if decision.awareness else None,
                conversation_id=conv_id,
                is_canary_flag=turn_req.is_canary,
                cloud_safe_only=False,
                user_id=turn_req.user_id
            )

            # Response Planning
            user_prefs = [m["content"] for m in memory.get("memories", []) if m.get("type") == "PREFERENCE"]
            plan = plan_response(
                decision.cognitive_state,
                english_input,
                user_preferences=user_prefs,
                support_assessment=decision.support_assessment
            )

            generation_language = (
                "en"
                if (getattr(settings, "ENABLE_TRANSLATION", True) and detected_lang != "en")
                else detected_lang
            )

            # ---------------------------------------------------------
            # 5B. CAPABILITY ROUTER, OS CLOCK, LOCAL RAG & PRIVACY CONSENT GATE
            # ---------------------------------------------------------
            from backend.services.capability_router import (
                CapabilityRouter,
                CAP_CURRENT_TIME,
                CAP_LOCAL_RAG,
                CAP_UNKNOWN,
            )
            from backend.services.cloud_consent_gate import cloud_consent_manager
            from backend.services.gemini_cloud_gateway import GeminiCloudGateway

            evidence_items = []
            evidence_prompt_block = ""
            evidence_package = None
            research_result_obj = None
            action_decision = getattr(decision, "action_decision", None)
            cap_decision = CapabilityRouter.classify(
                english_input,
                detected_language=detected_lang,
                attachments=turn_req.attachments,
                action_decision=action_decision,
            )
            cap_dict = cap_decision.model_dump()
            pending_consent_dict = None
            grounding_sources_list = None
            retrieved_at_str = None

            def _speak_direct_turn(reply_txt: str, out_lang: str) -> Dict[str, Any]:
                out_audio = {"has_audio": False, "audio_base64": None, "duration": 0.0, "tts_ms": 0.0, "voice": turn_req.voice_name or "af_heart"}
                if bool(turn_req.enable_tts or turn_req.voice_mode) and reply_txt.strip():
                    target_v = (
                        getattr(settings, "SAKI_TTS_VOICE_TE", "te_saki")
                        if out_lang == "te"
                        else getattr(settings, "SAKI_TTS_VOICE_KN", "kn_saki")
                        if out_lang == "kn"
                        else (turn_req.voice_name or "af_heart")
                    )
                    try:
                        t_res = tts_service.synthesize_response(
                            text=normalize_text_for_speech(reply_txt) or reply_txt,
                            voice=target_v,
                            speed=turn_req.voice_speed or 1.0,
                            conversation_id=conv_id,
                            request_id=req_id,
                            language=out_lang,
                        )
                        if t_res:
                            out_audio["tts_ms"] = float(getattr(t_res, "latency_ms", 0.0) or 0.0)
                            out_audio["voice"] = getattr(t_res, "voice", None) or target_v
                            if t_res.audio_bytes:
                                import base64 as _b64_c
                                out_audio["has_audio"] = True
                                out_audio["duration"] = float(getattr(t_res, "duration_seconds", 0.0) or 0.0)
                                out_audio["audio_base64"] = _b64_c.b64encode(t_res.audio_bytes).decode("utf-8")
                    except Exception:
                        pass
                return out_audio

            # Handle explicit cloud consent callback inline if supplied on turn
            if getattr(turn_req, "consent_action", None) in ("approve", "decline") and getattr(turn_req, "consent_id", None):
                c_rec = cloud_consent_manager.get(str(turn_req.consent_id))
                if c_rec:
                    if turn_req.consent_action == "decline":
                        cloud_consent_manager.decline(c_rec.consent_id)
                        declined_msg = cloud_consent_manager.declined_local_message(c_rec)
                        yield _emit(make_event(ConversationEventType.ASSISTANT_THINKING, conv_id, turn_id, {"model": "privacy_consent_gate", "task": "cloud_declined", "mode": "casual", "detected_language": detected_lang}))
                        yield _emit(make_event(ConversationEventType.ASSISTANT_TEXT_DELTA, conv_id, turn_id, {"delta": declined_msg, "sequence": 1}))
                        yield _emit(make_event(ConversationEventType.ASSISTANT_TEXT_COMPLETED, conv_id, turn_id, {"text": declined_msg, "token_count": 1, "eval_score": 1.0, "is_error": False}))
                        sp_meta = _speak_direct_turn(declined_msg, detected_lang)
                        yield _emit(make_event(ConversationEventType.TURN_COMPLETED, conv_id, turn_id, {"status": "success", "model": "privacy_consent_gate", "task": "cloud_declined"}))
                        res_decl = TurnResult(
                            turn_id=turn_id, conversation_id=conv_id, response_text=declined_msg,
                            intent="cloud_declined", conversation_mode="casual", selected_model="privacy_consent_gate",
                            detected_language=detected_lang, output_language=detected_lang, language_profile=lang_profile.to_dict(),
                            capability_route=cap_dict, has_audio=sp_meta["has_audio"], audio_base64=sp_meta["audio_base64"],
                            audio_duration_sec=sp_meta["duration"], tts_latency_ms=round(sp_meta["tts_ms"], 2), voice_used=sp_meta["voice"],
                            events=list(streamed_events), success=True,
                        )
                        idempotency_manager.complete_turn(conv_id, turn_id, res_decl)
                        return
                    else:
                        cloud_consent_manager.approve(
                            c_rec.consent_id,
                            approved_location=getattr(turn_req, "consent_location", None),
                            share_location=bool(getattr(turn_req, "share_location", False)),
                        )
                        g_res = GeminiCloudGateway.execute_approved(c_rec)
                        g_model = f"gemini:{g_res.model}"
                        g_sources = [s.model_dump() for s in g_res.sources]
                        yield _emit(make_event(ConversationEventType.ASSISTANT_THINKING, conv_id, turn_id, {"model": g_model, "task": c_rec.capability.lower(), "mode": "grounded", "detected_language": detected_lang}))
                        yield _emit(make_event(ConversationEventType.ASSISTANT_TEXT_DELTA, conv_id, turn_id, {"delta": g_res.answer_text, "sequence": 1}))
                        yield _emit(make_event(ConversationEventType.ASSISTANT_TEXT_COMPLETED, conv_id, turn_id, {"text": g_res.answer_text, "token_count": 1, "eval_score": 1.0, "is_error": not g_res.success}))
                        if g_res.success and g_res.answer_text.strip():
                            append_message_to_conversation(conv_id=conv_id, user_msg=user_input, assistant_msg=g_res.answer_text, attachments=turn_req.attachments)
                        sp_meta = _speak_direct_turn(g_res.answer_text, detected_lang)
                        yield _emit(make_event(ConversationEventType.TURN_COMPLETED, conv_id, turn_id, {"status": "success" if g_res.success else "error", "model": g_model, "task": c_rec.capability.lower()}))
                        res_g = TurnResult(
                            turn_id=turn_id, conversation_id=conv_id, response_text=g_res.answer_text,
                            intent=c_rec.capability.lower(), conversation_mode="grounded", selected_model=g_model,
                            detected_language=detected_lang, output_language=detected_lang, language_profile=lang_profile.to_dict(),
                            capability_route=cap_dict, grounding_sources=g_sources, retrieved_at=g_res.retrieved_at_ist,
                            has_audio=sp_meta["has_audio"], audio_base64=sp_meta["audio_base64"],
                            audio_duration_sec=sp_meta["duration"], tts_latency_ms=round(sp_meta["tts_ms"], 2), voice_used=sp_meta["voice"],
                            events=list(streamed_events), success=True,
                        )
                        idempotency_manager.complete_turn(conv_id, turn_id, res_g)
                        return

            # Deterministic OS Date & Local Time (NEVER call Gemini)
            if cap_decision.capability == CAP_CURRENT_TIME:
                clk = CapabilityRouter.answer_current_time(detected_lang)
                clk_txt = clk["text"]
                yield _emit(make_event(ConversationEventType.ASSISTANT_THINKING, conv_id, turn_id, {"model": "local_clock", "task": "current_time", "mode": "casual", "detected_language": detected_lang}))
                yield _emit(make_event(ConversationEventType.ASSISTANT_TEXT_DELTA, conv_id, turn_id, {"delta": clk_txt, "sequence": 1}))
                yield _emit(make_event(ConversationEventType.ASSISTANT_TEXT_COMPLETED, conv_id, turn_id, {"text": clk_txt, "token_count": 1, "eval_score": 1.0, "is_error": False}))
                append_message_to_conversation(conv_id=conv_id, user_msg=user_input, assistant_msg=clk_txt, attachments=turn_req.attachments)
                sp_meta = _speak_direct_turn(clk_txt, detected_lang)
                yield _emit(make_event(ConversationEventType.TURN_COMPLETED, conv_id, turn_id, {"status": "success", "model": "local_clock", "task": "current_time"}))
                res_clk = TurnResult(
                    turn_id=turn_id, conversation_id=conv_id, response_text=clk_txt,
                    intent="current_time", conversation_mode="casual", selected_model="local_clock",
                    detected_language=detected_lang, output_language=detected_lang, language_profile=lang_profile.to_dict(),
                    capability_route=cap_dict, has_audio=sp_meta["has_audio"], audio_base64=sp_meta["audio_base64"],
                    audio_duration_sec=sp_meta["duration"], tts_latency_ms=round(sp_meta["tts_ms"], 2), voice_used=sp_meta["voice"],
                    events=list(streamed_events), success=True,
                )
                idempotency_manager.complete_turn(conv_id, turn_id, res_clk)
                return

            # Deterministic Local RAG retrieval (project / docs / workspace / memory)
            if cap_decision.capability == CAP_LOCAL_RAG:
                try:
                    from backend.services.unified_knowledge import UnifiedKnowledgeEngine
                    uk_pkg = UnifiedKnowledgeEngine.retrieve_knowledge(
                        query=english_input,
                        user_id=turn_req.user_id or "default_user",
                        active_project=(decision.awareness.current_project if decision.awareness else None),
                    )
                    if uk_pkg and getattr(uk_pkg, "candidates", None):
                        rag_lines = [
                            f"- [{c.source_type}] ({c.location or 'local'}): {c.content}"
                            for c in uk_pkg.candidates[:4]
                        ]
                        evidence_prompt_block += (
                            "\n\n<local_knowledge_rag>\n"
                            + "\n".join(rag_lines)
                            + "\n</local_knowledge_rag>\n"
                            "[LOCAL RAG DIRECTIVE: Use verified local project/workspace facts above cleanly. Do not invent file paths or facts missing from local context.]"
                        )
                except Exception:
                    pass

            if cap_decision.capability == CAP_UNKNOWN:
                evidence_prompt_block += (
                    "\n\n[HONEST ABSTENTION DIRECTIVE: The answer depends on private, unknowable, or unverified facts not available locally. "
                    "Honesty is mandatory: state clearly what cannot be verified or known instead of guessing.]"
                )

            # Explicit Privacy Consent Gate when external cloud grounding is required
            if cap_decision.requires_cloud and getattr(turn_req, "enable_cloud_consent_gate", False):
                challenge = cloud_consent_manager.create_challenge(
                    raw_query=user_input,
                    capability=cap_decision,
                    conversation_id=conv_id,
                    request_id=req_id,
                )
                pending_consent_dict = challenge.model_dump()
                consent_prompt_msg = (
                    f"ఈ ప్రశ్నకు బయటి లైవ్ సమాచారం అవసరం కనుక '{challenge.provider}' ({', '.join(challenge.tools)}) అనుమతి కావాలి."
                    if detected_lang == "te"
                    else (
                        f"ಈ ಪ್ರಶ್ನೆಗೆ ನೇರ ಬಾಹ್ಯ ಮಾಹಿತಿ ಬೇಕಾಗಿರುವುದರಿಂದ '{challenge.provider}' ({', '.join(challenge.tools)}) ಅನುಮತಿ ಅಗತ್ಯವಿದೆ."
                        if detected_lang == "kn"
                        else f"Approval required before sending sanitized query to {challenge.provider} ({', '.join(challenge.tools)})."
                    )
                )
                yield _emit(make_event(ConversationEventType.ASSISTANT_THINKING, conv_id, turn_id, {"model": "privacy_consent_gate", "task": "consent_required", "mode": "consent", "detected_language": detected_lang}))
                yield _emit(make_event(ConversationEventType.CLOUD_CONSENT_REQUIRED, conv_id, turn_id, pending_consent_dict))
                yield _emit(make_event(ConversationEventType.ASSISTANT_TEXT_DELTA, conv_id, turn_id, {"delta": consent_prompt_msg, "sequence": 1}))
                yield _emit(make_event(ConversationEventType.ASSISTANT_TEXT_COMPLETED, conv_id, turn_id, {"text": consent_prompt_msg, "token_count": 1, "eval_score": 1.0, "is_error": False}))
                yield _emit(make_event(ConversationEventType.TURN_COMPLETED, conv_id, turn_id, {"status": "success", "model": "privacy_consent_gate", "task": "consent_required"}))
                res_consent = TurnResult(
                    turn_id=turn_id, conversation_id=conv_id, response_text=consent_prompt_msg,
                    intent="consent_required", conversation_mode="consent", selected_model="privacy_consent_gate",
                    detected_language=detected_lang, output_language=detected_lang, language_profile=lang_profile.to_dict(),
                    capability_route=cap_dict, pending_consent=pending_consent_dict,
                    events=list(streamed_events), success=True,
                )
                idempotency_manager.complete_turn(conv_id, turn_id, res_consent)
                return

            if action_decision and getattr(action_decision, "requires_world_access", False):
                avatar_stream_manager.sync_broadcast("avatar.state", {
                    "state": "THINKING",
                    "turn_id": turn_id,
                    "conversation_id": conv_id,
                    "activity": "Searching web intelligence",
                    "model": selected_model,
                })
                try:
                    action_name = str(getattr(action_decision, "action", "") or "")
                    if action_name in ("BROWSER_READ", "BROWSER_INTERACT"):
                        from backend.services.browser_controller import BrowserController, BrowserAction
                        url_match = re.search(r"https?://[^\s]+", english_input)
                        target_url = url_match.group(0) if url_match else "https://duckduckgo.com"
                        b_action = BrowserAction(action_type=action_name, url=target_url)
                        browser_obs_obj = BrowserController.execute_action(b_action)
                        evidence_prompt_block = getattr(browser_obs_obj, "grounded_prompt_block", "") or ""
                    elif action_name == "WEB_RESEARCH":
                        from backend.services.research_planner import ResearchPlanner
                        research_result_obj = ResearchPlanner.execute_research(english_input)
                        evidence_package = getattr(research_result_obj, "evidence_package", None)
                        evidence_items = evidence_package.evidence_items if evidence_package else []
                        evidence_prompt_block = getattr(research_result_obj, "grounded_prompt_block", "") or ""
                    else:
                        from backend.services.web_controller import WebIntelligenceController
                        web_exec_res = WebIntelligenceController.execute(
                            query=english_input,
                            action_decision=action_decision,
                            attachments=turn_req.attachments
                        )
                        evidence_items = web_exec_res.evidence_items
                        evidence_prompt_block = web_exec_res.grounded_prompt_block
                        evidence_package = web_exec_res.evidence_package

                    if action_name in ("WEB_SEARCH", "WEB_RESEARCH", "WEB_FETCH"):
                        is_insufficient = (
                            not evidence_items
                            or not evidence_package
                            or getattr(evidence_package, "evidence_status", None) == "INSUFFICIENT"
                        )
                        if is_insufficient:
                            evidence_items = []
                            evidence_package = None
                            evidence_prompt_block = (
                                "\n\n<external_web_content>\n"
                                "NOTE: Web search returned no relevant results or insufficient verified information about this request.\n"
                                "</external_web_content>\n\n"
                                "[CRITICAL DIRECTIVE: You MUST clearly tell the user that you do not have verified live web results for this request right now. Do NOT guess, invent places, or extrapolate from memory.]"
                            )
                        else:
                            is_verification = (getattr(action_decision, "query_intent", "") == "verification") or any(
                                re.search(pat, english_input.lower())
                                for pat in [
                                    r"\b(verify|confirm|check whether|check if)\b",
                                    r"\bis this correct\b",
                                    r"\bis this true\b",
                                    r"\bgive me verified\b",
                                ]
                            )
                            if is_verification:
                                evidence_prompt_block = (
                                    f"{evidence_prompt_block}\n\n"
                                    "[VERIFICATION DIRECTIVE: The user explicitly asked you to verify information. "
                                    "Perform deep source comparison, point out any conflicting data, cite the source domains, "
                                    "and provide a verified response based strictly on the retrieved sources.]"
                                )
                            else:
                                evidence_prompt_block = (
                                    f"{evidence_prompt_block}\n\n"
                                    "[FACTUAL DIRECTIVE: Answer naturally as Saki using the facts from the retrieved sources. "
                                    "Keep it direct and conversational. Do not mention that you did verification unless specifically requested.]"
                                )
                except Exception:
                    evidence_items = []
                    evidence_package = None
                    evidence_prompt_block = (
                        "\n\n<external_web_content>\n"
                        "NOTE: Live web lookup was unavailable for this request.\n"
                        "</external_web_content>\n\n"
                        "[CRITICAL DIRECTIVE: Live web search failed or is unavailable right now. State honestly that you could not retrieve live search results instead of guessing.]"
                    )

            if evidence_prompt_block:
                prompt_input = prompt_input + evidence_prompt_block

            final_prompt = build_orchestrated_prompt(
                decision=decision,
                plan=plan,
                prompt_input=prompt_input,
                memory_context=memory_context,
                history_context=history_context,
                language=generation_language,
                is_mixed=lang_profile.is_mixed,
                is_voice_mode=turn_req.voice_mode
            )

            try:
                import logging as _logging
                import sys as _sys
                _rt_logger = _logging.getLogger("saki.routing")
                if not _rt_logger.handlers:
                    if hasattr(_sys.stdout, "reconfigure"):
                        try:
                            _sys.stdout.reconfigure(encoding="utf-8", errors="replace")
                        except Exception:
                            pass
                    _h = _logging.StreamHandler(_sys.stdout)
                    _h.setFormatter(_logging.Formatter("%(levelname)s %(name)s: %(message)s"))
                    _rt_logger.addHandler(_h)
                    _rt_logger.propagate = False
                    _rt_logger.setLevel(_logging.INFO)
                _script_dist = multilingual_service.get_script_distribution(user_input)
                _trace_json = json.dumps(
                    {
                        "turn_id": turn_id,
                        "request_id": req_id,
                        "conversation_id": conv_id,
                        "original_input": user_input[:200],
                        "unicode_script_distribution": _script_dist,
                        "selected_language": detected_lang,
                        "language_mode": getattr(turn_req, "language_mode", "AUTO"),
                        "language_reason": lang_profile.detection_source,
                        "selected_llm": selected_model,
                        "prompt_language": generation_language,
                        "response_language": detected_lang,
                    },
                    ensure_ascii=False,
                )
                _rt_logger.info("routing_trace %s", _trace_json)
            except Exception:
                pass

            # ---------------------------------------------------------
            # 6. THINKING EVENT EMISSION
            # ---------------------------------------------------------
            yield _emit(make_event(
                event_type=ConversationEventType.ASSISTANT_THINKING,
                conversation_id=conv_id,
                turn_id=turn_id,
                payload={
                    "model": selected_model,
                    "task": current_task,
                    "mode": decision.conversation_mode,
                    "detected_emotion": decision.detected_emotion,
                    "should_switch_model": decision.should_switch_model,
                    "previous_model": prev_model,
                    "reason": decision.reason,
                    "detected_language": detected_lang,
                    "memory_backend": mem_routing_info.get("backend_used", "json")
                }
            ))

            # Push thinking state to avatar WebSocket bridge
            avatar_stream_manager.sync_broadcast("avatar.state", {
                "state": "THINKING",
                "turn_id": turn_id,
                "conversation_id": conv_id,
                "model": selected_model
            })

            # ---------------------------------------------------------
            # 7. BEHAVIOR & EXPRESSION PLANNING (CRITICAL FIX FOR STREAMING)
            # ---------------------------------------------------------
            emo_val = "friendly"
            if decision.awareness and getattr(decision.awareness, "emotional_state", None):
                emo_val = getattr(decision.awareness.emotional_state, "emotion", "friendly")

            # Check greeting trigger on user's direct query text
            raw_query_lower = user_input.lower()
            is_greeting = any(w in raw_query_lower for w in ["hello", "hi", "hey", "namaste", "vanakkam", "namaskar", "pranam"])
            behavior_cmd = behavior_planner.plan_behavior(
                query=user_input,
                intent=decision.task_type,
                emotion=emo_val,
                tone=plan.tone,
                is_greeting=is_greeting,
                conversation_id=conv_id,
            )

            # Enforce verified animation library clip verification & safe fallback
            default_fallback_clip = (
                "SAKI_idle_breathing" if settings.use_saki_animation_library else "LIB_idle"
            )
            resolved_clip = getattr(behavior_cmd, "resolved_clip", default_fallback_clip)
            if resolved_clip not in CANONICAL_ACTIONS:
                resolved_clip = default_fallback_clip
                behavior_cmd.resolved_clip = default_fallback_clip

            # Update BehaviorPlanner internal command for polling clients
            with behavior_planner._lock:
                behavior_planner._current_command = behavior_cmd

            # Check explicit conversational chair/stand command in user's request
            env_action = context_behavior_engine.resolve_environment_interaction(f"{user_input} {english_input}")
            env_cmd = None
            if env_action:
                env_cmd = context_behavior_engine.trigger_environment_interaction(
                    env_action,
                    conversation_id=conv_id,
                    query=user_input,
                    turn_id=turn_id,
                )

            ctx_state = context_behavior_engine.get_context(conv_id)
            ctx_posture = ctx_state.posture
            effective_action = env_cmd.animation_id if env_cmd else resolved_clip
            effective_posture = (
                ctx_posture
                if env_cmd
                else ("seated" if ctx_posture == "seated" else getattr(behavior_cmd, "posture", "standing"))
            )

            # Emit early behavior and expression events immediately
            behavior_dict = {
                "action": effective_action,
                "clip": effective_action,
                "animation_id": effective_action,
                "expression": getattr(behavior_cmd, "expression", "neutral"),
                "intent": getattr(behavior_cmd, "intent", "chat"),
                "emotion": getattr(behavior_cmd, "emotion", emo_val),
                "tone": plan.tone,
                "posture": effective_posture,
                "interaction_target": ctx_state.interaction_target if (env_cmd or ctx_posture == "seated") else None,
                "head_action": getattr(behavior_cmd, "head_action", "none"),
                "duration": getattr(behavior_cmd, "duration", 4.0),
                "blendshape_targets": getattr(behavior_cmd, "blendshape_targets", {})
            }

            yield _emit(make_event(
                event_type=ConversationEventType.ASSISTANT_BEHAVIOR,
                conversation_id=conv_id,
                turn_id=turn_id,
                payload=behavior_dict
            ))

            # Select deterministic context-aware thinking behaviour while reasoning
            if not env_cmd:
                context_behavior_engine.on_thinking_started(
                    conversation_id=conv_id,
                    turn_id=turn_id,
                    query=user_input,
                    intent=getattr(behavior_cmd, "intent", "think"),
                    emotion=getattr(behavior_cmd, "emotion", emo_val),
                    interaction_mode="voice" if turn_req.voice_mode else "text",
                )

            # Coordinated speech-start trigger (fires on first generated token/chunk)
            speech_behavior_triggered = False

            def _ensure_speech_behavior():
                nonlocal speech_behavior_triggered
                if not speech_behavior_triggered:
                    speech_behavior_triggered = True
                    if not env_cmd:
                        dispatched = context_behavior_engine.on_speech_started(
                            conversation_id=conv_id,
                            turn_id=turn_id,
                            query=english_input or user_input,
                            intent=getattr(behavior_cmd, "intent", "explain"),
                            emotion=getattr(behavior_cmd, "emotion", emo_val),
                            request_id=f"{turn_id}_speak",
                            clip_override=resolved_clip,
                        )
                        if dispatched:
                            behavior_dict["state"] = dispatched.state
                            behavior_dict["clip"] = dispatched.animation_id
                            behavior_dict["animation_id"] = dispatched.animation_id
                            behavior_dict["action"] = dispatched.animation_id
                            behavior_dict["expression"] = dispatched.expression
                            behavior_dict["blendshape_targets"] = dispatched.blendshape_targets
                            behavior_dict["gaze"] = dispatched.gaze
                            behavior_dict["priority"] = dispatched.priority
                            behavior_dict["loop"] = dispatched.loop

            yield _emit(make_event(
                event_type=ConversationEventType.ASSISTANT_EXPRESSION,
                conversation_id=conv_id,
                turn_id=turn_id,
                payload={
                    "expression": getattr(behavior_cmd, "expression", "neutral"),
                    "blendshape_targets": getattr(behavior_cmd, "blendshape_targets", {})
                }
            ))

            # ---------------------------------------------------------
            # 8. STREAMING INFERENCE GENERATION & INCREMENTAL AUDIO SYNTHESIS
            # ---------------------------------------------------------
            if turn_req.cancellation_token and turn_req.cancellation_token.is_set():
                idempotency_manager.release_turn(conv_id, turn_id)
                avatar_stream_manager.sync_broadcast("avatar.interrupted", {
                    "turn_id": turn_id,
                    "conversation_id": conv_id,
                    "reason": "cancelled_by_client"
                })
                avatar_stream_manager.sync_broadcast("avatar.state", {
                    "state": "IDLE",
                    "turn_id": turn_id,
                    "conversation_id": conv_id
                })
                yield _emit(make_event(
                    event_type=ConversationEventType.TURN_INTERRUPTED,
                    conversation_id=conv_id,
                    turn_id=turn_id,
                    payload={"reason": "cancelled_by_client"}
                ))
                return

            turn_start_time = time.perf_counter()
            accumulated_chunks: List[str] = []
            token_index = 0
            interrupted = False
            tts_active = bool(turn_req.enable_tts or turn_req.voice_mode)
            needs_post_translation = bool(
                getattr(settings, "ENABLE_TRANSLATION", True)
                and translation_service.needs_translation(detected_lang)
            )
            stream_tts_during_gen = tts_active and not needs_post_translation
            sentence_chunker = SentenceChunker() if stream_tts_during_gen else None
            audio_chunk_results: List[AudioChunkResult] = []
            all_viseme_frames: List[VisemeFrame] = []
            ttfpa_ms = 0.0
            audio_started_emitted = False
            viseme_started_emitted = False

            def _synthesize_sentence_chunks(chunks_to_synth: List[SentenceChunk]) -> Generator[ConversationEvent, None, None]:
                nonlocal ttfpa_ms, audio_started_emitted, viseme_started_emitted
                for s_chunk in chunks_to_synth:
                    if turn_req.cancellation_token and turn_req.cancellation_token.is_set():
                        break
                    try:
                        audio_res = streaming_synthesizer.synthesize_chunk(
                            chunk=s_chunk,
                            voice=turn_req.voice_name or "af_heart",
                            speed=turn_req.voice_speed or 1.0,
                            turn_start_time=turn_start_time,
                            cancel_token=turn_req.cancellation_token,
                            language=detected_lang,
                        )
                    except Exception as synth_err:
                        print(f"[StreamingAudio Warning]: {synth_err}")
                        audio_res = None

                    if audio_res:
                        if not ttfpa_ms:
                            ttfpa_ms = audio_res.ttfpa_ms
                        audio_chunk_results.append(audio_res)
                        active_speech_tracker.start_speech(turn_id, conv_id, audio_res)

                        if not audio_started_emitted:
                            audio_started_emitted = True
                            yield _emit(make_event(
                                event_type=ConversationEventType.ASSISTANT_AUDIO_STARTED,
                                conversation_id=conv_id,
                                turn_id=turn_id,
                                payload={
                                    "voice": turn_req.voice_name or "af_heart",
                                    "speed": turn_req.voice_speed or 1.0,
                                    "chunk_id": audio_res.chunk_id,
                                    "ttfpa_ms": round(ttfpa_ms, 2),
                                }
                            ))

                        yield _emit(make_event(
                            event_type=ConversationEventType.ASSISTANT_AUDIO_CHUNK,
                            conversation_id=conv_id,
                            turn_id=turn_id,
                            payload=audio_res.to_dict()
                        ))

                        if audio_res.viseme_frames and not viseme_started_emitted:
                            viseme_started_emitted = True
                            yield _emit(make_event(
                                event_type=ConversationEventType.ASSISTANT_VISEME_STARTED,
                                conversation_id=conv_id,
                                turn_id=turn_id,
                                payload={
                                    "chunk_id": audio_res.chunk_id,
                                    "frame_count": len(audio_res.viseme_frames),
                                }
                            ))

                        for vf in audio_res.viseme_frames:
                            all_viseme_frames.append(vf)
                            yield _emit(make_event(
                                event_type=ConversationEventType.ASSISTANT_VISEME_FRAME,
                                conversation_id=conv_id,
                                turn_id=turn_id,
                                payload=vf.to_dict()
                            ))

                        # Push audio chunk, 60 FPS viseme trajectory, and state to avatar WebSocket bridge
                        # For HTTP voice turns with browser playback, the HTTP response carries the single
                        # authoritative audio + viseme trajectory bound to <audio>.onplay to avoid double triggers.
                        if getattr(turn_req, "broadcast_avatar_audio_visemes", True):
                            audio_dict = audio_res.to_dict()
                            audio_dict["conversation_id"] = conv_id
                            audio_dict["turn_id"] = turn_id
                            avatar_stream_manager.sync_broadcast("avatar.audio", audio_dict)

                            traj = viseme_trajectory_generator.generate_trajectory(
                                frames=audio_res.viseme_frames,
                                total_duration=audio_res.duration_seconds,
                                chunk_id=audio_res.chunk_id
                            )
                            viseme_dict = traj.to_dict()
                            viseme_dict["conversation_id"] = conv_id
                            viseme_dict["turn_id"] = turn_id
                            avatar_stream_manager.sync_broadcast("avatar.visemes", viseme_dict)

                            avatar_stream_manager.sync_broadcast("avatar.state", {
                                "state": "SPEAKING",
                                "turn_id": turn_id,
                                "conversation_id": conv_id,
                                "chunk_id": audio_res.chunk_id
                            })

            stream_gen = stream_model(
                prompt=final_prompt,
                model=selected_model,
                conversation_history=filtered_hist_turns,
                conversation_id=conv_id,
                request_id=req_id,
                selection_reason=getattr(decision, "reason", None),
            )
            inference_failed = False

            for chunk in stream_gen:
                if turn_req.cancellation_token and turn_req.cancellation_token.is_set():
                    interrupted = True
                    active_speech_tracker.stop_speech(turn_id)
                    avatar_stream_manager.sync_broadcast("avatar.interrupted", {
                        "turn_id": turn_id,
                        "conversation_id": conv_id,
                        "reason": "cancelled_by_client"
                    })
                    avatar_stream_manager.sync_broadcast("avatar.state", {
                        "state": "IDLE",
                        "turn_id": turn_id,
                        "conversation_id": conv_id
                    })
                    yield _emit(make_event(
                        event_type=ConversationEventType.ASSISTANT_AUDIO_INTERRUPTED,
                        conversation_id=conv_id,
                        turn_id=turn_id,
                        payload={"reason": "cancelled_by_client"}
                    ))
                    yield _emit(make_event(
                        event_type=ConversationEventType.TURN_INTERRUPTED,
                        conversation_id=conv_id,
                        turn_id=turn_id,
                        payload={"reason": "cancelled_by_client"}
                    ))
                    break

                if chunk:
                    if is_inference_error_message(chunk):
                        inference_failed = True
                        accumulated_chunks.append(chunk)
                        continue
                    _ensure_speech_behavior()
                    token_index += 1
                    accumulated_chunks.append(chunk)
                    yield _emit(make_event(
                        event_type=ConversationEventType.ASSISTANT_TEXT_DELTA,
                        conversation_id=conv_id,
                        turn_id=turn_id,
                        payload={
                            "delta": chunk,
                            "sequence": token_index
                        }
                    ))

                    # Segment tokens and synthesize newly completed sentence chunks
                    if stream_tts_during_gen and sentence_chunker:
                        new_chunks = sentence_chunker.push(chunk)
                        if new_chunks:
                            for audio_evt in _synthesize_sentence_chunks(new_chunks):
                                yield audio_evt

                # Re-check cancellation after emitting chunk
                if turn_req.cancellation_token and turn_req.cancellation_token.is_set():
                    interrupted = True
                    active_speech_tracker.stop_speech(turn_id)
                    avatar_stream_manager.sync_broadcast("avatar.interrupted", {
                        "turn_id": turn_id,
                        "conversation_id": conv_id,
                        "reason": "cancelled_by_client"
                    })
                    avatar_stream_manager.sync_broadcast("avatar.state", {
                        "state": "IDLE",
                        "turn_id": turn_id,
                        "conversation_id": conv_id
                    })
                    yield _emit(make_event(
                        event_type=ConversationEventType.ASSISTANT_AUDIO_INTERRUPTED,
                        conversation_id=conv_id,
                        turn_id=turn_id,
                        payload={"reason": "cancelled_by_client"}
                    ))
                    yield _emit(make_event(
                        event_type=ConversationEventType.TURN_INTERRUPTED,
                        conversation_id=conv_id,
                        turn_id=turn_id,
                        payload={"reason": "cancelled_by_client"}
                    ))
                    break

            if interrupted:
                context_behavior_engine.on_interrupted(
                    conversation_id=conv_id,
                    turn_id=turn_id,
                    reason="cancelled_by_client",
                )
                idempotency_manager.release_turn(conv_id, turn_id)
                return

            # Flush any remaining unpunctuated tokens as final sentence chunk
            if stream_tts_during_gen and sentence_chunker:
                remaining_chunks = sentence_chunker.flush()
                if remaining_chunks:
                    for audio_evt in _synthesize_sentence_chunks(remaining_chunks):
                        yield audio_evt

            raw_response = "".join(accumulated_chunks)

            # ---------------------------------------------------------
            # 9. QUALITY EVALUATION & REPAIR
            # ---------------------------------------------------------
            if inference_failed:
                eval_result = None
                if evidence_items:
                    # Grounded fallback using verified live search findings directly when LLM synthesis is offline/429
                    lines = [
                        f"Here are the verified web search findings for your {current_task.replace('_', ' ')} request "
                        "(displayed directly because the active text model was temporarily unavailable):\n"
                    ]
                    for idx, ev in enumerate(evidence_items[:4], 1):
                        title = (getattr(ev, "title", None) or "Verified Result").strip()
                        snippet = (getattr(ev, "content", None) or "").strip()
                        url = (getattr(ev, "url", None) or "").strip()
                        domain = (getattr(ev, "domain", None) or "").strip()
                        lines.append(f"{idx}. **{title}** ({domain or 'web'})")
                        if snippet:
                            lines.append(f"   - {snippet[:260]}")
                        if url:
                            lines.append(f"   - Source: {url}")
                    final_response_text = "\n".join(lines)
                    inference_failed = False
                else:
                    clean_err = raw_response.replace("Inference engine stream error:", "").strip() or "Providers offline or quota limited."
                    web_note = (
                        "Live web search returned no verified external results."
                        if (action_decision and getattr(action_decision, "requires_world_access", False))
                        else "Direct query without external web evidence."
                    )
                    final_response_text = (
                        f"Inference engine stream error: {clean_err}\n\n"
                        f"### Structured Fallback Report\n"
                        f"- **Task / Mode**: `{current_task}` | `{selected_model}` (`{decision.conversation_mode}`, mood: `{decision.detected_emotion}`)\n"
                        f"- **Provider & Search Status**: {clean_err} | {web_note}\n"
                        f"- **Accuracy Guard**: I will not invent unverified local places or facts while live search and models are unavailable.\n"
                        f"- **Next Steps**: Start local Ollama (`ollama serve`) with an installed local model (such as `gemma3:4b` or `qwen3:8b`)."
                    )
                if token_index == 0:
                    token_index += 1
                    yield _emit(make_event(
                        event_type=ConversationEventType.ASSISTANT_TEXT_DELTA,
                        conversation_id=conv_id,
                        turn_id=turn_id,
                        payload={"delta": final_response_text, "sequence": token_index}
                    ))
            else:
                eval_result = evaluate_response(
                    raw_response,
                    plan=plan,
                    mode=decision.conversation_mode,
                    evidence_items=evidence_items or None,
                    evidence_package=evidence_package,
                    action_decision=decision.action_decision if decision else None,
                    user_query=english_input
                )
                final_response_text = eval_result.repaired_text if eval_result else raw_response

            # ---------------------------------------------------------
            # 10. OUTPUT TRANSLATION (English -> User's Language)
            # ---------------------------------------------------------
            if (
                not inference_failed
                and final_response_text
                and getattr(settings, "ENABLE_TRANSLATION", True)
                and translation_service.needs_translation(detected_lang)
            ):
                final_response_text = translation_service.from_english(
                    final_response_text,
                    detected_lang
                )

            yield _emit(make_event(
                event_type=ConversationEventType.ASSISTANT_TEXT_COMPLETED,
                conversation_id=conv_id,
                turn_id=turn_id,
                payload={
                    "text": final_response_text,
                    "token_count": token_index,
                    "eval_score": getattr(eval_result, "score", 1.0),
                    "is_error": inference_failed
                }
            ))

            # ---------------------------------------------------------
            # 11. PERSISTENCE & LLM-VALIDATED MEMORY CLASSIFICATION
            # ---------------------------------------------------------
            adm_decision = None
            awareness_dict = _dump(decision.awareness)
            if not inference_failed and final_response_text.strip():
                from backend.services.llm_memory_extractor import extract_and_validate_memories_with_llm

                validated_memories = extract_and_validate_memories_with_llm(
                    user_input=english_input or user_input,
                    assistant_response=final_response_text,
                    existing_memories=memory.get("memories", []),
                    use_llm=True,
                    timeout_seconds=4.5,
                )

                _has_admitted_memory = len(validated_memories) > 0
                _primary_mem_type = (
                    TYPE_PERSONAL_MEMORY
                    if _has_admitted_memory
                    else "USER_CHAT"
                )
                adm_candidate = MemoryCandidate(
                    content=validated_memories[0]["content"] if _has_admitted_memory else user_input,
                    memory_type=_primary_mem_type,
                    source_type=SOURCE_USER
                )
                adm_decision = MemoryAdmissionEngine.evaluate_candidate(adm_candidate)

                canary_memory_manager.update_turn_memory(
                    memory=memory,
                    user_input=user_input,
                    response_text=final_response_text,
                    awareness_dict=awareness_dict,
                    conversation_id=conv_id,
                    is_canary_flag=turn_req.is_canary,
                    user_id=turn_req.user_id,
                    validated_candidates=validated_memories,
                )

                append_message_to_conversation(
                    conv_id=conv_id,
                    user_msg=user_input,
                    assistant_msg=final_response_text,
                    attachments=turn_req.attachments
                )

            # ---------------------------------------------------------
            # 12. FINALIZE AUDIO SYNTHESIS & VISEMES
            # ---------------------------------------------------------
            audio_base64 = None
            audio_duration = 0.0
            has_audio = False
            tts_latency_total_ms = 0.0

            if audio_chunk_results:
                has_audio = True
                audio_duration = sum(c.duration_seconds for c in audio_chunk_results)
                tts_latency_total_ms = sum(float(getattr(c, "latency_ms", 0.0) or 0.0) for c in audio_chunk_results)
                actual_voice_used = getattr(audio_chunk_results[-1], "voice_used", None) or (turn_req.voice_name or "af_heart")
                actual_provider = getattr(audio_chunk_results[-1], "provider", None) or "kokoro"
                actual_sample_rate = int(getattr(audio_chunk_results[-1], "sample_rate", 24000) or 24000)
                combined_wav = combine_wav_chunks([c.audio_bytes for c in audio_chunk_results])
                if combined_wav:
                    import base64
                    audio_base64 = base64.b64encode(combined_wav).decode("utf-8")

                yield _emit(make_event(
                    event_type=ConversationEventType.ASSISTANT_AUDIO_COMPLETED,
                    conversation_id=conv_id,
                    turn_id=turn_id,
                    payload={
                        "duration_seconds": round(audio_duration, 2),
                        "latency_ms": round(tts_latency_total_ms, 2),
                        "voice": actual_voice_used,
                        "provider": actual_provider,
                        "sample_rate": actual_sample_rate,
                        "has_audio": True,
                        "chunk_count": len(audio_chunk_results),
                        "ttfpa_ms": round(ttfpa_ms, 2)
                    }
                ))

                yield _emit(make_event(
                    event_type=ConversationEventType.ASSISTANT_VISEME_COMPLETED,
                    conversation_id=conv_id,
                    turn_id=turn_id,
                    payload={
                        "frame_count": len(all_viseme_frames),
                        "total_duration_sec": round(audio_duration, 3)
                    }
                ))
            elif tts_active:
                # Synthesize full final response (handles translated TE/KN or unpunctuated mock streams)
                if needs_post_translation and final_response_text.strip():
                    tts_lang_res = tts_service.synthesize_response(
                        text=final_response_text,
                        voice=turn_req.voice_name or "af_heart",
                        speed=turn_req.voice_speed or 1.0,
                        conversation_id=conv_id,
                        request_id=req_id,
                        language=detected_lang,
                    )
                    if tts_lang_res and tts_lang_res.audio_bytes:
                        import base64
                        has_audio = True
                        audio_duration = tts_lang_res.duration_seconds
                        tts_latency_total_ms = float(getattr(tts_lang_res, "latency_ms", 0.0) or 0.0)
                        audio_base64 = base64.b64encode(tts_lang_res.audio_bytes).decode("utf-8")
                else:
                    clean_for_speech = normalize_text_for_speech(final_response_text)
                    if clean_for_speech:
                        fallback_chunk = SentenceChunk(
                            chunk_id=f"chk_{uuid.uuid4().hex[:10]}",
                            sequence_number=1,
                            text=final_response_text,
                            spoken_text=clean_for_speech,
                            is_final=True
                        )
                        for audio_evt in _synthesize_sentence_chunks([fallback_chunk]):
                            yield audio_evt
                        if audio_chunk_results:
                            has_audio = True
                            audio_duration = audio_chunk_results[0].duration_seconds
                            tts_latency_total_ms = sum(float(getattr(c, "latency_ms", 0.0) or 0.0) for c in audio_chunk_results)
                            audio_base64 = audio_chunk_results[0].audio_base64
                if has_audio:
                    resolved_voice_meta = (
                        getattr(audio_chunk_results[-1], "voice_used", None)
                        if audio_chunk_results else (getattr(tts_lang_res, "voice", None) if needs_post_translation and final_response_text.strip() else None)
                    ) or (turn_req.voice_name or "af_heart")
                    resolved_provider_meta = (
                        getattr(audio_chunk_results[-1], "provider", None)
                        if audio_chunk_results else (getattr(tts_lang_res, "provider", None) if needs_post_translation and final_response_text.strip() else None)
                    ) or "kokoro"
                    resolved_sr_meta = int(
                        (
                            getattr(audio_chunk_results[-1], "sample_rate", 24000)
                            if audio_chunk_results else (getattr(tts_lang_res, "sample_rate", 24000) if needs_post_translation and final_response_text.strip() else 24000)
                        ) or 24000
                    )
                    if not audio_started_emitted:
                        audio_started_emitted = True
                        yield _emit(make_event(
                            event_type=ConversationEventType.ASSISTANT_AUDIO_STARTED,
                            conversation_id=conv_id,
                            turn_id=turn_id,
                            payload={
                                "voice": resolved_voice_meta,
                                "provider": resolved_provider_meta,
                                "sample_rate": resolved_sr_meta,
                                "speed": turn_req.voice_speed or 1.0,
                                "ttfpa_ms": round(ttfpa_ms, 2),
                            }
                        ))
                    yield _emit(make_event(
                        event_type=ConversationEventType.ASSISTANT_AUDIO_COMPLETED,
                        conversation_id=conv_id,
                        turn_id=turn_id,
                        payload={
                            "duration_seconds": round(audio_duration, 2),
                            "latency_ms": round(
                                float(getattr(tts_lang_res, "latency_ms", 0.0) or 0.0)
                                if needs_post_translation and final_response_text.strip()
                                else sum(float(getattr(c, "latency_ms", 0.0) or 0.0) for c in audio_chunk_results),
                                2,
                            ),
                            "voice": resolved_voice_meta,
                            "provider": resolved_provider_meta,
                            "sample_rate": resolved_sr_meta,
                            "has_audio": True,
                            "chunk_count": 1,
                            "ttfpa_ms": round(ttfpa_ms, 2)
                        }
                    ))
                    if viseme_started_emitted:
                        yield _emit(make_event(
                            event_type=ConversationEventType.ASSISTANT_VISEME_COMPLETED,
                            conversation_id=conv_id,
                            turn_id=turn_id,
                            payload={
                                "frame_count": len(all_viseme_frames),
                                "total_duration_sec": round(audio_duration, 3),
                            }
                        ))

            # ---------------------------------------------------------
            # 13. TURN COMPLETED EVENT & CACHE REGISTRATION
            # ---------------------------------------------------------
            _ensure_speech_behavior()
            if not has_audio:
                context_behavior_engine.on_turn_completed(
                    conversation_id=conv_id,
                    turn_id=turn_id,
                )
            avatar_stream_manager.sync_broadcast("avatar.state", {
                "state": "IDLE" if not has_audio else "SPEAKING",
                "turn_id": turn_id,
                "conversation_id": conv_id
            })

            completed_event = make_event(
                event_type=ConversationEventType.TURN_COMPLETED,
                conversation_id=conv_id,
                turn_id=turn_id,
                payload={
                    "status": "success",
                    "is_error": inference_failed,
                    "total_tokens": token_index,
                    "model": selected_model,
                    "task": current_task
                }
            )
            yield _emit(completed_event)

            # Package canonical TurnResult
            turn_result = TurnResult(
                turn_id=turn_id,
                conversation_id=conv_id,
                response_text=final_response_text,
                intent=current_task,
                conversation_mode=decision.conversation_mode,
                selected_model=selected_model,
                detected_language=detected_lang,
                output_language=detected_lang,
                language_profile=lang_profile.to_dict(),
                asr_metadata=asr_meta or None,
                routing_decision=_dump(decision),
                awareness=awareness_dict,
                plan=_dump(plan),
                evaluation=_dump(eval_result),
                behavior_command=behavior_dict,
                action_decision=_dump(decision.action_decision) if getattr(decision, "action_decision", None) else None,
                evidence_items=[_dump(e) for e in evidence_items] if evidence_items else None,
                evidence_package=_dump(evidence_package) if evidence_package else None,
                research_result=_dump(research_result_obj) if research_result_obj else None,
                memory_admission=_dump(adm_decision),
                has_audio=has_audio,
                audio_base64=audio_base64,
                audio_duration_sec=audio_duration,
                tts_latency_ms=round(tts_latency_total_ms, 2),
                audio_chunks=[c.to_dict() for c in audio_chunk_results],
                viseme_frames=[f.to_dict() for f in all_viseme_frames],
                ttfpa_ms=ttfpa_ms,
                voice_used=(getattr(audio_chunk_results[-1], "voice_used", None) if audio_chunk_results else None) or (turn_req.voice_name or "af_heart"),
                events=list(streamed_events),
                capability_route=cap_dict,
                pending_consent=pending_consent_dict,
                grounding_sources=grounding_sources_list,
                retrieved_at=retrieved_at_str,
                success=True
            )

            idempotency_manager.complete_turn(conv_id, turn_id, turn_result)

        except Exception as e:
            idempotency_manager.release_turn(conv_id, turn_id)
            avatar_stream_manager.sync_broadcast("avatar.state", {
                "state": "IDLE",
                "turn_id": turn_id,
                "conversation_id": conv_id
            })
            err_msg = str(e)
            yield _emit(make_event(
                event_type=ConversationEventType.TURN_FAILED,
                conversation_id=conv_id,
                turn_id=turn_id,
                payload={"error": err_msg}
            ))
        finally:
            self._unregister_turn_token(conv_id, turn_id)

    def execute_sync(self, turn_req: TurnRequest) -> TurnResult:
        """
        Executes a turn synchronously by driving the shared execute_stream pipeline,
        accumulating the result and returning a canonical TurnResult.
        Guarantees that synchronous calls run the exact same logic and BehaviorPlanner
        as streaming turns.
        """
        accumulated_text = ""
        events: List[ConversationEvent] = []
        behavior_cmd: Optional[Dict[str, Any]] = None
        plan_dict: Optional[Dict[str, Any]] = None
        eval_dict: Optional[Dict[str, Any]] = None
        awareness_dict: Optional[Dict[str, Any]] = None
        routing_dict: Optional[Dict[str, Any]] = None
        selected_model = "phi3:latest"
        intent = "chat"
        mode = "casual"
        detected_language = "en"
        has_audio = False
        audio_base64 = None
        audio_duration = 0.0
        tts_latency_ms = 0.0
        audio_chunks: List[Dict[str, Any]] = []
        viseme_frames: List[Dict[str, Any]] = []
        ttfpa_ms = 0.0
        error_msg = None

        for event in self.execute_stream(turn_req):
            events.append(event)
            evt_type = event.event_type

            if evt_type == ConversationEventType.ASSISTANT_TEXT_DELTA:
                accumulated_text += event.payload.get("delta", "")
            elif evt_type == ConversationEventType.ASSISTANT_TEXT_COMPLETED:
                accumulated_text = event.payload.get("text", accumulated_text)
            elif evt_type == ConversationEventType.ASSISTANT_BEHAVIOR:
                behavior_cmd = event.payload
            elif evt_type == ConversationEventType.ASSISTANT_THINKING:
                selected_model = event.payload.get("model", selected_model)
                intent = event.payload.get("task", intent)
                mode = event.payload.get("mode", mode)
                detected_language = event.payload.get("detected_language", detected_language)
            elif evt_type == ConversationEventType.ASSISTANT_AUDIO_CHUNK:
                has_audio = True
                audio_chunks.append(event.payload)
                if not audio_base64 and event.payload.get("audio_base64"):
                    audio_base64 = event.payload.get("audio_base64")
            elif evt_type == ConversationEventType.ASSISTANT_VISEME_FRAME:
                viseme_frames.append(event.payload)
            elif evt_type == ConversationEventType.ASSISTANT_AUDIO_COMPLETED:
                has_audio = True
                audio_duration = event.payload.get("duration_seconds", 0.0)
                ttfpa_ms = event.payload.get("ttfpa_ms", ttfpa_ms)
                tts_latency_ms += float(event.payload.get("latency_ms", 0.0) or 0.0)
            elif evt_type == ConversationEventType.TURN_COMPLETED:
                if event.payload.get("status") == "error":
                    error_msg = event.payload.get("error", "Inference failed")
            elif evt_type == ConversationEventType.TURN_FAILED:
                error_msg = event.payload.get("error", "Turn processing failed")

        # Check if completed TurnResult is cached
        cached = idempotency_manager.get_cached_result(turn_req.conversation_id, turn_req.turn_id)
        if cached:
            cached.events = events
            return cached

        return TurnResult(
            turn_id=turn_req.turn_id,
            conversation_id=turn_req.conversation_id,
            response_text=accumulated_text,
            intent=intent,
            conversation_mode=mode,
            selected_model=selected_model,
            detected_language=detected_language,
            output_language=detected_language,
            language_profile=None,
            asr_metadata=getattr(turn_req, "asr_metadata", None),
            routing_decision=routing_dict,
            awareness=awareness_dict,
            plan=plan_dict,
            evaluation=eval_dict,
            behavior_command=behavior_cmd,
            has_audio=has_audio,
            audio_base64=audio_base64,
            audio_duration_sec=audio_duration,
            tts_latency_ms=round(tts_latency_ms, 2),
            audio_chunks=audio_chunks,
            viseme_frames=viseme_frames,
            ttfpa_ms=ttfpa_ms,
            voice_used=turn_req.voice_name or "af_heart",
            events=events,
            success=error_msg is None,
            error=error_msg
        )


# Global singleton pipeline instance
unified_turn_pipeline = UnifiedTurnPipeline()
