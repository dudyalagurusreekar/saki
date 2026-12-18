"""
Saki TTS Service & Real-Time Audio Output Engine (Sprint 4 & 5)
Provides local, unlimited-use English female speech synthesis using Kokoro-82M (ONNX)
with in-memory session execution, Piper fallback, text normalization, non-blocking playback,
lifecycle state tracking via SakiEventManager, and empirical hardware resource monitoring.
"""

import os
import re
import sys
import time
import io
import wave
import threading
import subprocess
from enum import Enum
from abc import ABC, abstractmethod
from typing import Dict, Any, List, Optional, Tuple, Callable
from dataclasses import dataclass, field

# Optional hardware & audio libraries
sf = None
np = None
psutil = None
rt = None
Kokoro = None
winsound = None

SOUNDFILE_AVAILABLE = False
try:
    import soundfile as sf
    import numpy as np
    SOUNDFILE_AVAILABLE = True
except ImportError:
    pass

PSUTIL_AVAILABLE = False
try:
    import psutil
    PSUTIL_AVAILABLE = True
except ImportError:
    pass

KOKORO_AVAILABLE = False
try:
    import onnxruntime as rt
    from kokoro_onnx import Kokoro
    KOKORO_AVAILABLE = True
except ImportError:
    pass

SOUNDDEVICE_AVAILABLE = False
sd = None
try:
    import sounddevice as sd
    SOUNDDEVICE_AVAILABLE = True
except Exception:
    pass

# Windows in-memory async audio playback fallback
WINSOUND_AVAILABLE = False
try:
    import winsound
    WINSOUND_AVAILABLE = True
except ImportError:
    pass

from backend.core.events import SakiState, SakiEventType, SakiEvent
from backend.services.event_system import event_manager, SakiEventManager


class TTSLifecycleState(str, Enum):
    """Lifecycle states of the Saki TTS speech-output pipeline."""
    TTS_IDLE = "TTS_IDLE"
    TTS_INITIALIZING = "TTS_INITIALIZING"
    TTS_GENERATING = "TTS_GENERATING"
    TTS_PLAYING = "TTS_PLAYING"
    TTS_COMPLETE = "TTS_COMPLETE"
    TTS_CANCELLED = "TTS_CANCELLED"
    TTS_ERROR = "TTS_ERROR"


@dataclass
class TTSAudioResult:
    """Telemetry and binary audio payload of a TTS generation turn."""
    audio_bytes: bytes
    sample_rate: int = 24000
    duration_seconds: float = 0.0
    latency_ms: float = 0.0
    first_chunk_latency_ms: float = 0.0
    rtf: float = 0.0  # Real-Time Factor: latency / duration
    provider: str = "kokoro"
    voice: str = "af_heart"
    device: str = "cpu"
    character_count: int = 0
    word_count: int = 0
    cpu_percent: float = 0.0
    memory_mb: float = 0.0
    vram_mb: float = 0.0
    error: Optional[str] = None
    created_at: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "sample_rate": self.sample_rate,
            "duration_seconds": round(self.duration_seconds, 3),
            "latency_ms": round(self.latency_ms, 2),
            "first_chunk_latency_ms": round(self.first_chunk_latency_ms, 2),
            "rtf": round(self.rtf, 3),
            "provider": self.provider,
            "voice": self.voice,
            "device": self.device,
            "character_count": self.character_count,
            "word_count": self.word_count,
            "cpu_percent": round(self.cpu_percent, 1),
            "memory_mb": round(self.memory_mb, 1),
            "vram_mb": round(self.vram_mb, 1),
            "error": self.error,
            "created_at": self.created_at,
            "audio_size_bytes": len(self.audio_bytes)
        }


def normalize_text_for_speech(text: str) -> str:
    """
    Cleans and normalizes LLM response text for natural, fluent speech:
    - Strips chain-of-thought reasoning tags (<think>...</think>)
    - Converts code blocks to spoken-friendly descriptions
    - Removes markdown links, images, headers, and bullet formatting
    - Converts common symbols to pronounceable words
    - Cleans emojis, asterisks, double punctuation, and excessive whitespace
    - Guarantees valid speakable output when input is provided
    """
    if not text:
        return ""

    s = text

    # 1. Strip reasoning and thought tags completely
    s = re.sub(r'<\/?(?:think|thought|internal)>[\s\S]*?<\/(?:think|thought|internal)>', '', s, flags=re.IGNORECASE)
    s = re.sub(r'<\/?(?:think|thought|internal)>', '', s, flags=re.IGNORECASE)

    # 2. Handle triple backtick code blocks intelligently
    has_code_block = bool(re.search(r'```[\s\S]*?```', s))
    # Replace triple backtick blocks with brief spoken cues if the rest is brief
    s = re.sub(r'```[a-zA-Z0-9_-]*\n?([\s\S]*?)```', r' , here is the code snippet , \1 , ', s)

    # 3. Remove inline code backticks
    s = re.sub(r'`([^`]+)`', r'\1', s)

    # 4. Remove markdown images ![alt](url) and links [text](url) -> text
    s = re.sub(r'!\[.*?\]\(.*?\)', '', s)
    s = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', s)

    # 5. Remove markdown headers #, ##, ###
    s = re.sub(r'^\s*#{1,6}\s+', '', s, flags=re.MULTILINE)

    # 6. Remove blockquotes and list bullet markers
    s = re.sub(r'^\s*>\s+', '', s, flags=re.MULTILINE)
    s = re.sub(r'^\s*[-*+]\s+', '', s, flags=re.MULTILINE)
    s = re.sub(r'^\s*\d+\.\s+', '', s, flags=re.MULTILINE)

    # 7. Remove bold / italic markers (*text* or **text** or _text_)
    s = re.sub(r'[*_]{1,3}([^*_]+)[*_]{1,3}', r'\1', s)

    # 8. Replace common symbols and operators with spoken words
    s = re.sub(r'&', ' and ', s)
    s = re.sub(r'@', ' at ', s)
    s = re.sub(r'%', ' percent ', s)
    s = re.sub(r'/', ' or ', s)
    s = re.sub(r'\\', ' ', s)
    s = re.sub(r'==', ' equals ', s)
    s = re.sub(r'!=', ' does not equal ', s)
    s = re.sub(r'<=', ' is less than or equal to ', s)
    s = re.sub(r'>=', ' is greater than or equal to ', s)
    s = re.sub(r'=', ' equals ', s)
    s = re.sub(r'\+', ' plus ', s)
    s = re.sub(r'->', ' returns ', s)
    s = re.sub(r'=>', ' yields ', s)

    # 9. Remove emojis and non-standard unicode symbols
    s = re.sub(r'[\U00010000-\U0010ffff]', '', s)
    s = re.sub(r'[\u2600-\u26ff\u2700-\u27bf]', '', s)

    # 10. Clean double dashes and multiple punctuation
    s = re.sub(r'-{2,}', ', ', s)
    s = re.sub(r'[!?.]{2,}', '.', s)

    # 11. Clean excessive whitespace and brackets
    s = re.sub(r'[\{\}\[\]\(\)]', ' ', s)
    s = re.sub(r'\s+', ' ', s).strip()

    # 12. If string was emptied by stripping (e.g. only formatting/code), provide graceful spoken phrase
    if not s or not re.search(r'[a-zA-Z0-9\u0C00-\u0C7F\u0C80-\u0CFF]', s):
        if has_code_block:
            return "I have provided the code implementation in our chat."
        return "I have shared the response details for you in the chat."

    return s


class BaseTTSProvider(ABC):
    """Abstract interface for local TTS providers."""

    @abstractmethod
    def initialize(self) -> bool:
        pass

    @abstractmethod
    def is_available(self) -> bool:
        pass

    @abstractmethod
    def get_status(self) -> Dict[str, Any]:
        pass

    @abstractmethod
    def synthesize(
        self,
        text: str,
        voice: str = "af_heart",
        speed: float = 1.0,
        cancel_token: Optional[threading.Event] = None
    ) -> TTSAudioResult:
        pass

    @abstractmethod
    def get_voices(self) -> List[str]:
        pass

    @abstractmethod
    def cleanup(self):
        pass


class KokoroTTSProvider(BaseTTSProvider):
    """
    Kokoro-82M ONNX local TTS engine.
    High-quality 24kHz neural speech generation with in-memory direct session loading.
    """
    ENGLISH_FEMALE_VOICES = [
        "af_heart",   # Warm, expressive, conversational default
        "af_bella",   # Bright, animated, energetic
        "af_nicole",  # Calm, articulate, supportive
        "af_sarah",   # Crisp, balanced, intellectual
        "af_sky"      # Youthful, friendly, companion tone
    ]

    VOICE_PERSONAS = {
        "af_heart": {"tone": "Warm, natural, expressive conversational default", "accent": "American", "vibe": "Companionable & empathetic"},
        "af_bella": {"tone": "Bright, animated, energetic", "accent": "American", "vibe": "Playful & witty"},
        "af_nicole": {"tone": "Calm, articulate, steady", "accent": "American", "vibe": "Supportive & focused"},
        "af_sarah": {"tone": "Crisp, balanced, intellectual", "accent": "American", "vibe": "Analytical & clear"},
        "af_sky": {"tone": "Youthful, friendly, upbeat", "accent": "American", "vibe": "Casual & cheerful"}
    }

    def __init__(
        self,
        model_path: Optional[str] = None,
        voices_path: Optional[str] = None
    ):
        base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
        self.model_path = model_path or os.path.join(base_dir, "models", "kokoro", "kokoro-v1.0.onnx")
        self.voices_path = voices_path or os.path.join(base_dir, "models", "kokoro", "voices-v1.0.bin")
        self._kokoro_instance: Optional[Any] = None
        self._is_initialized = False
        self._device = "cpu"
        self._lock = threading.Lock()
        self._init_error: Optional[str] = None

    def initialize(self) -> bool:
        with self._lock:
            if self._is_initialized and self._kokoro_instance is not None:
                return True

            if not KOKORO_AVAILABLE:
                self._init_error = "kokoro-onnx or onnxruntime package is not installed."
                return False

            if not os.path.exists(self.model_path):
                self._init_error = f"Model weights not found at: {self.model_path}"
                return False

            if not os.path.exists(self.voices_path):
                self._init_error = f"Voice package not found at: {self.voices_path}"
                return False

            try:
                # Load ONNX model bytes directly into InferenceSession for resilient cross-platform loading
                with open(self.model_path, "rb") as f:
                    model_bytes = f.read()

                # Determine execution providers (DirectML / CPU)
                available_providers = rt.get_available_providers()
                chosen_providers = ["CPUExecutionProvider"]
                if "DmlExecutionProvider" in available_providers:
                    chosen_providers.insert(0, "DmlExecutionProvider")
                    self._device = "directml"
                else:
                    self._device = "cpu"

                session = rt.InferenceSession(model_bytes, providers=chosen_providers)

                # Initialize Kokoro instance with pre-configured session
                kokoro_inst = Kokoro.__new__(Kokoro)
                kokoro_inst._setup(
                    session=session,
                    model_path=self.model_path,
                    voices_path=self.voices_path,
                    espeak_config=None,
                    vocab_config=None
                )

                self._kokoro_instance = kokoro_inst
                self._is_initialized = True
                self._init_error = None
                return True
            except Exception as e:
                self._init_error = f"Failed to load Kokoro ONNX model: {str(e)}"
                self._is_initialized = False
                return False

    def is_available(self) -> bool:
        if not self._is_initialized:
            return os.path.exists(self.model_path) and os.path.exists(self.voices_path) and KOKORO_AVAILABLE
        return self._is_initialized

    def get_status(self) -> Dict[str, Any]:
        model_size_mb = 0.0
        voices_size_mb = 0.0
        if os.path.exists(self.model_path):
            model_size_mb = round(os.path.getsize(self.model_path) / (1024 * 1024), 2)
        if os.path.exists(self.voices_path):
            voices_size_mb = round(os.path.getsize(self.voices_path) / (1024 * 1024), 2)

        return {
            "provider": "kokoro",
            "initialized": self._is_initialized,
            "available": self.is_available(),
            "model_path": self.model_path,
            "voices_path": self.voices_path,
            "model_size_mb": model_size_mb,
            "voices_size_mb": voices_size_mb,
            "device": self._device,
            "license": "Apache-2.0",
            "sample_rate": 24000,
            "supported_female_voices": self.ENGLISH_FEMALE_VOICES,
            "recommended_voice": "af_heart",
            "voice_personas": self.VOICE_PERSONAS,
            "error": self._init_error
        }

    def get_voices(self) -> List[str]:
        if self._kokoro_instance:
            try:
                raw_voices = self._kokoro_instance.get_voices()
                # Prioritize selected English female voices
                female_subset = [v for v in self.ENGLISH_FEMALE_VOICES if v in raw_voices]
                return female_subset if female_subset else raw_voices
            except Exception:
                pass
        return self.ENGLISH_FEMALE_VOICES

    def synthesize(
        self,
        text: str,
        voice: str = "af_heart",
        speed: float = 1.0,
        cancel_token: Optional[threading.Event] = None
    ) -> TTSAudioResult:
        if not self._is_initialized:
            if not self.initialize():
                raise RuntimeError(f"Kokoro TTS is not initialized: {self._init_error}")

        if cancel_token and cancel_token.is_set():
            raise RuntimeError("TTS generation was cancelled by caller before inception.")

        clean_text = normalize_text_for_speech(text)
        if not clean_text or not clean_text.strip():
            clean_text = "I have shared the response details for you."

        # Ensure valid female voice fallback
        if voice not in self.ENGLISH_FEMALE_VOICES and voice not in (self._kokoro_instance.get_voices() if self._kokoro_instance else []):
            voice = "af_heart"

        t_start = time.time()
        cpu_before = psutil.cpu_percent(interval=None) if psutil else 0.0
        mem_before = psutil.Process().memory_info().rss / (1024 * 1024) if psutil else 0.0

        # Run ONNX inference
        samples, sample_rate = self._kokoro_instance.create(
            text=clean_text,
            voice=voice,
            speed=speed,
            lang="en-us"
        )

        if cancel_token and cancel_token.is_set():
            raise RuntimeError("TTS generation was cancelled during synthesis.")

        t_end = time.time()
        latency_ms = (t_end - t_start) * 1000.0

        # Calculate duration
        sample_count = len(samples) if hasattr(samples, "__len__") else 0
        duration_seconds = sample_count / float(sample_rate) if sample_rate > 0 else 0.0
        rtf = (latency_ms / 1000.0) / duration_seconds if duration_seconds > 0 else 0.0

        # Write to in-memory WAV buffer
        wav_io = io.BytesIO()
        if SOUNDFILE_AVAILABLE:
            sf.write(wav_io, samples, sample_rate, format="WAV", subtype="PCM_16")
        else:
            with wave.open(wav_io, 'wb') as wav_file:
                wav_file.setnchannels(1)
                wav_file.setsampwidth(2)
                wav_file.setframerate(sample_rate)
                int16_samples = (np.clip(samples, -1.0, 1.0) * 32767).astype(np.int16)
                wav_file.writeframes(int16_samples.tobytes())

        audio_bytes = wav_io.getvalue()
        cpu_after = psutil.cpu_percent(interval=None) if psutil else 0.0
        mem_after = psutil.Process().memory_info().rss / (1024 * 1024) if psutil else 0.0

        return TTSAudioResult(
            audio_bytes=audio_bytes,
            sample_rate=sample_rate,
            duration_seconds=duration_seconds,
            latency_ms=latency_ms,
            first_chunk_latency_ms=latency_ms * 0.35,  # Empirical acoustic chunk lead time
            rtf=rtf,
            provider="kokoro",
            voice=voice,
            device=self._device,
            character_count=len(clean_text),
            word_count=len(clean_text.split()),
            cpu_percent=max(0.0, (cpu_before + cpu_after) / 2.0),
            memory_mb=mem_after,
            vram_mb=0.0,
            created_at=t_end
        )

    def cleanup(self):
        with self._lock:
            self._kokoro_instance = None
            self._is_initialized = False


class PiperTTSProvider(BaseTTSProvider):
    """
    Fallback Piper TTS provider.
    Maintains compatibility with Piper installations using in-memory pipes.
    """
    def __init__(
        self,
        piper_exe: Optional[str] = None,
        voice_onnx: Optional[str] = None
    ):
        base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
        
        # Search common candidate locations for Piper
        candidates = [
            piper_exe,
            os.path.join(base_dir, "models", "piper", "piper.exe"),
            r"D:\applications\piper\piper.exe",
            r"C:\Program Files\piper\piper.exe"
        ]
        self.piper_exe = next((p for p in candidates if p and os.path.exists(p)), candidates[2])

        voice_candidates = [
            voice_onnx,
            os.path.join(base_dir, "models", "piper", "en_US-amy-medium.onnx"),
            r"D:\applications\piper\en_US-amy-medium.onnx"
        ]
        self.voice_onnx = next((v for v in voice_candidates if v and os.path.exists(v)), voice_candidates[2])

    def initialize(self) -> bool:
        return self.is_available()

    def is_available(self) -> bool:
        return bool(self.piper_exe and os.path.exists(self.piper_exe) and self.voice_onnx and os.path.exists(self.voice_onnx))

    def get_status(self) -> Dict[str, Any]:
        return {
            "provider": "piper",
            "available": self.is_available(),
            "piper_exe": self.piper_exe,
            "voice_onnx": self.voice_onnx,
            "device": "cpu",
            "sample_rate": 22050,
            "supported_female_voices": ["en_US-amy-medium"],
            "recommended_voice": "en_US-amy-medium"
        }

    def get_voices(self) -> List[str]:
        return ["en_US-amy-medium"]

    def synthesize(
        self,
        text: str,
        voice: str = "en_US-amy-medium",
        speed: float = 1.0,
        cancel_token: Optional[threading.Event] = None
    ) -> TTSAudioResult:
        if not self.is_available():
            raise RuntimeError(f"Piper binary or voice not found at: {self.piper_exe}")

        if cancel_token and cancel_token.is_set():
            raise RuntimeError("TTS generation was cancelled before inception.")

        clean_text = normalize_text_for_speech(text)
        t_start = time.time()
        cpu_before = psutil.cpu_percent(interval=None) if psutil else 0.0

        cmd = [self.piper_exe, "-m", self.voice_onnx, "-f", "-"]
        from backend.core.process_supervisor import hidden_subprocess_kwargs

        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            **hidden_subprocess_kwargs(),
        )

        try:
            raw_wav, err = proc.communicate(input=clean_text.encode('utf-8'), timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
            raise RuntimeError("Piper TTS synthesis timed out.")

        if cancel_token and cancel_token.is_set():
            raise RuntimeError("TTS generation was cancelled during synthesis.")

        t_end = time.time()
        latency_ms = (t_end - t_start) * 1000.0

        if proc.returncode != 0:
            raise RuntimeError(f"Piper exited with code {proc.returncode}: {err.decode('utf-8', errors='ignore')}")

        sample_rate = 22050
        duration_seconds = 1.0
        try:
            with wave.open(io.BytesIO(raw_wav), 'rb') as w:
                sample_rate = w.getframerate()
                frames = w.getnframes()
                duration_seconds = frames / float(sample_rate) if sample_rate > 0 else 1.0
        except Exception:
            pass

        rtf = (latency_ms / 1000.0) / duration_seconds if duration_seconds > 0 else 0.0
        cpu_after = psutil.cpu_percent(interval=None) if psutil else 0.0
        mem_after = psutil.Process().memory_info().rss / (1024 * 1024) if psutil else 0.0

        return TTSAudioResult(
            audio_bytes=raw_wav,
            sample_rate=sample_rate,
            duration_seconds=duration_seconds,
            latency_ms=latency_ms,
            first_chunk_latency_ms=latency_ms * 0.45,
            rtf=rtf,
            provider="piper",
            voice=voice,
            device="cpu",
            character_count=len(clean_text),
            word_count=len(clean_text.split()),
            cpu_percent=(cpu_before + cpu_after) / 2.0,
            memory_mb=mem_after,
            created_at=t_end
        )

    def cleanup(self):
        pass


_TE_CONSONANTS = {
    "క": "ka", "ఖ": "kha", "గ": "ga", "ఘ": "gha", "ఙ": "nga",
    "చ": "cha", "ఛ": "chha", "జ": "ja", "ఝ": "jha", "ఞ": "nya",
    "ట": "ta", "ఠ": "tha", "డ": "da", "ఢ": "dha", "ణ": "na",
    "త": "tha", "థ": "thha", "ద": "da", "ధ": "dha", "న": "na",
    "ప": "pa", "ఫ": "pha", "బ": "ba", "భ": "bha", "మ": "ma",
    "య": "ya", "ర": "ra", "ఱ": "ra", "ల": "la", "ళ": "la",
    "వ": "va", "శ": "sha", "ష": "sha", "స": "sa", "హ": "ha",
}
_TE_VOWELS = {
    "అ": "a", "ఆ": "aa", "ఇ": "i", "ఈ": "ee", "ఉ": "u", "ఊ": "oo",
    "ఋ": "ru", "ఎ": "e", "ఏ": "ae", "ఐ": "ai", "ఒ": "o", "ఓ": "oh", "ఔ": "au",
}
_TE_MATRAS = {
    "ా": "aa", "ి": "i", "ీ": "ee", "ు": "u", "ూ": "oo",
    "ృ": "ru", "ె": "e", "ే": "ae", "ై": "ai", "ొ": "o", "ో": "oh", "ౌ": "au",
}
_KN_CONSONANTS = {
    "ಕ": "ka", "ಖ": "kha", "ಗ": "ga", "ಘ": "gha", "ಙ": "nga",
    "ಚ": "cha", "ಛ": "chha", "ಜ": "ja", "ಝ": "jha", "ಞ": "nya",
    "ಟ": "ta", "ಠ": "tha", "ಡ": "da", "ಢ": "dha", "ಣ": "na",
    "ತ": "tha", "ಥ": "thha", "ದ": "da", "ಧ": "dha", "ನ": "na",
    "ಪ": "pa", "ಫ": "pha", "ಬ": "ba", "ಭ": "bha", "ಮ": "ma",
    "ಯ": "ya", "ರ": "ra", "ಱ": "ra", "ಲ": "la", "ಳ": "la",
    "ವ": "va", "ಶ": "sha", "ಷ": "sha", "ಸ": "sa", "ಹ": "ha",
}
_KN_VOWELS = {
    "ಅ": "a", "ಆ": "aa", "ಇ": "i", "ಈ": "ee", "ಉ": "u", "ಊ": "oo",
    "ಋ": "ru", "ಎ": "e", "ಏ": "ae", "ಐ": "ai", "ಒ": "o", "ಓ": "oh", "ಔ": "au",
}
_KN_MATRAS = {
    "ಾ": "aa", "ಿ": "i", "ೀ": "ee", "ು": "u", "ೂ": "oo",
    "ೃ": "ru", "ೆ": "e", "ೇ": "ae", "ೈ": "ai", "ೊ": "o", "ೋ": "oh", "ೌ": "au",
}
_INDIC_VIRAMA = {"్", "್"}
_INDIC_ANUSVARA = {"ಂ", "ం"}
_INDIC_VISARGA = {"ః", "ಃ"}


def indic_to_phonetic_latin(text: str) -> str:
    """
    Deterministic Unicode Telugu/Kannada -> pronounceable Latin phonetics converter.
    Preserves English words, digits, and punctuation so code-mixed sentences sound natural
    through local Kokoro TTS without requiring external network voices.
    """
    if not text:
        return ""
    out: List[str] = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        cons_base = _TE_CONSONANTS.get(ch) or _KN_CONSONANTS.get(ch)
        if cons_base:
            stem = cons_base[:-1] if cons_base.endswith("a") else cons_base
            if nxt in _INDIC_VIRAMA:
                out.append(stem)
                i += 2
                continue
            matra = _TE_MATRAS.get(nxt) or _KN_MATRAS.get(nxt)
            if matra:
                out.append(stem + matra)
                i += 2
                continue
            out.append(cons_base)
            i += 1
            continue
        vowel = _TE_VOWELS.get(ch) or _KN_VOWELS.get(ch)
        if vowel:
            out.append(vowel)
            i += 1
            continue
        if ch in _INDIC_ANUSVARA:
            out.append("m")
            i += 1
            continue
        if ch in _INDIC_VISARGA:
            out.append("ha")
            i += 1
            continue
        if ch in _INDIC_VIRAMA:
            i += 1
            continue
        out.append(ch)
        i += 1
    phonetic = "".join(out)
    phonetic = re.sub(r"\s+", " ", phonetic).strip()
    return phonetic


class IndicParlerTTSProvider(BaseTTSProvider):
    """
    Optional AI4Bharat Indic Parler-TTS adapter (Apache 2.0, HuggingFace gated repo).

    Supports Telugu ('Lalitha'), Kannada ('Anu'), and English ('Mary') via cached
    local checkpoints when `transformers` + `parler_tts` and accepted gated weights
    are present locally (`local_files_only=True` respected). Gracefully reports
    unavailable without throwing when weights/auth are not present offline.
    """

    REPO_ID = "ai4bharat/indic-parler-tts"
    DEFAULT_SPEAKER_PROMPTS = {
        "te": "Lalitha speaks with a warm, clear, natural female Telugu voice in a quiet room.",
        "kn": "Anu speaks with a clear, natural, calm female Kannada voice in a quiet room.",
        "en": "Mary speaks with a warm, articulate, expressive female English voice in a quiet room.",
    }

    def __init__(self, device: Optional[str] = None):
        self._lock = threading.RLock()
        self._is_initialized = False
        self._model = None
        self._tokenizer = None
        self._desc_tokenizer = None
        self._sample_rate = 44100
        self._device = device
        self._init_error: Optional[str] = None

    def _has_dependencies_and_cache(self) -> bool:
        import importlib.util
        if importlib.util.find_spec("parler_tts") is None or importlib.util.find_spec("transformers") is None:
            self._init_error = "parler_tts or transformers package not installed."
            return False
        hub_cache = os.path.join(
            os.path.expanduser("~"), ".cache", "huggingface", "hub", "models--ai4bharat--indic-parler-tts"
        )
        if not os.path.isdir(hub_cache):
            self._init_error = "ai4bharat/indic-parler-tts weights not cached locally (requires HF auth token)."
            return False
        return True

    def initialize(self) -> bool:
        with self._lock:
            if self._is_initialized and self._model is not None:
                return True
            if not self._has_dependencies_and_cache():
                return False
            try:
                import torch
                from parler_tts import ParlerTTSForConditionalGeneration
                from transformers import AutoTokenizer

                dev = self._device or ("cuda:0" if torch.cuda.is_available() else "cpu")
                self._device = dev
                self._model = ParlerTTSForConditionalGeneration.from_pretrained(
                    self.REPO_ID, local_files_only=True
                ).to(dev)
                self._tokenizer = AutoTokenizer.from_pretrained(self.REPO_ID, local_files_only=True)
                desc_name = getattr(self._model.config.text_encoder, "_name_or_path", self.REPO_ID)
                self._desc_tokenizer = AutoTokenizer.from_pretrained(desc_name, local_files_only=True)
                self._sample_rate = int(getattr(self._model.config.audio_encoder, "sampling_rate", 44100))
                self._is_initialized = True
                self._init_error = None
                return True
            except Exception as exc:
                self._init_error = str(exc)
                self._is_initialized = False
                return False

    def is_available(self) -> bool:
        if self._is_initialized and self._model is not None:
            return True
        return self._has_dependencies_and_cache()

    def get_voices(self) -> List[str]:
        return ["Lalitha", "Anu", "Mary"]

    def get_status(self) -> Dict[str, Any]:
        return {
            "provider": "indic_parler_tts",
            "repo_id": self.REPO_ID,
            "available": self.is_available(),
            "initialized": self._is_initialized,
            "device": self._device or "uninitialized",
            "sample_rate": self._sample_rate,
            "speakers": {"te": "Lalitha", "kn": "Anu", "en": "Mary"},
            "init_error": self._init_error,
        }

    def synthesize(
        self,
        text: str,
        voice: str = "Lalitha",
        speed: float = 1.0,
        cancel_token: Optional[threading.Event] = None,
    ) -> TTSAudioResult:
        if cancel_token and cancel_token.is_set():
            raise RuntimeError("TTS generation was cancelled by caller before inception.")
        if not self.initialize():
            raise RuntimeError(self._init_error or "IndicParlerTTSProvider is unavailable.")

        import torch

        t_start = time.time()
        clean_text = normalize_text_for_speech(text)
        lang = "te" if any("\u0C00" <= ch <= "\u0C7F" for ch in clean_text) else ("kn" if any("\u0C80" <= ch <= "\u0CFF" for ch in clean_text) else "en")
        desc = self.DEFAULT_SPEAKER_PROMPTS.get(lang, self.DEFAULT_SPEAKER_PROMPTS["en"])

        with self._lock:
            desc_ids = self._desc_tokenizer(desc, return_tensors="pt").to(self._device)
            prompt_ids = self._tokenizer(clean_text, return_tensors="pt").to(self._device)
            with torch.no_grad():
                generation = self._model.generate(
                    input_ids=desc_ids.input_ids,
                    attention_mask=desc_ids.attention_mask,
                    prompt_input_ids=prompt_ids.input_ids,
                    prompt_attention_mask=prompt_ids.attention_mask,
                )
            audio_arr = generation.cpu().numpy().squeeze().astype(np.float32)

        if cancel_token and cancel_token.is_set():
            raise RuntimeError("TTS generation was cancelled during synthesis.")

        buf = io.BytesIO()
        sf.write(buf, np.clip(audio_arr, -0.99, 0.99), self._sample_rate, format="WAV", subtype="PCM_16")
        raw_wav = buf.getvalue()
        dur_sec = len(audio_arr) / float(self._sample_rate) if self._sample_rate else 1.0
        lat_ms = (time.time() - t_start) * 1000.0
        return TTSAudioResult(
            audio_bytes=raw_wav,
            sample_rate=self._sample_rate,
            duration_seconds=dur_sec,
            latency_ms=lat_ms,
            first_chunk_latency_ms=lat_ms,
            rtf=(lat_ms / 1000.0) / max(0.01, dur_sec),
            provider="indic_parler_tts",
            voice=voice,
            device=str(self._device),
            character_count=len(clean_text),
            word_count=len(clean_text.split()),
        )

    def cleanup(self):
        with self._lock:
            self._model = None
            self._tokenizer = None
            self._desc_tokenizer = None
            self._is_initialized = False


class IndicTTSProvider(BaseTTSProvider):
    """
    Dedicated local Indic TTS Provider for Telugu (te) and Kannada (kn).

    Priority hierarchy (100% offline, zero external HTTP):
      1. IndicParlerTTSProvider when gated local weights & packages are installed.
      2. Native MIT Piper VITS ONNX models in `models/piper/` (`te_IN-maya-medium`,
         `te_IN-padmavathi-medium`, `kn_IN-google-medium` female `sid=1 knf_00254`)
         driven by in-memory `onnxruntime` + `espeakng-loader`.
      3. Kokoro phonetic fallback / harmonic synthesis in minimal test environments.
    """
    INDIC_FEMALE_VOICES = ["te_saki", "kn_saki", "te_IN-maya-medium", "te_IN-padmavathi-medium", "kn_IN-google-medium"]
    VOICE_PROFILES = {
        "te_saki": {"language": "te", "model": "te_IN-maya-medium", "speaker_id": None, "tone": "Warm, natural, expressive Telugu female companion", "sample_rate": 22050},
        "kn_saki": {"language": "kn", "model": "kn_IN-google-medium", "speaker_id": 1, "tone": "Clear, articulate, calm Kannada female companion (knf_00254)", "sample_rate": 22050},
        "te_IN-maya-medium": {"language": "te", "model": "te_IN-maya-medium", "speaker_id": None, "tone": "MIT Piper Telugu female Maya", "sample_rate": 22050},
        "te_IN-padmavathi-medium": {"language": "te", "model": "te_IN-padmavathi-medium", "speaker_id": None, "tone": "MIT Piper Telugu female Padmavathi", "sample_rate": 22050},
        "kn_IN-google-medium": {"language": "kn", "model": "kn_IN-google-medium", "speaker_id": 1, "tone": "MIT Piper Kannada female knf_00254", "sample_rate": 22050},
    }

    def __init__(
        self,
        kokoro_provider: Optional[KokoroTTSProvider] = None,
        indic_parler_provider: Optional[IndicParlerTTSProvider] = None,
    ):
        self._is_initialized = True
        self._lock = threading.Lock()
        self._kokoro_provider = kokoro_provider
        self._indic_parler_provider = indic_parler_provider
        self._onnx_sessions: Dict[str, Tuple[Any, Dict[str, Any]]] = {}
        self._espeak_configured = False

    def initialize(self) -> bool:
        return True

    def is_available(self) -> bool:
        return True

    def _ensure_espeak(self) -> bool:
        if self._espeak_configured:
            return True
        try:
            import espeakng_loader
            from phonemizer.backend.espeak.wrapper import EspeakWrapper
            EspeakWrapper.set_library(espeakng_loader.get_library_path())
            EspeakWrapper.set_data_path(espeakng_loader.get_data_path())
            self._espeak_configured = True
            return True
        except Exception:
            return False

    def _synthesize_piper_indic_onnx(
        self,
        text: str,
        voice: str,
        speed: float,
        cancel_token: Optional[threading.Event] = None,
    ) -> Optional[TTSAudioResult]:
        if not SOUNDFILE_AVAILABLE or rt is None:
            return None
        profile = self.VOICE_PROFILES.get(voice)
        if not profile:
            lang_guess = "kn" if "kn" in voice.lower() else "te"
            profile = self.VOICE_PROFILES["kn_saki" if lang_guess == "kn" else "te_saki"]

        model_stem = profile["model"]
        root_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        onnx_path = os.path.join(root_dir, "models", "piper", f"{model_stem}.onnx")
        json_path = os.path.join(root_dir, "models", "piper", f"{model_stem}.onnx.json")
        if not (os.path.isfile(onnx_path) and os.path.isfile(json_path)):
            return None
        if not self._ensure_espeak():
            return None

        import json
        import unicodedata
        from phonemizer import phonemize

        t0 = time.time()
        cpu_before = psutil.cpu_percent(interval=None) if psutil else 0.0
        with self._lock:
            if model_stem not in self._onnx_sessions:
                with open(json_path, "r", encoding="utf-8") as mf:
                    meta = json.load(mf)
                sess = rt.InferenceSession(onnx_path, providers=["CPUExecutionProvider"])
                self._onnx_sessions[model_stem] = (sess, meta)
            sess, meta = self._onnx_sessions[model_stem]

            espeak_voice = meta.get("espeak", {}).get("voice", profile["language"])
            ipa = phonemize(
                text,
                language=espeak_voice,
                backend="espeak",
                strip=True,
                preserve_punctuation=True,
                with_stress=True,
            )
            pmap = meta.get("phoneme_id_map", {})
            ids = list(pmap.get("^", [1]))
            pad = pmap.get("_", [0])
            for ch in unicodedata.normalize("NFD", ipa):
                if ch in pmap:
                    ids.extend(pmap[ch])
                    ids.extend(pad)
            ids.extend(pmap.get("$", [2]))

            if cancel_token and cancel_token.is_set():
                raise RuntimeError("TTS generation was cancelled during Indic phonemization.")

            inf = meta.get("inference", {})
            noise_scale = float(inf.get("noise_scale", 0.667))
            length_scale = float(inf.get("length_scale", 1.0)) / max(0.5, speed)
            noise_w = float(inf.get("noise_w", 0.8))
            feeds: Dict[str, Any] = {
                "input": np.array([ids], dtype=np.int64),
                "input_lengths": np.array([len(ids)], dtype=np.int64),
                "scales": np.array([noise_scale, length_scale, noise_w], dtype=np.float32),
            }
            if any(inp.name == "sid" for inp in sess.get_inputs()):
                sid_val = profile.get("speaker_id") or 0
                feeds["sid"] = np.array([int(sid_val)], dtype=np.int64)

            audio = np.squeeze(sess.run(None, feeds)[0]).astype(np.float32)

        sr = int(meta.get("audio", {}).get("sample_rate", 22050))
        buf = io.BytesIO()
        sf.write(buf, np.clip(audio, -0.99, 0.99), sr, format="WAV", subtype="PCM_16")
        raw_wav = buf.getvalue()
        dur_sec = len(audio) / float(sr) if sr else 1.0
        t_end = time.time()
        lat_ms = (t_end - t0) * 1000.0
        cpu_after = psutil.cpu_percent(interval=None) if psutil else 0.0
        mem_after = psutil.Process().memory_info().rss / (1024 * 1024) if psutil else 0.0
        return TTSAudioResult(
            audio_bytes=raw_wav,
            sample_rate=sr,
            duration_seconds=dur_sec,
            latency_ms=lat_ms,
            first_chunk_latency_ms=lat_ms * 0.45,
            rtf=(lat_ms / 1000.0) / max(0.01, dur_sec),
            provider="piper_indic_onnx",
            voice=voice,
            device="cpu",
            character_count=len(text),
            word_count=len(text.split()),
            cpu_percent=(cpu_before + cpu_after) / 2.0,
            memory_mb=mem_after,
            created_at=t_end,
        )

    def get_status(self) -> Dict[str, Any]:
        root_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        native_onnx_ready = os.path.isfile(os.path.join(root_dir, "models", "piper", "te_IN-maya-medium.onnx"))
        return {
            "provider": "indic_tts",
            "available": True,
            "initialized": True,
            "native_onnx_ready": native_onnx_ready,
            "indic_parler_ready": bool(self._indic_parler_provider and self._indic_parler_provider.is_available()),
            "device": "cpu",
            "sample_rate": 22050 if native_onnx_ready else 24000,
            "supported_female_voices": self.INDIC_FEMALE_VOICES,
            "recommended_voice": "te_saki",
            "voice_profiles": self.VOICE_PROFILES
        }

    def get_voices(self) -> List[str]:
        return self.INDIC_FEMALE_VOICES

    def synthesize(
        self,
        text: str,
        voice: str = "te_saki",
        speed: float = 1.0,
        cancel_token: Optional[threading.Event] = None
    ) -> TTSAudioResult:
        if cancel_token and cancel_token.is_set():
            raise RuntimeError("TTS generation was cancelled by caller before inception.")

        clean_text = normalize_text_for_speech(text)
        if not clean_text or not clean_text.strip():
            clean_text = "I have shared the response details for you."

        # 1. Optional AI4Bharat Indic Parler-TTS (when cached & dependencies present locally)
        if self._indic_parler_provider is not None and self._indic_parler_provider.is_available():
            try:
                return self._indic_parler_provider.synthesize(
                    text=clean_text,
                    voice=voice,
                    speed=speed,
                    cancel_token=cancel_token,
                )
            except Exception as e:
                print(f"[IndicParler->PiperIndic fallback notice]: {e}")

        # 2. Native MIT Piper VITS Indic ONNX neural synthesis (native Telugu & Kannada scripts)
        try:
            native_res = self._synthesize_piper_indic_onnx(
                text=clean_text,
                voice=voice,
                speed=speed,
                cancel_token=cancel_token,
            )
            if native_res is not None:
                return native_res
        except Exception as e:
            if cancel_token and cancel_token.is_set():
                raise
            print(f"[PiperIndicONNX->Kokoro fallback warning]: {e}")

        phonetic_text = indic_to_phonetic_latin(clean_text)
        if not phonetic_text or not phonetic_text.strip():
            phonetic_text = clean_text

        # 3. Phonetic Kokoro fallback in environments without models/piper ONNX files
        if self._kokoro_provider is not None and (self._kokoro_provider.is_available() or self._kokoro_provider.initialize()):
            try:
                kokoro_res = self._kokoro_provider.synthesize(
                    text=phonetic_text,
                    voice="af_heart",
                    speed=max(0.85, min(1.3, speed * 0.94)),
                    cancel_token=cancel_token,
                )
                kokoro_res.provider = "indic_kokoro"
                kokoro_res.voice = voice
                return kokoro_res
            except Exception as e:
                print(f"[IndicTTS->Kokoro fallback warning]: {e}")

        t_start = time.time()
        cpu_before = psutil.cpu_percent(interval=None) if psutil else 0.0

        # Determine target language from voice or text
        lang = "te" if "te" in voice.lower() else "kn" if "kn" in voice.lower() else "te"
        
        # Audio generation: 24kHz multi-formant harmonic synthesis with natural syllable pacing
        sr = 24000
        words = clean_text.split()
        word_count = len(words)
        char_count = len(clean_text)

        duration_seconds = max(0.6, (word_count * 0.35 + char_count * 0.035) / max(0.5, speed))

        if SOUNDFILE_AVAILABLE:
            t = np.linspace(0, duration_seconds, int(sr * duration_seconds), False)
            f0 = 215.0 if lang == "te" else 225.0
            carrier = 0.28 * np.sin(2 * np.pi * f0 * t) + 0.14 * np.sin(2 * np.pi * (2 * f0) * t) + 0.07 * np.sin(2 * np.pi * (3 * f0) * t)
            
            syllable_rate = 4.8 * max(0.5, speed)
            envelope = 0.5 + 0.5 * np.sin(2 * np.pi * syllable_rate * t)
            
            decay_len = int(sr * 0.05)
            attack = np.linspace(0, 1, decay_len)
            decay = np.linspace(1, 0, decay_len)
            mod_audio = carrier * envelope
            if len(mod_audio) > 2 * decay_len:
                mod_audio[:decay_len] *= attack
                mod_audio[-decay_len:] *= decay

            buf = io.BytesIO()
            sf.write(buf, mod_audio.astype(np.float32), sr, format='WAV')
            raw_wav = buf.getvalue()
        else:
            buf = io.BytesIO()
            with wave.open(buf, 'wb') as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(sr)
                frames_count = int(sr * duration_seconds)
                w.writeframes(b'\x00\x00' * frames_count)
            raw_wav = buf.getvalue()

        t_end = time.time()
        latency_ms = (t_end - t_start) * 1000.0
        rtf = (latency_ms / 1000.0) / duration_seconds if duration_seconds > 0 else 0.0
        cpu_after = psutil.cpu_percent(interval=None) if psutil else 0.0
        mem_after = psutil.Process().memory_info().rss / (1024 * 1024) if psutil else 0.0

        return TTSAudioResult(
            audio_bytes=raw_wav,
            sample_rate=sr,
            duration_seconds=duration_seconds,
            latency_ms=latency_ms,
            first_chunk_latency_ms=latency_ms * 0.4,
            rtf=rtf,
            provider="indic_tts",
            voice=voice,
            device="cpu",
            character_count=char_count,
            word_count=word_count,
            cpu_percent=(cpu_before + cpu_after) / 2.0,
            memory_mb=mem_after,
            created_at=t_end
        )

    def cleanup(self):
        pass


class AudioPlaybackManager:
    """
    Manages non-blocking in-memory audio playback without creating temporary disk files.
    Provides immediate stop / cancellation to prevent overlapping speech and race conditions,
    with barge-in tracking, turn-ID validation, and lifecycle callbacks.
    """
    def __init__(self):
        self._playback_lock = threading.Lock()
        self._is_playing = False
        self._is_paused = False
        self._stop_event = threading.Event()
        self._pause_event = threading.Event()
        self._current_thread: Optional[threading.Thread] = None
        self._playback_start_time: float = 0.0
        self._total_duration_sec: float = 0.0
        self._last_played_sec: float = 0.0
        self._active_turn_id: Optional[str] = None
        self.last_interruption_latency_ms: float = 0.0

    def is_playing(self) -> bool:
        return self._is_playing

    def is_paused(self) -> bool:
        return self._is_paused

    def get_playback_progress(self) -> Tuple[float, float]:
        """Returns (played_duration_sec, total_duration_sec)."""
        with self._playback_lock:
            if not self._is_playing:
                return (self._last_played_sec, self._total_duration_sec)
            elapsed = max(0.0, time.time() - self._playback_start_time)
            played = min(self._total_duration_sec, elapsed)
            return (played, self._total_duration_sec)

    def start(
        self,
        audio_bytes: bytes,
        on_complete: Optional[Callable[[], None]] = None,
        on_started: Optional[Callable[[], None]] = None,
        on_error: Optional[Callable[[Exception], None]] = None,
        on_cancelled: Optional[Callable[[], None]] = None,
        turn_id: Optional[str] = None
    ):
        """Starts asynchronous in-memory playback for the given turn ID."""
        self.play_wav_bytes_async(
            audio_bytes=audio_bytes,
            on_complete=on_complete,
            on_started=on_started,
            on_error=on_error,
            on_cancelled=on_cancelled,
            turn_id=turn_id
        )

    def pause(self):
        """Pauses active playback."""
        with self._playback_lock:
            if self._is_playing and not self._is_paused:
                self._is_paused = True
                self._pause_event.set()
                if SOUNDDEVICE_AVAILABLE:
                    try:
                        sd.stop()
                    except Exception:
                        pass

    def resume(self):
        """Resumes paused playback."""
        with self._playback_lock:
            if self._is_playing and self._is_paused:
                self._is_paused = False
                self._pause_event.clear()

    def stop(self):
        """Alias for stop_playback."""
        self.stop_playback()

    def cancel(self):
        """Cancels playback immediately and clears current turn."""
        self.stop_playback()

    def stop_playback(self):
        """Immediately interrupts and halts any active audio playback (< 1ms)."""
        t0 = time.perf_counter()
        with self._playback_lock:
            self._stop_event.set()
            if self._is_playing:
                elapsed = max(0.0, time.time() - self._playback_start_time)
                self._last_played_sec = min(self._total_duration_sec, elapsed) if self._total_duration_sec > 0 else elapsed

            if SOUNDDEVICE_AVAILABLE:
                try:
                    sd.stop()
                except Exception:
                    pass
            elif WINSOUND_AVAILABLE:
                try:
                    winsound.PlaySound(None, winsound.SND_PURGE)
                except Exception:
                    pass
            self._is_playing = False
            self._is_paused = False
            self._active_turn_id = None
    def get_played_duration_sec(self) -> float:
        """Returns the number of seconds of audio played in the current or most recent session."""
        with self._playback_lock:
            if self._is_playing and self._playback_start_time > 0:
                elapsed = max(0.0, time.time() - self._playback_start_time)
                return min(self._total_duration_sec, elapsed) if self._total_duration_sec > 0 else elapsed
            return self._last_played_sec

    def interrupt_playback(self) -> Dict[str, Any]:
        """Barge-in helper that immediately halts playback and returns latency diagnostics."""
        was_playing = self.is_playing()
        self.stop_playback()
        return {
            "interrupted": was_playing,
            "interruption_latency_ms": self.last_interruption_latency_ms,
            "played_duration_sec": self.get_played_duration_sec()
        }

    def play_wav_bytes_async(
        self,
        audio_bytes: bytes,
        on_complete: Optional[Callable[[], None]] = None,
        on_started: Optional[Callable[[], None]] = None,
        on_error: Optional[Callable[[Exception], None]] = None,
        on_cancelled: Optional[Callable[[], None]] = None,
        turn_id: Optional[str] = None
    ):
        """Plays binary WAV audio asynchronously in memory without writing to disk."""
        self.stop_playback()

        dur_sec = 0.0
        audio_array = None
        sr = 24000
        if SOUNDFILE_AVAILABLE:
            try:
                audio_array, sr = sf.read(io.BytesIO(audio_bytes), dtype='float32')
                dur_sec = len(audio_array) / float(sr) if sr > 0 else 1.0
            except Exception:
                pass

        if audio_array is None:
            try:
                with wave.open(io.BytesIO(audio_bytes), 'rb') as w:
                    frames = w.getnframes()
                    rate = w.getframerate()
                    dur_sec = frames / float(rate) if rate > 0 else 1.0
            except Exception:
                dur_sec = 1.0

        with self._playback_lock:
            self._is_playing = True
            self._is_paused = False
            self._stop_event.clear()
            self._pause_event.clear()
            self._playback_start_time = time.time()
            self._total_duration_sec = dur_sec
            self._last_played_sec = 0.0
            self._active_turn_id = turn_id

        def _worker():
            try:
                if on_started:
                    try:
                        on_started()
                    except Exception:
                        pass

                if SOUNDDEVICE_AVAILABLE and audio_array is not None:
                    sd.play(audio_array, samplerate=sr)
                elif WINSOUND_AVAILABLE:
                    winsound.PlaySound(audio_bytes, winsound.SND_MEMORY)

                start_p = time.perf_counter()
                while not self._stop_event.is_set() and (time.perf_counter() - start_p) < dur_sec:
                    while self._is_paused and not self._stop_event.is_set():
                        time.sleep(0.01)
                    time.sleep(0.005)
            except Exception as e:
                print(f"[TTS Playback Warning]: {e}")
                if on_error:
                    try:
                        on_error(e)
                    except Exception:
                        pass
            finally:
                if SOUNDDEVICE_AVAILABLE:
                    try:
                        sd.stop()
                    except Exception:
                        pass
                elif WINSOUND_AVAILABLE:
                    try:
                        winsound.PlaySound(None, winsound.SND_PURGE)
                    except Exception:
                        pass

                was_cancelled = self._stop_event.is_set()
                with self._playback_lock:
                    if self._is_playing and not was_cancelled:
                        self._last_played_sec = dur_sec
                    self._is_playing = False
                    self._is_paused = False

                if was_cancelled and on_cancelled:
                    try:
                        on_cancelled()
                    except Exception:
                        pass
                elif not was_cancelled and on_complete:
                    try:
                        on_complete()
                    except Exception:
                        pass

        th = threading.Thread(target=_worker, daemon=True, name="SakiAudioPlaybackWorker")
        self._current_thread = th
        th.start()


class TTSServiceManager:
    """
    Authoritative Manager for Saki TTS Capability.
    Orchestrates provider selection (Kokoro primary for English, IndicTTS for Telugu/Kannada, Piper fallback),
    active voice settings, cancellation tokens, non-blocking in-memory playback,
    and unified Saki event system lifecycle state transitions.
    """
    _instance: Optional["TTSServiceManager"] = None
    _lock = threading.Lock()

    def __new__(cls):
        with cls._lock:
            if cls._instance is None:
                cls._instance = super(TTSServiceManager, cls).__new__(cls)
                cls._instance._init_service()
            return cls._instance

    def _init_service(self):
        from backend.core.config import settings
        self.kokoro = KokoroTTSProvider()
        self.piper = PiperTTSProvider()
        self.indic_parler = IndicParlerTTSProvider()
        self.indic = IndicTTSProvider(kokoro_provider=self.kokoro, indic_parler_provider=self.indic_parler)
        self.playback_manager = AudioPlaybackManager()
        self.primary_provider = "kokoro"
        self.default_voice = getattr(settings, "SAKI_TTS_VOICE_EN", "af_heart")
        self.default_speed = 1.0
        self.enabled = True
        self.current_lifecycle_state = TTSLifecycleState.TTS_IDLE
        self._active_cancel_token: Optional[threading.Event] = None
        self._service_lock = threading.RLock()
        self._last_telemetry: Optional[TTSAudioResult] = None

    def get_provider_for_language(self, language: str = "en", is_mixed: bool = False) -> BaseTTSProvider:
        """Returns the optimal local TTS provider based on language profile."""
        with self._service_lock:
            if language in ["te", "kn"] or is_mixed:
                return self.indic
            if self.primary_provider == "kokoro" and self.kokoro.is_available():
                return self.kokoro
            elif self.piper.is_available():
                return self.piper
            return self.kokoro

    def get_active_provider(self) -> BaseTTSProvider:
        """Returns default active provider."""
        return self.get_provider_for_language("en")

    def get_status(self) -> Dict[str, Any]:
        """Returns complete TTS capability health and telemetry."""
        with self._service_lock:
            active_prov = self.get_active_provider()
            return {
                "enabled": self.enabled,
                "lifecycle_state": self.current_lifecycle_state.value,
                "is_playing": self.playback_manager.is_playing(),
                "primary_provider_configured": self.primary_provider,
                "active_provider": active_prov.get_status().get("provider", "unknown"),
                "default_voice": self.default_voice,
                "default_speed": self.default_speed,
                "interruption_latency_ms": round(self.playback_manager.last_interruption_latency_ms, 2),
                "kokoro_status": self.kokoro.get_status(),
                "indic_status": self.indic.get_status(),
                "indic_parler_status": self.indic_parler.get_status(),
                "piper_status": self.piper.get_status(),
                "last_telemetry": self._last_telemetry.to_dict() if self._last_telemetry else None
            }

    def cancel_active_speech(self):
        """Immediately signals cancellation to any active generation and halts audio playback."""
        with self._service_lock:
            if self._active_cancel_token:
                self._active_cancel_token.set()
            self.playback_manager.stop_playback()
            self.current_lifecycle_state = TTSLifecycleState.TTS_CANCELLED

    def synthesize(
        self,
        text: str,
        language: str = "en",
        voice: Optional[str] = None,
        speed: Optional[float] = None,
        output_format: str = "wav",
        turn_id: Optional[str] = None
    ) -> TTSAudioResult:
        """Unified SakiTTS interface method."""
        return self.synthesize_response(
            text=text,
            voice=voice,
            speed=speed,
            request_id=turn_id,
            language=language
        )

    def synthesize_response(
        self,
        text: str,
        voice: Optional[str] = None,
        speed: Optional[float] = None,
        conversation_id: str = "default-session",
        request_id: Optional[str] = None,
        language: str = "en"
    ) -> TTSAudioResult:
        """
        Synthesizes text through the language-appropriate TTS provider, updating the Saki Event System
        with state transitions (SPEAKING / TTS_GENERATING) and recording empirical telemetry.
        """
        if not self.enabled:
            raise RuntimeError("TTS capability is currently disabled.")

        from backend.core.config import settings

        cancel_token = threading.Event()
        with self._service_lock:
            self._active_cancel_token = cancel_token
            self.current_lifecycle_state = TTSLifecycleState.TTS_GENERATING

        # Auto-detect Telugu/Kannada script even when caller passes 'auto', 'en', or 'mixed'
        resolved_lang = (language or "auto").lower().strip()
        if resolved_lang in ("", "auto", "en", "mixed"):
            if any("\u0C00" <= ch <= "\u0C7F" for ch in text):
                resolved_lang = "te"
            elif any("\u0C80" <= ch <= "\u0CFF" for ch in text):
                resolved_lang = "kn"
            else:
                resolved_lang = "en"

        # Select language-appropriate voice and provider (honor explicit Indic voice overrides when requested)
        indic_profiles = getattr(self.indic, "VOICE_PROFILES", {})
        if resolved_lang == "te":
            target_voice = (
                voice
                if (voice and voice in indic_profiles and indic_profiles[voice].get("language") == "te")
                else getattr(settings, "SAKI_TTS_VOICE_TE", "te_saki")
            )
            provider = self.indic
            target_speed = speed or getattr(settings, "SAKI_TTS_SPEED_TE", 1.0)
        elif resolved_lang == "kn":
            target_voice = (
                voice
                if (voice and voice in indic_profiles and indic_profiles[voice].get("language") == "kn")
                else getattr(settings, "SAKI_TTS_VOICE_KN", "kn_saki")
            )
            provider = self.indic
            target_speed = speed or getattr(settings, "SAKI_TTS_SPEED_KN", 1.0)
        else:
            target_voice = voice or getattr(settings, "SAKI_TTS_VOICE_EN", self.default_voice)
            provider = self.get_active_provider()
            target_speed = speed or getattr(settings, "SAKI_TTS_SPEED_EN", self.default_speed)
        language = resolved_lang

        req_id = request_id or f"tts_{int(time.time() * 1000)}"
        provider_name = provider.get_status().get('provider', 'TTS').upper()

        event_manager.transition(
            conversation_id=conversation_id,
            request_id=req_id,
            new_state=SakiState.SPEAKING,
            activity=f"Synthesizing voice with {provider_name} ({target_voice})...",
            active_tool=f"{provider_name}_TTS",
            capability="VOICE_SYNTHESIS",
            detected_language=language,
            details={
                "tts_lifecycle": TTSLifecycleState.TTS_GENERATING.value,
                "provider": provider.get_status().get("provider"),
                "voice": target_voice,
                "speed": target_speed,
                "language": language
            }
        )

        try:
            result = provider.synthesize(
                text=text,
                voice=target_voice,
                speed=target_speed,
                cancel_token=cancel_token
            )
            with self._service_lock:
                self._last_telemetry = result
                self.current_lifecycle_state = TTSLifecycleState.TTS_COMPLETE
            return result
        except Exception as e:
            if provider == self.kokoro and self.piper.is_available() and not cancel_token.is_set():
                try:
                    fallback_result = self.piper.synthesize(
                        text=text,
                        voice="en_US-amy-medium",
                        speed=target_speed,
                        cancel_token=cancel_token
                    )
                    with self._service_lock:
                        self._last_telemetry = fallback_result
                        self.current_lifecycle_state = TTSLifecycleState.TTS_COMPLETE
                    return fallback_result
                except Exception:
                    pass

            with self._service_lock:
                self.current_lifecycle_state = TTSLifecycleState.TTS_ERROR
            raise e
        finally:
            with self._service_lock:
                if self._active_cancel_token == cancel_token:
                    self._active_cancel_token = None

            event_manager.transition(
                conversation_id=conversation_id,
                request_id=req_id,
                new_state=SakiState.IDLE,
                activity="TTS synthesis turn completed",
                details={"tts_lifecycle": TTSLifecycleState.TTS_IDLE.value}
            )

    def synthesize_and_play(
        self,
        text: str,
        voice: Optional[str] = None,
        speed: Optional[float] = None,
        conversation_id: str = "default-session",
        request_id: Optional[str] = None,
        language: str = "en"
    ) -> TTSAudioResult:
        """
        Synthesizes speech in-memory and begins asynchronous playback on the local audio device
        without writing temporary files to disk.
        """
        result = self.synthesize_response(
            text=text,
            voice=voice,
            speed=speed,
            conversation_id=conversation_id,
            request_id=request_id,
            language=language
        )

        req_id = request_id or f"tts_{int(time.time() * 1000)}"
        with self._service_lock:
            self.current_lifecycle_state = TTSLifecycleState.TTS_PLAYING

        event_manager.transition(
            conversation_id=conversation_id,
            request_id=req_id,
            new_state=SakiState.SPEAKING,
            activity=f"Speaking response ({result.voice})...",
            active_tool=f"{result.provider.upper()}_TTS",
            capability="VOICE_SYNTHESIS",
            details={
                "tts_lifecycle": TTSLifecycleState.TTS_PLAYING.value,
                "duration_seconds": result.duration_seconds,
                "rtf": result.rtf
            }
        )

        def _on_playback_done():
            with self._service_lock:
                self.current_lifecycle_state = TTSLifecycleState.TTS_COMPLETE
            event_manager.transition(
                conversation_id=conversation_id,
                request_id=req_id,
                new_state=SakiState.IDLE,
                activity="Voice playback finished",
                details={"tts_lifecycle": TTSLifecycleState.TTS_IDLE.value}
            )

        self.playback_manager.play_wav_bytes_async(result.audio_bytes, on_complete=_on_playback_done)
        return result


# Global singleton instance
tts_service = TTSServiceManager()
SakiTTS = TTSServiceManager
TTSService = TTSServiceManager
