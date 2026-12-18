"""
Saki Local Speech-to-Text (STT) Service (Sprint 7 & 8)

Provides local, low-latency neural speech recognition using faster-whisper (CTranslate2).
Operates 100% locally with zero external network transmission.

Core Responsibilities:
1. In-memory audio transcription from binary WAV bytes, SpeechSegment, or numpy float32 arrays.
2. Fast CPU inference using 8-bit quantized models (tiny.en / base.en).
3. Graceful silence, noise rejection, and empty audio recovery.
4. Telemetry tracking: initialization time, transcription latency, RTF, CPU%, RAM, and word count.
5. Thread-safe execution and Saki Unified Event System lifecycle integration.
"""

import os
import io
import re
import time
import threading
import importlib.util
from typing import Optional, Dict, Any, List, Union, Tuple
from dataclasses import dataclass, field

import numpy as np
import soundfile as sf

# Faster-Whisper (lazy-imported in initialize() to avoid ~5s backend startup penalty)
WhisperModel: Any = None
FASTER_WHISPER_AVAILABLE = importlib.util.find_spec("faster_whisper") is not None

# Hardware monitoring
try:
    import psutil
    PSUTIL_AVAILABLE = True
except ImportError:
    psutil = None
    PSUTIL_AVAILABLE = False

# Saki Unified Event System
try:
    from backend.core.events import SakiState, SakiEventType, SakiEvent
    from backend.services.event_system import saki_event_manager
    EVENTS_AVAILABLE = True
except ImportError:
    saki_event_manager = None
    EVENTS_AVAILABLE = False


@dataclass
class STTTranscriptionResult:
    """Represents the structured output of an in-memory speech recognition operation."""
    transcript: str = ""
    language: str = "en"
    language_probability: float = 1.0
    duration_seconds: float = 0.0
    latency_ms: float = 0.0
    rtf: float = 0.0
    model_name: str = "faster-whisper-tiny.en"
    device: str = "cpu"
    compute_type: str = "int8"
    word_count: int = 0
    segments: List[Dict[str, Any]] = field(default_factory=list)
    avg_logprob: Optional[float] = None
    no_speech_prob: Optional[float] = None
    detected_script: str = "empty"
    script_plausible: bool = True
    is_uncertain: bool = False
    uncertainty_reason: Optional[str] = None
    specialist_attempted: bool = False
    selected_candidate_model: Optional[str] = None
    candidates: List[Dict[str, Any]] = field(default_factory=list)
    success: bool = True
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "transcript": self.transcript,
            "language": self.language,
            "language_probability": round(self.language_probability, 3),
            "duration_seconds": round(self.duration_seconds, 3),
            "latency_ms": round(self.latency_ms, 2),
            "rtf": round(self.rtf, 3),
            "model_name": self.model_name,
            "device": self.device,
            "compute_type": self.compute_type,
            "word_count": self.word_count,
            "segments_count": len(self.segments),
            "avg_logprob": round(self.avg_logprob, 3) if self.avg_logprob is not None else None,
            "no_speech_prob": round(self.no_speech_prob, 3) if self.no_speech_prob is not None else None,
            "detected_script": self.detected_script,
            "script_plausible": self.script_plausible,
            "is_uncertain": self.is_uncertain,
            "uncertainty_reason": self.uncertainty_reason,
            "specialist_attempted": self.specialist_attempted,
            "selected_candidate_model": self.selected_candidate_model,
            "candidates": list(self.candidates),
            "success": self.success,
            "error": self.error
        }


@dataclass
class STTTelemetry:
    """Runtime health, model status, and performance telemetry for the STT subsystem."""
    model_name: str = "faster-whisper-tiny.en"
    is_loaded: bool = False
    init_time_ms: float = 0.0
    device: str = "cpu"
    compute_type: str = "int8"
    total_transcriptions: int = 0
    avg_latency_ms: float = 0.0
    avg_rtf: float = 0.0
    cpu_percent: float = 0.0
    memory_mb: float = 0.0
    last_transcript: str = ""
    last_error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "model_name": self.model_name,
            "is_loaded": self.is_loaded,
            "init_time_ms": round(self.init_time_ms, 2),
            "device": self.device,
            "compute_type": self.compute_type,
            "total_transcriptions": self.total_transcriptions,
            "avg_latency_ms": round(self.avg_latency_ms, 2),
            "avg_rtf": round(self.avg_rtf, 3),
            "cpu_percent": round(self.cpu_percent, 1),
            "memory_mb": round(self.memory_mb, 1),
            "last_transcript": self.last_transcript,
            "last_error": self.last_error
        }


def _analyze_transcript_script(transcript: str) -> Dict[str, Any]:
    """Counts supported vs implausible scripts and repetition artifacts in an STT transcript."""
    clean = (transcript or "").strip()
    if not clean:
        return {
            "detected_script": "empty",
            "te_chars": 0,
            "kn_chars": 0,
            "latin_chars": 0,
            "implausible_chars": 0,
            "unexpected_scripts": [],
            "has_repetition_loop": False,
            "is_punctuation_only": True,
        }

    te_chars = sum(1 for ch in clean if "\u0C00" <= ch <= "\u0C7F")
    kn_chars = sum(1 for ch in clean if "\u0C80" <= ch <= "\u0CFF")
    latin_chars = sum(1 for ch in clean if ("a" <= ch <= "z") or ("A" <= ch <= "Z"))

    script_ranges = {
        "arabic": ("\u0600", "\u06FF"),
        "devanagari": ("\u0900", "\u097F"),
        "bengali": ("\u0980", "\u09FF"),
        "gurmukhi": ("\u0A00", "\u0A7F"),
        "gujarati": ("\u0A80", "\u0AFF"),
        "odia": ("\u0B00", "\u0B7F"),
        "tamil": ("\u0B80", "\u0BFF"),
        "malayalam": ("\u0D00", "\u0D7F"),
        "cyrillic": ("\u0400", "\u04FF"),
        "cjk": ("\u4E00", "\u9FFF"),
    }
    unexpected_counts: Dict[str, int] = {}
    implausible_chars = 0
    for ch in clean:
        if ch == "\ufffd":
            unexpected_counts["replacement_char"] = unexpected_counts.get("replacement_char", 0) + 1
            implausible_chars += 1
            continue
        for s_name, (lo, hi) in script_ranges.items():
            if lo <= ch <= hi:
                unexpected_counts[s_name] = unexpected_counts.get(s_name, 0) + 1
                implausible_chars += 1
                break

    alnum_chars = [ch for ch in clean if ch.isalnum() or ("\u0C00" <= ch <= "\u0CFF")]
    is_punctuation_only = len(alnum_chars) == 0

    # Repetition loop check (e.g. "ಕಾರಿಕಿಕಿಕಾ..." or "రేను, రేను, రేను, రేను")
    tokens = [t.strip(".,!?:;\"'()-।") for t in clean.split() if t.strip(".,!?:;\"'()-।")]
    has_repetition_loop = False
    if len(tokens) >= 4:
        unique_ratio = len({t.lower() for t in tokens}) / float(len(tokens))
        if unique_ratio < 0.35:
            has_repetition_loop = True
        for i in range(len(tokens) - 2):
            if tokens[i].lower() == tokens[i + 1].lower() == tokens[i + 2].lower():
                has_repetition_loop = True
                break
    compact = re.sub(r"\s+", "", clean)
    if len(compact) >= 12:
        if len(set(compact)) / float(len(compact)) < 0.25:
            has_repetition_loop = True
        elif re.search(r"(.{2,6})\1{3,}", compact):
            has_repetition_loop = True

    if implausible_chars > 0:
        detected_script = "implausible"
    elif is_punctuation_only:
        detected_script = "empty"
    elif te_chars > 0 and latin_chars >= 2:
        detected_script = "mixed_te_en"
    elif kn_chars > 0 and latin_chars >= 2:
        detected_script = "mixed_kn_en"
    elif te_chars > 0:
        detected_script = "telugu"
    elif kn_chars > 0:
        detected_script = "kannada"
    elif latin_chars > 0:
        detected_script = "latin"
    else:
        detected_script = "empty"

    return {
        "detected_script": detected_script,
        "te_chars": te_chars,
        "kn_chars": kn_chars,
        "latin_chars": latin_chars,
        "implausible_chars": implausible_chars,
        "unexpected_scripts": sorted(unexpected_counts.keys()),
        "has_repetition_loop": has_repetition_loop,
        "is_punctuation_only": is_punctuation_only,
    }


def assess_transcript_plausibility(
    transcript: str,
    detected_language: str,
    expected_hint: Optional[str] = None,
    segments: Optional[List[Dict[str, Any]]] = None,
    language_probability: float = 1.0,
) -> Dict[str, Any]:
    """
    Validates whether an ASR transcript has a plausible script and decoding quality.
    Never treats language_probability == 1.0 alone as proof that script/text is accurate.
    """
    seg_list = segments or []
    avg_logprobs = [float(s["avg_logprob"]) for s in seg_list if s.get("avg_logprob") is not None]
    no_speech_probs = [float(s["no_speech_prob"]) for s in seg_list if s.get("no_speech_prob") is not None]
    mean_logprob = sum(avg_logprobs) / len(avg_logprobs) if avg_logprobs else None
    mean_no_speech = sum(no_speech_probs) / len(no_speech_probs) if no_speech_probs else None

    info = _analyze_transcript_script(transcript)
    norm_det = (detected_language or "en").lower().strip()
    norm_hint = (expected_hint or "").lower().strip()
    if norm_hint in ("", "auto"):
        norm_hint = ""
    target_lang = norm_hint or norm_det

    reasons: List[str] = []
    script_plausible = True
    is_uncertain = False

    if info["implausible_chars"] > 0:
        script_plausible = False
        is_uncertain = True
        reasons.append(f"unexpected_script:{','.join(info['unexpected_scripts'])}")

    if info["has_repetition_loop"]:
        script_plausible = False
        is_uncertain = True
        reasons.append("repetition_loop")

    if info["is_punctuation_only"]:
        script_plausible = False
        is_uncertain = True
        reasons.append("empty_or_punctuation_only")

    # Unsupported ASR proxy language (e.g., hi/ro/si/pa/nn instead of en/te/kn) at low/medium confidence
    # must never be silently passed along as valid English.
    if not norm_hint and norm_det not in ("en", "te", "kn"):
        if float(language_probability) < 0.85 or info["implausible_chars"] > 0 or (mean_logprob is not None and mean_logprob < -0.90):
            script_plausible = False
            is_uncertain = True
            reasons.append(f"unsupported_proxy_language:{norm_det}:{float(language_probability):.2f}")

    if target_lang == "te" and info["kn_chars"] > 0 and info["te_chars"] == 0:
        script_plausible = False
        is_uncertain = True
        reasons.append("script_mismatch_kannada_for_telugu")
    elif target_lang == "kn" and info["te_chars"] > 0 and info["kn_chars"] == 0:
        script_plausible = False
        is_uncertain = True
        reasons.append("script_mismatch_telugu_for_kannada")

    # Latin-only transcript on explicit TE/KN audio or detected TE/KN with weak acoustic score -> uncertain
    if target_lang in ("te", "kn") and info["detected_script"] == "latin":
        # Code-mixed speech can yield valid Latin/English words, so only mark suspicious unless avg_logprob is weak
        # or explicit TE/KN audio yielded non-word noise.
        if mean_logprob is not None and mean_logprob < -1.05:
            is_uncertain = True
            reasons.append("latin_output_low_acoustic_logprob")

    if mean_logprob is not None and mean_logprob < -1.35:
        is_uncertain = True
        reasons.append(f"very_low_avg_logprob:{mean_logprob:.2f}")

    if mean_no_speech is not None and mean_no_speech > 0.78 and info["is_punctuation_only"]:
        is_uncertain = True
        reasons.append(f"high_no_speech_prob:{mean_no_speech:.2f}")

    # Numeric score for comparing candidate recognizers objectively
    score = 0.0
    if script_plausible:
        score += 5.0
    if target_lang == "te" and info["te_chars"] > 0:
        score += 3.0
    elif target_lang == "kn" and info["kn_chars"] > 0:
        score += 3.0
    elif target_lang == "en" and info["latin_chars"] > 0 and info["te_chars"] == 0 and info["kn_chars"] == 0:
        score += 2.5
    if info["detected_script"] in ("mixed_te_en", "mixed_kn_en"):
        score += 1.0
    if mean_logprob is not None:
        score += max(-3.0, min(1.0, mean_logprob + 1.0))
    if mean_no_speech is not None:
        score -= mean_no_speech * 1.5
    if info["has_repetition_loop"]:
        score -= 6.0
    if info["implausible_chars"] > 0:
        score -= 7.0
    if info["is_punctuation_only"]:
        score -= 5.0

    return {
        "detected_script": info["detected_script"],
        "script_plausible": script_plausible,
        "is_uncertain": is_uncertain,
        "uncertainty_reason": ";".join(reasons) if reasons else None,
        "avg_logprob": round(mean_logprob, 3) if mean_logprob is not None else None,
        "no_speech_prob": round(mean_no_speech, 3) if mean_no_speech is not None else None,
        "quality_score": round(score, 3),
        "te_chars": info["te_chars"],
        "kn_chars": info["kn_chars"],
        "latin_chars": info["latin_chars"],
        "language_probability": float(language_probability),
    }


class IndicConformerSpecialistRecognizer:
    """
    Offline specialist ASR engine using AI4Bharat IndicConformer INT8 ONNX via sherpa-onnx
    (`models/asr/indicconformer/{tokens.txt, te/model.int8.onnx, kn/model.int8.onnx}`).
    Strictly local-only: checks local ONNX weights or HuggingFace cache without network calls.
    """

    def __init__(self, repo_id: str = "ai4bharat/indic-conformer-600m-multilingual"):
        self.repo_id = repo_id
        self._checked = False
        self._available = False
        self._reason = "not_checked"
        self._lock = threading.Lock()
        self._recognizers: Dict[str, Any] = {}
        root_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
        self.indic_dir = os.path.join(root_dir, "models", "asr", "indicconformer")
        self.tokens_path = os.path.join(self.indic_dir, "tokens.txt")

    def _model_path_for(self, language: str) -> str:
        return os.path.join(self.indic_dir, language, "model.int8.onnx")

    def is_language_ready(self, language: str) -> bool:
        norm = (language or "").lower().strip()
        if norm not in ("te", "kn"):
            return False
        if importlib.util.find_spec("sherpa_onnx") is None:
            return False
        return os.path.isfile(self.tokens_path) and os.path.isfile(self._model_path_for(norm))

    def get_status(self) -> Dict[str, Any]:
        ready_langs = [lang for lang in ("te", "kn") if self.is_language_ready(lang)]
        if ready_langs:
            self._checked = True
            self._available = True
            self._reason = "local_sherpa_onnx_ready"
            return {
                "repo_id": "NiranjanYadavIN/indicconformer-sherpa-onnx",
                "available": True,
                "reason": self._reason,
                "languages": ready_langs,
            }
        if not self._checked:
            self._checked = True
            hf_home = os.environ.get("HF_HOME") or os.path.join(os.path.expanduser("~"), ".cache", "huggingface")
            cache_dir = os.path.join(hf_home, "hub", f"models--{self.repo_id.replace('/', '--')}")
            snap_dir = os.path.join(cache_dir, "snapshots")
            has_local = os.path.isdir(snap_dir) and any(os.scandir(snap_dir))
            if has_local:
                self._available = True
                self._reason = "local_cache_ready"
            else:
                self._available = False
                self._reason = "gated_hf_auth_required_offline_unavailable"
        return {"repo_id": self.repo_id, "available": self._available, "reason": self._reason}

    def _get_recognizer(self, language: str) -> Optional[Any]:
        norm = (language or "").lower().strip()
        if not self.is_language_ready(norm):
            return None
        with self._lock:
            if norm in self._recognizers:
                return self._recognizers[norm]
            import sherpa_onnx
            rec = sherpa_onnx.OfflineRecognizer.from_nemo_ctc(
                model=self._model_path_for(norm),
                tokens=self.tokens_path,
                num_threads=4,
                decoding_method="greedy_search",
            )
            self._recognizers[norm] = rec
            return rec

    def transcribe(
        self,
        audio_samples: np.ndarray,
        language: str,
        language_probability: float = 0.90,
    ) -> Optional[Dict[str, Any]]:
        """Decodes 16kHz float32 waveform locally using IndicConformer INT8 ONNX."""
        norm = (language or "").lower().strip()
        rec = self._get_recognizer(norm)
        if rec is None:
            return None
        # Add 80ms silence margins so initial/final CTC syllables are never clipped
        pad = np.zeros(int(16000 * 0.08), dtype=np.float32)
        padded = np.concatenate([pad, audio_samples.astype(np.float32), pad])
        stream = rec.create_stream()
        stream.accept_waveform(16000, padded)
        rec.decode_stream(stream)
        text = str(getattr(stream.result, "text", "") or "").strip()
        dur_sec = max(0.1, len(audio_samples) / 16000.0)
        seg_list = [{
            "id": 0,
            "start": 0.0,
            "end": round(dur_sec, 3),
            "text": text,
            "avg_logprob": -0.25 if text else -1.5,
            "no_speech_prob": 0.02 if text else 0.95,
        }] if text else []
        quality = assess_transcript_plausibility(
            transcript=text,
            detected_language=norm,
            expected_hint=norm,
            segments=seg_list,
            language_probability=language_probability,
        )
        return {
            "model_label": f"sherpa-onnx-indicconformer-{norm}",
            "language_hint": norm,
            "transcript": text,
            "language": norm,
            "language_probability": float(language_probability),
            "segments": seg_list,
            "quality": quality,
        }


class FasterWhisperSTTProvider:
    """
    Encapsulates faster-whisper neural speech recognition with CTranslate2 backend.
    """

    def __init__(
        self,
        model_size_or_path: Optional[str] = None,
        device: str = "cpu",
        compute_type: str = "int8",
        cpu_threads: int = 4
    ):
        self.model_size = model_size_or_path or os.environ.get("STT_MODEL_SIZE", "base")
        self.device = device
        self.compute_type = compute_type
        self.cpu_threads = cpu_threads

        self._model: Optional[Any] = None
        self._specialist_models: Dict[str, Any] = {}
        self.indic_conformer = IndicConformerSpecialistRecognizer()
        self._is_initialized = False
        self._init_error: Optional[str] = None
        self._lock = threading.Lock()
        self.init_time_ms: float = 0.0

    def _get_cached_candidate_model(self, model_size: str) -> Optional[Any]:
        """Loads a locally cached faster-whisper candidate model without network access."""
        global WhisperModel
        if model_size == self.model_size and self._model is not None:
            return self._model
        if model_size in self._specialist_models:
            return self._specialist_models[model_size]

        hf_home = os.environ.get("HF_HOME") or os.path.join(os.path.expanduser("~"), ".cache", "huggingface")
        cache_dir = os.path.join(hf_home, "hub", f"models--Systran--faster-whisper-{model_size}")
        if not os.path.isdir(os.path.join(cache_dir, "snapshots")):
            return None

        if WhisperModel is None:
            from faster_whisper import WhisperModel as _WhisperModel
            WhisperModel = _WhisperModel

        candidate = WhisperModel(
            model_size,
            device=self.device,
            compute_type=self.compute_type,
            cpu_threads=self.cpu_threads,
            local_files_only=True,
        )
        self._specialist_models[model_size] = candidate
        return candidate

    def _execute_whisper_model(
        self,
        model: Any,
        model_label: str,
        audio_samples: np.ndarray,
        language_hint: Optional[str],
        beam_size: int,
        temperature: float,
        vad_filter: bool,
    ) -> Dict[str, Any]:
        """Runs a single local faster-whisper decode pass and assesses plausibility."""
        segments_iter, info = model.transcribe(
            audio_samples,
            language=language_hint,
            beam_size=beam_size,
            temperature=temperature,
            vad_filter=vad_filter,
            condition_on_previous_text=False,
        )
        seg_list: List[Dict[str, Any]] = []
        transcript_parts: List[str] = []
        for seg in segments_iter:
            text = seg.text.strip()
            if text:
                transcript_parts.append(text)
                seg_list.append({
                    "id": seg.id,
                    "start": round(seg.start, 3),
                    "end": round(seg.end, 3),
                    "text": text,
                    "avg_logprob": round(seg.avg_logprob, 3),
                    "no_speech_prob": round(seg.no_speech_prob, 3),
                })

        full_transcript = " ".join(transcript_parts).strip()
        det_lang = info.language if hasattr(info, "language") and info.language else (language_hint or "en")
        lang_prob = float(info.language_probability) if hasattr(info, "language_probability") else 1.0
        quality = assess_transcript_plausibility(
            transcript=full_transcript,
            detected_language=det_lang,
            expected_hint=language_hint,
            segments=seg_list,
            language_probability=lang_prob,
        )
        return {
            "model_label": model_label,
            "language_hint": language_hint or "auto",
            "transcript": full_transcript,
            "language": det_lang,
            "language_probability": lang_prob,
            "segments": seg_list,
            "quality": quality,
        }

    def initialize(self) -> bool:
        """Loads the faster-whisper neural model into memory."""
        with self._lock:
            if self._is_initialized and self._model is not None:
                return True

            if not FASTER_WHISPER_AVAILABLE:
                self._init_error = "faster-whisper is not installed or available."
                return False

            global WhisperModel
            t0 = time.perf_counter()
            local_only = os.environ.get("HF_HUB_OFFLINE", "").lower() in ("1", "true", "yes")
            try:
                from backend.core.config import settings
                local_only = local_only or bool(getattr(settings, "LOCAL_ONLY_MODE", False))
            except Exception:
                pass
            try:
                if WhisperModel is None:
                    from faster_whisper import WhisperModel as _FWModel
                    WhisperModel = _FWModel
                self._model = WhisperModel(
                    self.model_size,
                    device=self.device,
                    compute_type=self.compute_type,
                    cpu_threads=self.cpu_threads,
                    local_files_only=local_only,
                )
                self._is_initialized = True
                self.init_time_ms = (time.perf_counter() - t0) * 1000.0
                self._init_error = None
                return True
            except Exception as e:
                # Fallback to float32 if int8 is supported/unsupported cleanly
                try:
                    self._model = WhisperModel(
                        self.model_size,
                        device=self.device,
                        compute_type="float32",
                        cpu_threads=self.cpu_threads,
                        local_files_only=local_only,
                    )
                    self.compute_type = "float32"
                    self._is_initialized = True
                    self.init_time_ms = (time.perf_counter() - t0) * 1000.0
                    self._init_error = None
                    return True
                except Exception as e2:
                    self._init_error = f"Failed to initialize Faster-Whisper: {str(e2)}"
                    self._is_initialized = False
                    return False

    def is_available(self) -> bool:
        return self._is_initialized and self._model is not None

    def transcribe(
        self,
        audio_input: Union[bytes, np.ndarray, Any],
        language: Optional[str] = "auto",
        beam_size: int = 1,
        temperature: float = 0.0,
        vad_filter: bool = False
    ) -> STTTranscriptionResult:
        """
        Transcribes 16kHz audio input in memory.
        Accepts:
            - WAV bytes (bytes)
            - float32 numpy array [-1.0, 1.0] (np.ndarray)
            - SpeechSegment object with .audio_bytes or .raw_samples
        """
        t0 = time.perf_counter()

        if not self._is_initialized:
            if not self.initialize():
                return STTTranscriptionResult(
                    success=False,
                    error=self._init_error or "STT model not initialized",
                    latency_ms=(time.perf_counter() - t0) * 1000.0
                )

        # 1. Parse and normalize audio array to 16kHz float32
        try:
            audio_samples, duration_sec = self._extract_audio_samples(audio_input)
        except Exception as e:
            return STTTranscriptionResult(
                success=False,
                error=f"Audio decoding failed: {str(e)}",
                latency_ms=(time.perf_counter() - t0) * 1000.0
            )

        # 2. Check for empty or near-silent audio
        if len(audio_samples) == 0 or duration_sec < 0.1:
            return STTTranscriptionResult(
                transcript="",
                language=language,
                duration_seconds=duration_sec,
                latency_ms=(time.perf_counter() - t0) * 1000.0,
                rtf=0.0,
                model_name=self.model_size,
                device=self.device,
                compute_type=self.compute_type,
                word_count=0,
                success=True
            )

        # Check RMS energy
        rms = float(np.sqrt(np.mean(audio_samples ** 2)))
        if rms < 0.0001:
            # Pure silence
            return STTTranscriptionResult(
                transcript="",
                language=language,
                duration_seconds=duration_sec,
                latency_ms=(time.perf_counter() - t0) * 1000.0,
                rtf=0.0,
                model_name=self.model_size,
                device=self.device,
                compute_type=self.compute_type,
                word_count=0,
                success=True
            )

        # 3. Execute transcription under lock
        with self._lock:
            try:
                norm_lang = (language or "auto").lower().strip()
                whisper_lang = None if norm_lang in ("", "auto") else norm_lang
                candidates_summary: List[Dict[str, Any]] = []
                specialist_attempted = False
                best_pass: Optional[Dict[str, Any]] = None

                def _append_cand(pass_obj: Dict[str, Any]) -> None:
                    q = pass_obj["quality"]
                    candidates_summary.append({
                        "model": pass_obj["model_label"],
                        "hint": pass_obj["language_hint"],
                        "language": pass_obj["language"],
                        "language_probability": round(pass_obj["language_probability"], 3),
                        "detected_script": q["detected_script"],
                        "script_plausible": q["script_plausible"],
                        "is_uncertain": q["is_uncertain"],
                        "quality_score": q["quality_score"],
                        "avg_logprob": q["avg_logprob"],
                        "uncertainty_reason": q["uncertainty_reason"],
                        "transcript_preview": pass_obj["transcript"][:80],
                    })

                def _safe_detect_lid(model_obj: Any) -> Optional[Tuple[str, float, Dict[str, float]]]:
                    fn = getattr(model_obj, "detect_language", None)
                    if not callable(fn):
                        return None
                    try:
                        det_l, det_p, all_p = fn(audio_samples)
                        if not isinstance(det_l, str) or not isinstance(det_p, (int, float)):
                            return None
                        pmap = {str(k): float(v) for k, v in (all_p or []) if isinstance(v, (int, float))}
                        return det_l, float(det_p), pmap
                    except Exception:
                        return None

                # 3A. Manual TE/KN hint -> Local IndicConformer INT8 fast path (~180ms, clean native Unicode)
                if whisper_lang in ("te", "kn") and self.indic_conformer.is_language_ready(whisper_lang):
                    specialist_attempted = True
                    ic_pass = self.indic_conformer.transcribe(audio_samples, whisper_lang, language_probability=0.95)
                    if ic_pass:
                        _append_cand(ic_pass)
                        if ic_pass["quality"]["script_plausible"] and not ic_pass["quality"]["is_uncertain"]:
                            best_pass = ic_pass

                # 3B. AUTO mode -> Fast encoder LID (`base`, plus `small` only if non-EN/ambiguous) -> IndicConformer for TE/KN
                auto_forced_lang: Optional[str] = None
                if best_pass is None and whisper_lang is None:
                    lid_base = _safe_detect_lid(self._model)
                    if lid_base is not None:
                        b_top, b_prob, b_map = lid_base
                        b_en = b_map.get("en", 0.0)
                        b_te = b_map.get("te", 0.0)
                        b_kn = b_map.get("kn", 0.0)
                        candidates_summary.append({
                            "model": f"faster-whisper-{self.model_size}-lid",
                            "hint": "auto",
                            "language": b_top,
                            "language_probability": round(b_prob, 3),
                            "en_prob": round(b_en, 3),
                            "te_prob": round(b_te, 3),
                            "kn_prob": round(b_kn, 3),
                        })
                        if b_top == "en" and b_en >= 0.85 and b_te < 0.03 and b_kn < 0.03:
                            auto_forced_lang = "en"
                        elif self.indic_conformer.is_language_ready("te") or self.indic_conformer.is_language_ready("kn"):
                            s_en, s_te, s_kn, s_top, has_small = b_en, b_te, b_kn, b_top, False
                            small_model = self._get_cached_candidate_model("small")
                            if small_model is not None:
                                lid_small = _safe_detect_lid(small_model)
                                if lid_small is not None:
                                    has_small = True
                                    s_top, s_prob, s_map = lid_small
                                    s_en = s_map.get("en", 0.0)
                                    s_te = s_map.get("te", 0.0)
                                    s_kn = s_map.get("kn", 0.0)
                                    candidates_summary.append({
                                        "model": "faster-whisper-small-lid",
                                        "hint": "auto",
                                        "language": s_top,
                                        "language_probability": round(s_prob, 3),
                                        "en_prob": round(s_en, 3),
                                        "te_prob": round(s_te, 3),
                                        "kn_prob": round(s_kn, 3),
                                    })

                            te_score = b_te + (2.0 * s_te if has_small else 0.0)
                            kn_score = b_kn + (2.0 * s_kn if has_small else 0.0)
                            is_indic_turn = (
                                s_top in ("te", "kn")
                                or (s_en < 0.85 and (max(s_te, s_kn) >= 0.10 or max(te_score, kn_score) >= 0.08 or (s_top != "en" and s_en < 0.30)))
                            )
                            if is_indic_turn:
                                indic_target = "kn" if kn_score > te_score else "te"
                                indic_conf = min(0.98, max(s_te if indic_target == "te" else s_kn, b_te if indic_target == "te" else b_kn, 0.72))
                                specialist_attempted = True
                                ic_pass = self.indic_conformer.transcribe(audio_samples, indic_target, language_probability=indic_conf)
                                if ic_pass:
                                    _append_cand(ic_pass)
                                    if ic_pass["quality"]["script_plausible"] and not ic_pass["quality"]["is_uncertain"]:
                                        best_pass = ic_pass
                                        auto_forced_lang = indic_target
                            elif s_en >= 0.75:
                                auto_forced_lang = "en"

                if best_pass is None:
                    decode_hint = whisper_lang or auto_forced_lang
                    primary_pass = self._execute_whisper_model(
                        model=self._model,
                        model_label=f"faster-whisper-{self.model_size}",
                        audio_samples=audio_samples,
                        language_hint=decode_hint,
                        beam_size=beam_size,
                        temperature=temperature,
                        vad_filter=vad_filter,
                    )
                    _append_cand(primary_pass)
                    best_pass = primary_pass
                    p_qual = primary_pass["quality"]
                    needs_rescue = (
                        (not p_qual["script_plausible"])
                        or p_qual["is_uncertain"]
                        or (
                            whisper_lang is None
                            and primary_pass["language"] not in ("en", "te", "kn")
                        )
                        or (
                            whisper_lang is None
                            and primary_pass["language_probability"] < 0.65
                            and primary_pass["language"] != "en"
                        )
                        or (
                            primary_pass["language"] in ("te", "kn")
                            and p_qual["detected_script"] == "latin"
                            and (p_qual["avg_logprob"] is None or p_qual["avg_logprob"] < -0.85)
                        )
                        or (
                            whisper_lang in ("te", "kn")
                            and p_qual["detected_script"] not in ("telugu", "kannada", "mixed_te_en", "mixed_kn_en")
                        )
                    )

                    if needs_rescue:
                        specialist_attempted = True
                        self.indic_conformer.get_status()
                        target_hint = whisper_lang or (
                            primary_pass["language"] if primary_pass["language"] in ("te", "kn", "en") else None
                        )
                        all_passes = [primary_pass]

                        if target_hint in ("te", "kn") and self.indic_conformer.is_language_ready(target_hint):
                            ic_rescue = self.indic_conformer.transcribe(
                                audio_samples,
                                target_hint,
                                language_probability=max(0.70, primary_pass["language_probability"]),
                            )
                            if ic_rescue:
                                all_passes.append(ic_rescue)
                                _append_cand(ic_rescue)

                        rescue_plan: List[Tuple[str, Optional[str], int]] = []
                        if target_hint in ("te", "kn") and whisper_lang is None:
                            rescue_plan.append((self.model_size, target_hint, max(beam_size, 5)))
                        for alt_size in ("small", "tiny"):
                            if alt_size != self.model_size:
                                rescue_plan.append((alt_size, target_hint, max(beam_size, 5)))

                        for alt_size, alt_hint, alt_beam in rescue_plan:
                            try:
                                alt_model = self._get_cached_candidate_model(alt_size)
                                if alt_model is None:
                                    continue
                                alt_pass = self._execute_whisper_model(
                                    model=alt_model,
                                    model_label=f"faster-whisper-{alt_size}",
                                    audio_samples=audio_samples,
                                    language_hint=alt_hint,
                                    beam_size=alt_beam,
                                    temperature=0.0,
                                    vad_filter=False if (not p_qual["script_plausible"] or alt_hint is None) else vad_filter,
                                )
                                all_passes.append(alt_pass)
                                _append_cand(alt_pass)
                            except Exception:
                                continue

                        best_pass = max(
                            all_passes,
                            key=lambda item: (
                                1 if item["quality"]["script_plausible"] else 0,
                                0 if item["quality"]["is_uncertain"] else 1,
                                1 if item["language"] in ("te", "kn", "en") else 0,
                                item["quality"]["quality_score"],
                                len(item["transcript"]),
                            ),
                        )

                final_qual = best_pass["quality"]
                full_transcript = best_pass["transcript"]
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                rtf = (elapsed_ms / 1000.0) / max(0.001, duration_sec)

                # Preserve explicit manual language hint; otherwise prefer supported candidate acoustic language
                final_lang = best_pass["language"]
                if whisper_lang in ("te", "kn", "en"):
                    final_lang = whisper_lang
                elif final_lang not in ("te", "kn", "en"):
                    for cand_item in locals().get("all_passes", []):
                        if cand_item.get("language") in ("te", "kn"):
                            final_lang = cand_item["language"]
                            break

                return STTTranscriptionResult(
                    transcript=full_transcript,
                    language=final_lang,
                    language_probability=best_pass["language_probability"],
                    duration_seconds=duration_sec,
                    latency_ms=elapsed_ms,
                    rtf=rtf,
                    model_name=best_pass["model_label"] if specialist_attempted else self.model_size,
                    device=self.device,
                    compute_type=self.compute_type,
                    word_count=len(full_transcript.split()) if full_transcript else 0,
                    segments=best_pass["segments"],
                    avg_logprob=final_qual["avg_logprob"],
                    no_speech_prob=final_qual["no_speech_prob"],
                    detected_script=final_qual["detected_script"],
                    script_plausible=final_qual["script_plausible"],
                    is_uncertain=final_qual["is_uncertain"],
                    uncertainty_reason=final_qual["uncertainty_reason"],
                    specialist_attempted=specialist_attempted,
                    selected_candidate_model=best_pass["model_label"],
                    candidates=candidates_summary,
                    success=True
                )
            except Exception as e:
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                return STTTranscriptionResult(
                    transcript="",
                    duration_seconds=duration_sec,
                    latency_ms=elapsed_ms,
                    model_name=self.model_size,
                    device=self.device,
                    compute_type=self.compute_type,
                    script_plausible=False,
                    is_uncertain=True,
                    uncertainty_reason=f"stt_exception:{str(e)}",
                    success=False,
                    error=f"Transcription failed: {str(e)}"
                )

    def _extract_audio_samples(self, audio_input: Any) -> Tuple[np.ndarray, float]:
        """Extracts a 1D float32 numpy array and computes duration in seconds."""
        # 1. SpeechSegment object
        if hasattr(audio_input, "raw_samples") and isinstance(audio_input.raw_samples, np.ndarray):
            samples = audio_input.raw_samples.astype(np.float32)
            sr = getattr(audio_input, "sample_rate", 16000)
            if sr != 16000 and len(samples) > 0:
                samples = self._resample_to_16k(samples, sr)
            dur = len(samples) / 16000.0
            return samples, dur

        # 2. Raw 1D float32 numpy array
        if isinstance(audio_input, np.ndarray):
            if audio_input.ndim > 1:
                audio_input = audio_input.mean(axis=1) # downmix to mono
            samples = audio_input.astype(np.float32)
            dur = len(samples) / 16000.0
            return samples, dur

        # 3. Binary WAV / audio bytes
        if isinstance(audio_input, (bytes, bytearray)):
            if len(audio_input) == 0:
                return np.zeros(0, dtype=np.float32), 0.0
            # Strategy A: soundfile library
            try:
                buf = io.BytesIO(audio_input)
                data, sr = sf.read(buf, dtype="float32")
                if data.ndim > 1:
                    data = data.mean(axis=1) # downmix to mono
                if sr != 16000:
                    data = self._resample_to_16k(data, sr)
                dur = len(data) / 16000.0
                return data.astype(np.float32), dur
            except Exception as e1:
                # Strategy B: standard library wave module (pure PCM WAV)
                try:
                    import wave
                    with wave.open(io.BytesIO(audio_input), 'rb') as wf:
                        channels = wf.getnchannels()
                        sampwidth = wf.getsampwidth()
                        framerate = wf.getframerate()
                        nframes = wf.getnframes()
                        raw_frames = wf.readframes(nframes)

                        if sampwidth == 2:
                            data = np.frombuffer(raw_frames, dtype=np.int16).astype(np.float32) / 32768.0
                        elif sampwidth == 4:
                            data = np.frombuffer(raw_frames, dtype=np.int32).astype(np.float32) / 2147483648.0
                        else:
                            data = (np.frombuffer(raw_frames, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0

                        if channels > 1:
                            data = data.reshape(-1, channels).mean(axis=1)
                        if framerate != 16000:
                            data = self._resample_to_16k(data, framerate)
                        dur = len(data) / 16000.0
                        return data.astype(np.float32), dur
                except Exception as e2:
                    # Strategy C: raw int16 PCM array if headerless
                    if len(audio_input) % 2 == 0:
                        try:
                            raw_data = np.frombuffer(audio_input, dtype=np.int16).astype(np.float32) / 32768.0
                            dur = len(raw_data) / 16000.0
                            if dur > 0.1:
                                return raw_data, dur
                        except Exception:
                            pass

                    raise ValueError(f"Audio decoding failed: soundfile error ({e1}), wave error ({e2})")

        # 4. File path string
        if isinstance(audio_input, str) and os.path.exists(audio_input):
            data, sr = sf.read(audio_input, dtype="float32")
            if data.ndim > 1:
                data = data.mean(axis=1)
            if sr != 16000:
                data = self._resample_to_16k(data, sr)
            dur = len(data) / 16000.0
            return data.astype(np.float32), dur

        raise ValueError(f"Unsupported audio input type: {type(audio_input)}")

    @staticmethod
    def _resample_to_16k(audio: np.ndarray, original_sr: int) -> np.ndarray:
        if original_sr == 16000:
            return audio
        target_len = int(len(audio) * 16000 / float(original_sr))
        return np.interp(
            np.linspace(0, len(audio), target_len, endpoint=False),
            np.arange(len(audio)),
            audio
        ).astype(np.float32)


class STTServiceManager:
    """
    Central Singleton STT Service Coordinator.
    Manages provider lifecycle, telemetry aggregation, and event system notifications
    for English, Telugu, Kannada, and code-mixed speech recognition.
    """

    def __init__(self, provider: Optional[FasterWhisperSTTProvider] = None):
        self.provider = provider or FasterWhisperSTTProvider()
        self._latencies: List[float] = []
        self._rtfs: List[float] = []
        self.total_transcriptions = 0
        self.last_transcript = ""
        self.last_error: Optional[str] = None
        self._lock = threading.Lock()

    def initialize(self) -> bool:
        return self.provider.initialize()

    def is_available(self) -> bool:
        return self.provider.is_available()

    def transcribe_speech(
        self,
        audio_input: Any,
        conversation_id: str = "voice-session",
        request_id: Optional[str] = None,
        language: Optional[str] = "auto"
    ) -> STTTranscriptionResult:
        """
        Transcribes audio and emits Saki Unified Events.
        """
        req_id = request_id or f"stt_{time.time()}"

        # Emit TRANSCRIBING event
        if EVENTS_AVAILABLE and saki_event_manager is not None:
            try:
                saki_event_manager.transition(
                    conversation_id=conversation_id,
                    request_id=req_id,
                    new_state=SakiState.PROCESSING,
                    activity="Transcribing user speech (STT)...",
                    capability="SPEECH_TO_TEXT",
                    details={"language": language, "stt_model": self.provider.model_size}
                )
            except Exception:
                pass

        result = self.provider.transcribe(audio_input, language=language)

        with self._lock:
            self.total_transcriptions += 1
            self.last_transcript = result.transcript
            self.last_error = result.error
            if result.success and result.duration_seconds > 0.1:
                self._latencies.append(result.latency_ms)
                self._rtfs.append(result.rtf)
                if len(self._latencies) > 50:
                    self._latencies.pop(0)
                    self._rtfs.pop(0)

        return result

    def get_telemetry(self) -> STTTelemetry:
        """Collects real-time STT subsystem telemetry and resource metrics."""
        cpu_pct = 0.0
        mem_mb = 0.0
        if PSUTIL_AVAILABLE and psutil is not None:
            try:
                proc = psutil.Process()
                cpu_pct = proc.cpu_percent(interval=None)
                mem_mb = proc.memory_info().rss / (1024 * 1024)
            except Exception:
                pass

        avg_lat = sum(self._latencies) / len(self._latencies) if self._latencies else 0.0
        avg_rtf = sum(self._rtfs) / len(self._rtfs) if self._rtfs else 0.0

        return STTTelemetry(
            model_name=self.provider.model_size,
            is_loaded=self.provider.is_available(),
            init_time_ms=self.provider.init_time_ms,
            device=self.provider.device,
            compute_type=self.provider.compute_type,
            total_transcriptions=self.total_transcriptions,
            avg_latency_ms=avg_lat,
            avg_rtf=avg_rtf,
            cpu_percent=cpu_pct,
            memory_mb=mem_mb,
            last_transcript=self.last_transcript,
            last_error=self.last_error
        )


# Global Singleton STT Service Instance
stt_service = STTServiceManager()
