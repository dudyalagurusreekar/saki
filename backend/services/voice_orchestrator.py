"""
Saki Unified Voice Orchestrator (Sprint 8)

Coordinates the complete end-to-end voice conversation pipeline:
Microphone / VAD (Sprint 6) -> Faster-Whisper STT (Sprint 7/8) -> Existing Saki Cognitive Brain (chat/orchestrator/memory) -> Kokoro TTS (Sprint 5) -> Audio Output.

Operates 100% locally with zero external network transmission.
Ensures zero architectural bifurcation: voice requests use the exact same conversation context,
memory store, persona modulation, and model routing as text chat.
"""

import io
import time
import base64
import threading
from typing import Optional, Dict, Any, List, Union
from dataclasses import dataclass, field

import numpy as np

# Core services
from backend.services.microphone_service import microphone_service, SpeechSegment, MicState
from backend.services.stt_service import stt_service, STTTranscriptionResult
from backend.services.tts_service import tts_service, TTSAudioResult, TTSLifecycleState
from backend.services.interruption_controller import interruption_controller, InterruptionRecord, InterruptionTelemetry
from backend.services.memory_service import load_memory, update_memory
from backend.services.multilingual_service import multilingual_service, LanguageProfile
from backend.routes.chat import ChatRequest, chat
from backend.core.config import settings

# Saki Unified Event System
try:
    from backend.core.events import SakiState, SakiEventType, SakiEvent
    from backend.services.event_system import saki_event_manager
    EVENTS_AVAILABLE = True
except ImportError:
    saki_event_manager = None
    EVENTS_AVAILABLE = False


@dataclass
class VoiceTurnResult:
    """Represents the complete result of a unified voice interaction turn."""
    transcript: str = ""
    response_text: str = ""
    conversation_id: str = "voice-session"
    request_id: str = ""
    selected_model: str = "phi3:latest"
    task_type: str = "casual_chat"
    conversation_mode: str = "casual"
    detected_language: str = "en"
    language_confidence: float = 1.0
    output_language: str = "en"
    language_profile: Dict[str, Any] = field(default_factory=dict)
    audio_bytes: Optional[bytes] = None
    audio_base64: Optional[str] = None
    audio_duration_sec: float = 0.0
    audio_sample_rate: int = 24000
    voice_used: str = "af_heart"
    tts_provider: str = "kokoro"
    asr_metadata: Dict[str, Any] = field(default_factory=dict)
    stt_latency_ms: float = 0.0
    llm_latency_ms: float = 0.0
    tts_latency_ms: float = 0.0
    total_latency_ms: float = 0.0
    memory_count: int = 0
    emotion: str = "friendly"
    semantic_intent: str = ""
    behavior_command: Optional[Dict[str, Any]] = None
    interrupted: bool = False
    interrupted_at_sec: float = 0.0
    success: bool = True
    error: Optional[str] = None

    @property
    def has_audio(self) -> bool:
        return self.audio_bytes is not None and len(self.audio_bytes) > 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "transcript": self.transcript,
            "response_text": self.response_text,
            "conversation_id": self.conversation_id,
            "request_id": self.request_id,
            "selected_model": self.selected_model,
            "task_type": self.task_type,
            "conversation_mode": self.conversation_mode,
            "detected_language": self.detected_language,
            "language_confidence": round(self.language_confidence, 3),
            "output_language": self.output_language,
            "language_profile": self.language_profile,
            "has_audio": self.audio_bytes is not None and len(self.audio_bytes) > 0,
            "audio_duration_sec": round(self.audio_duration_sec, 3),
            "audio_sample_rate": self.audio_sample_rate,
            "voice_used": self.voice_used,
            "tts_provider": self.tts_provider,
            "asr_metadata": self.asr_metadata,
            "interrupted": self.interrupted,
            "interrupted_at_sec": round(self.interrupted_at_sec, 3),
            "latencies": {
                "stt_latency_ms": round(self.stt_latency_ms, 2),
                "llm_latency_ms": round(self.llm_latency_ms, 2),
                "tts_latency_ms": round(self.tts_latency_ms, 2),
                "total_latency_ms": round(self.total_latency_ms, 2)
            },
            "memory_count": self.memory_count,
            "success": self.success,
            "error": self.error
        }


class VoiceOrchestrator:
    """
    Coordinates end-to-end voice interactions through Saki's existing brain.
    """

    def __init__(self):
        self._turn_lock = threading.Lock()
        self._turn_generations: Dict[str, int] = {}
        self._is_session_active = False
        self._active_conversation_id: str = "voice-session"
        self._active_voice: str = "af_heart"
        self._total_voice_turns = 0
        self._voice_latencies: List[float] = []

    def interrupt_active_turn(
        self,
        conversation_id: str = "voice-session",
        reason: str = "manual_trigger"
    ) -> InterruptionRecord:
        """Explicitly cancels any active speech or playback for the conversation."""
        return interruption_controller.trigger_interruption(
            conversation_id=conversation_id,
            reason=reason,
            source="manual_trigger"
        )

    def execute_voice_turn(
        self,
        audio_input: Union[bytes, np.ndarray, SpeechSegment, str],
        conversation_id: str = "voice-session",
        voice: Optional[str] = None,
        speed: float = 1.0,
        play_locally: bool = False,
        request_id: Optional[str] = None,
        language: str = "auto",
        language_mode: str = "AUTO",
    ) -> VoiceTurnResult:
        """
        Executes a complete voice turn:
        1. Transcribes audio input via STT (Faster-Whisper).
        2. Routes transcript through existing Saki Brain (UnifiedTurnPipeline).
        3. Synthesizes voice response via TTS (Kokoro).
        4. Optionally plays speech locally on host speakers.
        5. Returns structured VoiceTurnResult with full telemetry.
        """
        turn_t0 = time.perf_counter()
        req_id = request_id or f"vturn_{int(time.time() * 1000)}"
        voice_id = voice or self._active_voice or "af_heart"

        from backend.services.conversation.pipeline import unified_turn_pipeline

        # 0. Non-blocking turn preemption: immediately signal cancellation on any prior
        #    active turn for this conversation and halt active speech synthesis/playback.
        tts_service.cancel_active_speech()
        unified_turn_pipeline.cancel_conversation_turns(conversation_id)
        with self._turn_lock:
            turn_gen = self._turn_generations.get(conversation_id, 0) + 1
            self._turn_generations[conversation_id] = turn_gen
            self._active_conversation_id = conversation_id
        cancel_token = unified_turn_pipeline.create_or_register_turn_token(conversation_id, req_id)

        def _is_superseded() -> bool:
            if cancel_token.is_set():
                return True
            with self._turn_lock:
                return self._turn_generations.get(conversation_id, 0) != turn_gen

        # -------------------------------------------------------------
        # STEP 1: SPEECH-TO-TEXT (STT)
        # -------------------------------------------------------------
        if EVENTS_AVAILABLE and saki_event_manager is not None:
            try:
                saki_event_manager.transition(
                    conversation_id=conversation_id,
                    request_id=req_id,
                    new_state=SakiState.PROCESSING,
                    activity="Transcribing user voice input...",
                    capability="SPEECH_TO_TEXT"
                )
            except Exception:
                pass

        from backend.services.resource_manager import resource_manager

        norm_mode = (language_mode or "AUTO").upper().strip()
        stt_lang = (
            norm_mode.lower()
            if norm_mode in ("EN", "TE", "KN")
            else (language if language and language != "auto" else "auto")
        )

        with resource_manager.acquire("stt_faster_whisper"):
            stt_res = stt_service.transcribe_speech(
                audio_input=audio_input,
                conversation_id=conversation_id,
                request_id=req_id,
                language=stt_lang,
            )

        stt_ms = stt_res.latency_ms
        transcript = stt_res.transcript.strip()

        if _is_superseded():
            total_ms = (time.perf_counter() - turn_t0) * 1000.0
            unified_turn_pipeline._unregister_turn_token(conversation_id, req_id)
            return VoiceTurnResult(
                transcript=transcript,
                response_text="",
                conversation_id=conversation_id,
                request_id=req_id,
                stt_latency_ms=stt_ms,
                total_latency_ms=total_ms,
                interrupted=True,
                success=True,
            )

        asr_metadata_payload = {
            "turn_id": req_id,
            "stt_language": stt_res.language,
            "stt_language_confidence": round(float(stt_res.language_probability), 3),
            "avg_logprob": stt_res.avg_logprob,
            "no_speech_prob": stt_res.no_speech_prob,
            "detected_script": stt_res.detected_script,
            "script_plausible": stt_res.script_plausible,
            "is_uncertain": stt_res.is_uncertain,
            "uncertainty_reason": stt_res.uncertainty_reason,
            "specialist_attempted": stt_res.specialist_attempted,
            "model_name": stt_res.model_name,
            "selected_candidate_model": stt_res.selected_candidate_model,
            "candidates": list(stt_res.candidates),
            "segments": list(stt_res.segments),
            "rtf": round(float(stt_res.rtf), 3),
        }

        # Handle empty transcript / unvoiced noise
        if not transcript:
            empty_target_lang = (
                norm_mode.lower()
                if norm_mode in ("EN", "TE", "KN")
                else (stt_res.language if stt_res.language in ("te", "kn", "en") else "en")
            )
            repeat_prompts = {
                "te": "క్షమించండి, మీ మాట స్పష్టంగా వినిపించలేదు. దయచేసి మళ్ళీ చెప్పగలరా?",
                "kn": "ಕ್ಷಮಿಸಿ, ನಿಮ್ಮ ಮಾತು ಸ್ಪಷ್ಟವಾಗಿ ಕೇಳಿಸಲಿಲ್ಲ. ದಯವಿಟ್ಟು ಮತ್ತೊಮ್ಮೆ ಹೇಳಬಹುದಾ?",
                "en": "I didn't catch that clearly. Could you please speak again?",
            }
            fallback_msg = repeat_prompts.get(empty_target_lang, repeat_prompts["en"])
            tts_audio_bytes = None
            audio_dur_sec = 0.0
            audio_sr = 22050 if empty_target_lang in ("te", "kn") else 24000
            b64_audio = None
            tts_prov = "piper_indic_onnx" if empty_target_lang in ("te", "kn") else "kokoro"
            fallback_voice = (
                getattr(settings, "SAKI_TTS_VOICE_TE", "te_saki")
                if empty_target_lang == "te"
                else getattr(settings, "SAKI_TTS_VOICE_KN", "kn_saki")
                if empty_target_lang == "kn"
                else voice_id
            )

            empty_tts_ms = 0.0
            try:
                with resource_manager.acquire("tts_kokoro"):
                    if play_locally:
                        tts_res = tts_service.synthesize_and_play(
                            text=fallback_msg,
                            voice=fallback_voice,
                            speed=speed,
                            conversation_id=conversation_id,
                            request_id=req_id,
                            language=empty_target_lang
                        )
                    else:
                        tts_res = tts_service.synthesize_response(
                            text=fallback_msg,
                            voice=fallback_voice,
                            speed=speed,
                            conversation_id=conversation_id,
                            request_id=req_id,
                            language=empty_target_lang
                        )
                    tts_audio_bytes = tts_res.audio_bytes
                    audio_dur_sec = tts_res.duration_seconds
                    empty_tts_ms = float(getattr(tts_res, "latency_ms", 0.0) or 0.0)
                    audio_sr = tts_res.sample_rate or audio_sr
                    tts_prov = tts_res.provider
                    fallback_voice = tts_res.voice or fallback_voice
                    if tts_audio_bytes:
                        b64_str = base64.b64encode(tts_audio_bytes).decode("utf-8")
                        b64_audio = f"data:audio/wav;base64,{b64_str}"
            except Exception:
                pass

            total_ms = (time.perf_counter() - turn_t0) * 1000.0
            unified_turn_pipeline._unregister_turn_token(conversation_id, req_id)
            if EVENTS_AVAILABLE and saki_event_manager is not None:
                try:
                    saki_event_manager.transition(
                        conversation_id=conversation_id,
                        request_id=req_id,
                        new_state=SakiState.IDLE,
                        activity="No speech detected in audio frame.",
                        capability="VOICE_PIPELINE"
                    )
                except Exception:
                    pass

            empty_profile = multilingual_service.classify_text(
                "",
                stt_language=stt_res.language,
                stt_confidence=stt_res.language_probability,
                stt_uncertain=True,
                script_plausible=False,
                language_mode=norm_mode,
                uncertainty_reason=stt_res.uncertainty_reason or "empty_transcript",
            )
            return VoiceTurnResult(
                transcript="",
                response_text=fallback_msg,
                conversation_id=conversation_id,
                request_id=req_id,
                selected_model="clarification_gate",
                detected_language=empty_target_lang,
                language_confidence=float(stt_res.language_probability),
                output_language=empty_target_lang,
                language_profile=empty_profile.to_dict(),
                audio_bytes=tts_audio_bytes,
                audio_base64=b64_audio,
                audio_duration_sec=audio_dur_sec,
                audio_sample_rate=audio_sr,
                voice_used=fallback_voice,
                tts_provider=tts_prov,
                asr_metadata=asr_metadata_payload,
                stt_latency_ms=stt_ms,
                tts_latency_ms=empty_tts_ms,
                total_latency_ms=total_ms,
                success=True
            )

        # -------------------------------------------------------------
        # STEP 1.5: MULTILINGUAL SCRIPT & TRANSCRIPT CLASSIFICATION
        # -------------------------------------------------------------
        in_lang_profile = multilingual_service.classify_text(
            transcript,
            stt_language=stt_res.language,
            stt_confidence=stt_res.language_probability,
            stt_uncertain=stt_res.is_uncertain,
            script_plausible=stt_res.script_plausible,
            language_mode=norm_mode,
            uncertainty_reason=stt_res.uncertainty_reason,
        )
        target_lang_profile = multilingual_service.determine_target_response_language(
            input_profile=in_lang_profile,
            user_query=transcript,
            manual_mode=norm_mode,
        )
        det_lang = target_lang_profile.language
        lang_confidence = target_lang_profile.confidence

        # -------------------------------------------------------------
        # STEP 2: SAKI BRAIN / CHAT PIPELINE EXECUTION (UNIFIED PIPELINE)
        # -------------------------------------------------------------
        t_llm_0 = time.perf_counter()
        from backend.services.brain_engine import brain_engine
        from brain.schemas import UnifiedTurnRequest, InputType

        unified_req = UnifiedTurnRequest(
            input_type=InputType.VOICE,
            text=transcript,
            conversation_id=conversation_id,
            turn_id=req_id,
            language_hint=det_lang,
            language_mode=norm_mode,
            enable_tts=True,
            voice=voice_id,
            speed=speed,
            is_voice_mode=True,
            voice_metadata={
                "stt_latency_ms": stt_ms,
                "play_locally": play_locally,
                "broadcast_avatar_audio_visemes": bool(play_locally),
                "stt_language": stt_res.language,
                "stt_language_confidence": float(stt_res.language_probability),
                "asr_metadata": asr_metadata_payload,
            }
        )

        chat_res = None
        turn_error: Optional[str] = None
        resolved_emotion = "friendly"
        resolved_semantic_intent = ""
        resolved_behavior_cmd: Optional[Dict[str, Any]] = None
        resolved_chunk_voice: Optional[str] = None
        resolved_chunk_prov: Optional[str] = None
        resolved_chunk_sr: Optional[int] = None

        try:
            chat_res = brain_engine.execute_turn(unified_req)
            final_text = chat_res.response
            selected_model = (chat_res.routing or {}).get("selected_model", "phi3:latest") if isinstance(chat_res.routing, dict) else getattr(chat_res.routing, "selected_model", "phi3:latest") if chat_res.routing else "phi3:latest"
            task_type = chat_res.intent or "casual_chat"
            conv_mode = chat_res.mode or "casual"
            awareness_dict = getattr(chat_res, "awareness", None) or {}
            if isinstance(awareness_dict, dict):
                emo_st = awareness_dict.get("emotional_state") or {}
                if isinstance(emo_st, dict) and emo_st.get("emotion"):
                    resolved_emotion = str(emo_st["emotion"])
            b_cmd = getattr(chat_res, "behavior_command", None)
            if isinstance(b_cmd, dict):
                resolved_behavior_cmd = dict(b_cmd)
                if b_cmd.get("intent"):
                    resolved_semantic_intent = str(b_cmd["intent"])
                if b_cmd.get("emotion"):
                    resolved_emotion = str(b_cmd["emotion"])
            b64_audio = chat_res.audio_base64
            tts_prov = (chat_res.tts_telemetry or {}).get("provider", "kokoro") if isinstance(chat_res.tts_telemetry, dict) else "kokoro"
            audio_dur_sec = (chat_res.tts_telemetry or {}).get("duration_seconds", 0.0) if isinstance(chat_res.tts_telemetry, dict) else 0.0
            effective_out_lang = chat_res.detected_language or det_lang
            if chat_res.detected_language:
                det_lang = chat_res.detected_language
            tts_ms = (chat_res.tts_telemetry or {}).get("latency_ms", 0.0) if isinstance(chat_res.tts_telemetry, dict) else 0.0
            if getattr(chat_res, "audio_chunks", None):
                last_chunk = chat_res.audio_chunks[-1]
                if isinstance(last_chunk, dict):
                    resolved_chunk_voice = last_chunk.get("voice_used") or resolved_chunk_voice
                    resolved_chunk_prov = last_chunk.get("provider") or resolved_chunk_prov
                    resolved_chunk_sr = last_chunk.get("sample_rate") or resolved_chunk_sr
                if tts_ms <= 0.0:
                    tts_ms = sum(
                        float(c.get("latency_ms", 0.0)) for c in chat_res.audio_chunks if isinstance(c, dict)
                    )
            if tts_ms <= 0.0 and getattr(chat_res, "ttfpa_ms", None):
                tts_ms = float(chat_res.ttfpa_ms or 0.0)
            if tts_ms <= 0.0 and hasattr(tts_service, "_last_telemetry") and getattr(tts_service, "_last_telemetry", None):
                last_tel_ms = float(getattr(tts_service._last_telemetry, "latency_ms", 0.0) or 0.0)
                if last_tel_ms > 0.0 and b64_audio:
                    tts_ms = last_tel_ms
            if resolved_chunk_prov:
                tts_prov = str(resolved_chunk_prov)
            if audio_dur_sec <= 0.0 and getattr(chat_res, "audio_chunks", None):
                audio_dur_sec = sum(
                    float(c.get("duration_seconds", 0.0)) for c in chat_res.audio_chunks if isinstance(c, dict)
                )

            tts_audio_bytes = None
            if b64_audio:
                try:
                    raw_b64 = b64_audio.split(",", 1)[1] if "," in b64_audio else b64_audio
                    tts_audio_bytes = base64.b64decode(raw_b64)
                except Exception:
                    pass

            if _is_superseded():
                total_ms = (time.perf_counter() - turn_t0) * 1000.0
                return VoiceTurnResult(
                    transcript=transcript,
                    response_text=final_text,
                    conversation_id=conversation_id,
                    request_id=req_id,
                    selected_model=selected_model,
                    task_type=task_type,
                    conversation_mode=conv_mode,
                    detected_language=det_lang,
                    output_language=effective_out_lang,
                    stt_latency_ms=stt_ms,
                    llm_latency_ms=(time.perf_counter() - t_llm_0) * 1000.0,
                    total_latency_ms=total_ms,
                    interrupted=True,
                    success=True,
                )

            # If play_locally requested and we have audio, play it
            if play_locally and tts_audio_bytes:
                try:
                    tts_service.playback_manager.play_wav_bytes_async(tts_audio_bytes)
                except Exception:
                    pass
        except Exception as e:
            turn_error = str(e)
            final_text = f"I encountered a temporary issue processing your query: {str(e)}"
            selected_model = "unknown"
            task_type = "error"
            conv_mode = "casual"
            effective_out_lang = det_lang
            tts_audio_bytes = None
            b64_audio = None
            audio_dur_sec = 0.0
            tts_prov = "kokoro"
            tts_ms = 0.0

        llm_ms = (time.perf_counter() - t_llm_0) * 1000.0
        total_ms = (time.perf_counter() - turn_t0) * 1000.0

        # -------------------------------------------------------------
        # STEP 4: TRANSITION TO IDLE (IF NOT PLAYING OR INTERRUPTED)
        # -------------------------------------------------------------
        if not play_locally and not _is_superseded() and EVENTS_AVAILABLE and saki_event_manager is not None:
            try:
                saki_event_manager.transition(
                    conversation_id=conversation_id,
                    request_id=req_id,
                    new_state=SakiState.ERROR if turn_error else SakiState.IDLE,
                    activity="Voice turn failed: " + turn_error if turn_error else "Voice turn complete. Ready for next turn.",
                    capability="VOICE_PIPELINE",
                    details={
                        "transcript": transcript,
                        "selected_model": selected_model,
                        "detected_language": det_lang,
                        "output_language": effective_out_lang,
                        "total_latency_ms": round(total_ms, 2),
                        "error": turn_error
                    }
                )
            except Exception:
                pass

        with self._turn_lock:
            self._total_voice_turns += 1
            self._voice_latencies.append(total_ms)
            if len(self._voice_latencies) > 50:
                self._voice_latencies.pop(0)

        mem_data = load_memory()
        mem_count = len(mem_data.get("conversation_history", []))

        resolved_voice = resolved_chunk_voice or voice_id
        resolved_sample_rate = int(resolved_chunk_sr or 24000)
        if chat_res and hasattr(chat_res, "tts_telemetry") and isinstance(chat_res.tts_telemetry, dict):
            resolved_voice = chat_res.tts_telemetry.get("voice", resolved_voice)
            resolved_sample_rate = int(chat_res.tts_telemetry.get("sample_rate") or resolved_sample_rate)
        elif tts_audio_bytes and len(tts_audio_bytes) > 44:
            try:
                import wave as _wave
                with _wave.open(io.BytesIO(tts_audio_bytes), "rb") as _wf:
                    resolved_sample_rate = int(_wf.getframerate() or 24000)
            except Exception:
                pass
        if resolved_voice == "af_heart" and effective_out_lang in ("te", "kn"):
            resolved_voice = (
                getattr(settings, "SAKI_TTS_VOICE_TE", "te_saki")
                if effective_out_lang == "te"
                else getattr(settings, "SAKI_TTS_VOICE_KN", "kn_saki")
            )
            tts_prov = "piper_indic_onnx"

        return VoiceTurnResult(
            transcript=transcript,
            response_text=final_text,
            conversation_id=conversation_id,
            request_id=req_id,
            selected_model=selected_model,
            task_type=task_type,
            conversation_mode=conv_mode,
            detected_language=det_lang,
            language_confidence=lang_confidence,
            output_language=effective_out_lang,
            language_profile=target_lang_profile.to_dict(),
            audio_bytes=tts_audio_bytes,
            audio_base64=b64_audio,
            audio_duration_sec=audio_dur_sec,
            audio_sample_rate=resolved_sample_rate,
            voice_used=resolved_voice,
            tts_provider=tts_prov,
            asr_metadata=asr_metadata_payload,
            stt_latency_ms=stt_ms,
            llm_latency_ms=llm_ms,
            tts_latency_ms=tts_ms,
            total_latency_ms=total_ms,
            memory_count=mem_count,
            emotion=resolved_emotion,
            semantic_intent=resolved_semantic_intent,
            behavior_command=resolved_behavior_cmd,
            interrupted=_is_superseded(),
            interrupted_at_sec=0.0,
            success=chat_res is not None and turn_error is None,
            error=turn_error
        )

    def start_voice_session(
        self,
        conversation_id: str = "voice-session",
        voice: str = "af_heart",
        device_index: Optional[int] = None
    ) -> bool:
        """Starts a live background microphone listening voice session with barge-in support."""
        with self._turn_lock:
            self._active_conversation_id = conversation_id
            self._active_voice = voice
            if device_index is not None:
                microphone_service.set_device(device_index)

            # Define speech callbacks with real-time barge-in interruption
            def handle_speech_start():
                if interruption_controller.is_saki_speaking(conversation_id):
                    interruption_controller.trigger_interruption(
                        conversation_id=conversation_id,
                        reason="user_speech_detected",
                        source="vad_speech_onset"
                    )

            def handle_speech_end(segment: SpeechSegment):
                # Run full voice turn in background worker thread
                threading.Thread(
                    target=self.execute_voice_turn,
                    args=(segment.audio_bytes, conversation_id, voice, 1.0, True),
                    daemon=True,
                    name="Saki-Voice-Turn-Worker"
                ).start()

            started = microphone_service.start_listening(
                on_speech_start=handle_speech_start,
                on_speech_end=handle_speech_end
            )
            self._is_session_active = started
            return started

    def stop_voice_session(self) -> bool:
        """Safely stops active voice session and halts audio capture and playback."""
        with self._turn_lock:
            microphone_service.stop_listening()
            tts_service.cancel_active_speech()
            self._is_session_active = False
            return True

    def get_status(self) -> Dict[str, Any]:
        """Gathers unified status across microphone, VAD, STT, LLM, TTS, and Interruption Controller."""
        mic_tel = microphone_service.get_telemetry()
        stt_tel = stt_service.get_telemetry()
        tts_stat = tts_service.get_status()
        intr_tel = interruption_controller.get_telemetry()

        avg_turn_lat = (
            sum(self._voice_latencies) / len(self._voice_latencies)
            if self._voice_latencies else 0.0
        )

        return {
            "is_session_active": self._is_session_active,
            "active_conversation_id": self._active_conversation_id,
            "active_voice": self._active_voice,
            "total_voice_turns": self._total_voice_turns,
            "avg_turn_latency_ms": round(avg_turn_lat, 2),
            "microphone": mic_tel.to_dict(),
            "stt": stt_tel.to_dict(),
            "tts": tts_stat,
            "interruption": intr_tel.to_dict()
        }


# Global Singleton Voice Orchestrator Instance
voice_orchestrator = VoiceOrchestrator()
