"""
Saki Streaming Audio Synthesizer (Phase 3.3)
===========================================
Coordinates sentence-chunked speech synthesis and phoneme-to-viseme alignment.
Synthesizes incoming SentenceChunks into 24kHz WAV audio via Kokoro ONNX,
extracts synchronized VisemeFrames, encodes Base64 audio payloads, tracks
Time-To-First-Playable-Audio (TTFPA), and manages thread-safe speech playback
telemetry for Godot avatar polling.
"""

import time
import base64
import threading
from typing import List, Dict, Optional, Any
from dataclasses import dataclass, field

from backend.services.tts_service import tts_service, TTSAudioResult, normalize_text_for_speech, indic_to_phonetic_latin
from backend.services.audio.sentence_chunker import SentenceChunk
from backend.services.audio.phoneme_aligner import VisemeFrame, phoneme_viseme_aligner


@dataclass
class AudioChunkResult:
    """Discrete audio chunk with synchronized visemes and wire payloads."""
    chunk_id: str
    sequence_number: int
    text: str
    spoken_text: str
    audio_bytes: bytes
    audio_base64: str
    sample_rate: int = 24000
    duration_seconds: float = 0.0
    voice_used: str = "af_heart"
    provider: str = "kokoro"
    viseme_frames: List[VisemeFrame] = field(default_factory=list)
    is_final: bool = False
    latency_ms: float = 0.0
    ttfpa_ms: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "chunk_id": self.chunk_id,
            "sequence_number": self.sequence_number,
            "text": self.text,
            "spoken_text": self.spoken_text,
            "duration_seconds": round(self.duration_seconds, 3),
            "sample_rate": self.sample_rate,
            "voice_used": self.voice_used,
            "provider": self.provider,
            "audio_base64": self.audio_base64,
            "is_final": self.is_final,
            "latency_ms": round(self.latency_ms, 2),
            "ttfpa_ms": round(self.ttfpa_ms, 2),
            "audio_size_bytes": len(self.audio_bytes),
            "viseme_count": len(self.viseme_frames),
            "visemes": [f.to_dict() for f in self.viseme_frames]
        }


class ActiveSpeechTracker:
    """
    Thread-safe runtime tracker for Saki's active speech and viseme states.
    Allows Godot avatar runtime to poll instantaneous viseme blend shapes and speech status.
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._is_speaking: bool = False
        self._turn_id: Optional[str] = None
        self._conversation_id: Optional[str] = None
        self._current_chunk_id: Optional[str] = None
        self._active_viseme: str = "Rest"
        self._blendshape_targets: Dict[str, float] = {"Viseme_Rest": 1.0, "AA": 0.0}
        self._speech_start_time: float = 0.0
        self._speech_end_time: float = 0.0
        self._current_frames: List[VisemeFrame] = []

    def start_speech(self, turn_id: str, conv_id: str, chunk: AudioChunkResult):
        """Notifies the tracker that a chunk has started playback."""
        with self._lock:
            now = time.time()
            self._is_speaking = True
            self._turn_id = turn_id
            self._conversation_id = conv_id
            self._current_chunk_id = chunk.chunk_id
            self._speech_start_time = now
            self._speech_end_time = now + chunk.duration_seconds
            self._current_frames = list(chunk.viseme_frames)
            if chunk.viseme_frames:
                first = chunk.viseme_frames[0]
                self._active_viseme = first.viseme
                self._blendshape_targets = first.blendshape_targets

    def stop_speech(self, turn_id: Optional[str] = None):
        """Marks speech as stopped or completed."""
        with self._lock:
            if turn_id is None or self._turn_id == turn_id:
                self._is_speaking = False
                self._current_chunk_id = None
                self._active_viseme = "Rest"
                self._blendshape_targets = {"Rest": 1.0, "Viseme_Rest": 1.0}
                self._current_frames = []

    def get_status(self) -> Dict[str, Any]:
        """Calculates instantaneous viseme and blend shapes at current wall-clock time."""
        with self._lock:
            now = time.time()
            if not self._is_speaking or now > self._speech_end_time:
                return {
                    "is_speaking": False,
                    "active_viseme": "Rest",
                    "blendshape_targets": {"Rest": 1.0, "Viseme_Rest": 1.0},
                    "chunk_id": None,
                    "turn_id": self._turn_id,
                    "remaining_duration_sec": 0.0
                }

            # Calculate offset into the current audio chunk
            offset_sec = now - self._speech_start_time
            active_v = "Rest"
            targets = {"Rest": 1.0, "Viseme_Rest": 1.0}

            for frame in self._current_frames:
                frame_end = frame.start_time + frame.duration
                if frame.start_time <= offset_sec <= frame_end:
                    active_v = frame.viseme
                    targets = frame.blendshape_targets
                    break

            return {
                "is_speaking": True,
                "active_viseme": active_v,
                "blendshape_targets": targets,
                "chunk_id": self._current_chunk_id,
                "turn_id": self._turn_id,
                "remaining_duration_sec": max(0.0, round(self._speech_end_time - now, 3))
            }


class StreamingAudioSynthesizer:
    """
    Coordinates incremental speech synthesis and viseme extraction for streaming turns.
    """

    def __init__(self):
        self.speech_tracker = ActiveSpeechTracker()

    def synthesize_chunk(
        self,
        chunk: SentenceChunk,
        voice: str = "af_heart",
        speed: float = 1.0,
        turn_start_time: Optional[float] = None,
        cancel_token: Optional[threading.Event] = None,
        language: Optional[str] = None,
    ) -> Optional[AudioChunkResult]:
        """
        Synthesizes a single SentenceChunk into an AudioChunkResult with aligned visemes.
        Routes Telugu/Kannada chunks via language-aware TTSServiceManager while preserving
        the low-latency Kokoro fast path for English turns.
        """
        if cancel_token and cancel_token.is_set():
            return None

        clean_text = chunk.spoken_text or normalize_text_for_speech(chunk.text)
        if not clean_text or not clean_text.strip():
            clean_text = "I have noted that."

        resolved_lang = (language or "").lower().strip()
        if any("\u0C00" <= ch <= "\u0C7F" for ch in clean_text):
            resolved_lang = "te"
        elif any("\u0C80" <= ch <= "\u0CFF" for ch in clean_text):
            resolved_lang = "kn"
        elif resolved_lang not in ("te", "kn"):
            resolved_lang = "en"

        t0 = time.time()

        # Language-aware synthesis: Indic routes through IndicTTSProvider (Piper Indic / IndicParler)
        try:
            if resolved_lang in ("te", "kn"):
                tts_res = tts_service.synthesize_response(
                    text=clean_text,
                    voice=voice if voice in ("te_saki", "kn_saki") else None,
                    speed=speed,
                    request_id=chunk.chunk_id,
                    language=resolved_lang,
                )
            elif hasattr(tts_service, "kokoro") and tts_service.kokoro and tts_service.kokoro.is_available():
                tts_res: TTSAudioResult = tts_service.kokoro.synthesize(
                    text=clean_text,
                    voice=voice,
                    speed=speed,
                    cancel_token=cancel_token
                )
            else:
                tts_res: TTSAudioResult = tts_service.synthesize(
                    text=clean_text,
                    language=resolved_lang,
                    voice=voice,
                    speed=speed,
                    turn_id=chunk.chunk_id,
                )
        except Exception as e:
            if cancel_token and cancel_token.is_set():
                return None
            raise RuntimeError(f"Streaming TTS synthesis error: {e}")

        if cancel_token and cancel_token.is_set():
            return None

        t_synth_end = time.time()
        chunk_latency_ms = (t_synth_end - t0) * 1000.0
        ttfpa_ms = (t_synth_end - turn_start_time) * 1000.0 if turn_start_time else chunk_latency_ms

        # Run phoneme-to-viseme alignment (phoneticize Indic scripts so mouth shapes match articulation)
        align_text = indic_to_phonetic_latin(clean_text) if resolved_lang in ("te", "kn") else clean_text
        viseme_frames = phoneme_viseme_aligner.align(
            text=align_text or clean_text,
            audio_bytes=tts_res.audio_bytes,
            sample_rate=tts_res.sample_rate,
            chunk_id=chunk.chunk_id
        )

        # Base64 encode for wire transmission
        audio_b64 = base64.b64encode(tts_res.audio_bytes).decode("utf-8")

        return AudioChunkResult(
            chunk_id=chunk.chunk_id,
            sequence_number=chunk.sequence_number,
            text=chunk.text,
            spoken_text=clean_text,
            audio_bytes=tts_res.audio_bytes,
            audio_base64=audio_b64,
            sample_rate=tts_res.sample_rate,
            duration_seconds=tts_res.duration_seconds,
            voice_used=getattr(tts_res, "voice", voice) or voice,
            provider=getattr(tts_res, "provider", "kokoro") or "kokoro",
            viseme_frames=viseme_frames,
            is_final=chunk.is_final,
            latency_ms=chunk_latency_ms,
            ttfpa_ms=ttfpa_ms
        )


# Global singleton streaming synthesizer
streaming_synthesizer = StreamingAudioSynthesizer()
active_speech_tracker = streaming_synthesizer.speech_tracker
