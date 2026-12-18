"""
Saki Phoneme-to-Viseme Aligner (Phase 3.3)
=========================================
Aligns Kokoro neural speech audio with Saki's canonical 10-viseme library.
Extracts IPA phonemes from the native Kokoro tokenizer, performs acoustic energy
onset/offset boundary detection on synthesized WAV audio, applies intrinsic
phonetic class duration weighting, coalesces redundant visemes to prevent jitter,
and produces precise blend-shape targets for the Godot 3D avatar runtime.
"""

import io
import math
from typing import List, Dict, Optional, Tuple, Any
from dataclasses import dataclass, field

# Optional numerical audio analysis
np = None
sf = None
try:
    import numpy as np
    import soundfile as sf
except ImportError:
    pass

from saki_lipsync_engine import CANONICAL_VISEMES, PHONEME_TO_VISEME_MAP


@dataclass
class VisemeFrame:
    """Discrete viseme animation frame synchronized to audio."""
    viseme: str
    start_time: float
    duration: float
    confidence: float
    chunk_id: str = ""
    blendshape_targets: Dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "viseme": self.viseme,
            "start_time": round(self.start_time, 3),
            "duration": round(self.duration, 3),
            "confidence": round(self.confidence, 2),
            "chunk_id": self.chunk_id,
            "blendshape_targets": self.blendshape_targets
        }


# Canonical Saki 10 Visemes plus Rest
ALL_VISEMES = CANONICAL_VISEMES + ["Rest"]

# Intrinsic phonetic duration weights
PHONETIC_WEIGHTS: Dict[str, float] = {
    "AA": 1.5,
    "EE": 1.4,
    "IH": 1.1,
    "OH": 1.5,
    "OU": 1.5,
    "FV": 1.0,
    "MBP": 0.7,
    "L": 0.9,
    "WQ": 1.0,
    "TH": 0.8,
    "Rest": 0.8
}

# IPA symbol to Canonical Saki Viseme mapping
IPA_TO_VISEME: Dict[str, str] = {
    # Vowels - Open / Throat / Low
    'ɑ': 'AA', 'æ': 'AA', 'ʌ': 'AA', 'a': 'AA', 'ä': 'AA', 'aɪ': 'AA', 'ɑː': 'AA',
    # Vowels - Front Spread / High
    'e': 'EE', 'eɪ': 'EE', 'ɛ': 'EE', 'i': 'EE', 'iː': 'EE', 'ɪə': 'EE',
    # Vowels - Short / Lax / Central
    'ɪ': 'IH', 'ə': 'IH', 'ɨ': 'IH', 'ɜː': 'IH', 'j': 'IH',
    # Vowels - Back Mid Rounded
    'o': 'OH', 'oʊ': 'OH', 'ɔ': 'OH', 'ɔɪ': 'OH', 'ɔː': 'OH',
    # Vowels - High Rounded / Pucker
    'u': 'OU', 'uː': 'OU', 'ʊ': 'OU', 'aʊ': 'OU', 'juː': 'OU',
    # Consonants - Labiodental
    'f': 'FV', 'v': 'FV',
    # Consonants - Bilabial Closures
    'm': 'MBP', 'b': 'MBP', 'p': 'MBP',
    # Consonants - Alveolar Lateral
    'l': 'L', 'ɫ': 'L',
    # Consonants - Labiovelar / Retroflex
    'w': 'WQ', 'r': 'WQ', 'ɹ': 'WQ', 'ɻ': 'WQ',
    # Consonants - Dental / Sibilant / Plosives / Affricates
    'θ': 'TH', 'ð': 'TH', 's': 'TH', 'z': 'TH', 'ʃ': 'TH', 'ʒ': 'TH',
    't': 'TH', 'd': 'TH', 'n': 'TH', 'ŋ': 'TH', 'k': 'TH', 'g': 'TH',
    'tʃ': 'TH', 'dʒ': 'TH', 'h': 'AA',
    # Silence / Pauses
    ' ': 'Rest', '.': 'Rest', ',': 'Rest', '!': 'Rest', '?': 'Rest',
    '—': 'Rest', '…': 'Rest', '।': 'Rest', '॥': 'Rest'
}


class PhonemeVisemeAligner:
    """
    Authoritative phonetic alignment engine.
    Translates text and Kokoro audio bytes into timed VisemeFrames.
    """

    def __init__(self):
        pass

    def align(
        self,
        text: str,
        audio_bytes: bytes,
        sample_rate: int = 24000,
        chunk_id: str = "",
        tokenizer: Optional[Any] = None
    ) -> List[VisemeFrame]:
        """
        Aligns the phonemes of text to audio_bytes, returning a list of VisemeFrames.
        Guarantees non-empty, robust output even on edge cases or silent audio.
        """
        if not text or not audio_bytes:
            return [self._create_frame("Rest", 0.0, 0.5, 1.0, chunk_id)]

        try:
            # 1. Waveform energy detection for onset and offset
            total_duration, t_start, t_end = self._detect_voice_boundaries(audio_bytes, sample_rate)
            if total_duration <= 0.05:
                total_duration = 0.5

            voiced_duration = max(0.1, t_end - t_start)

            # 2. Phonemize text using Kokoro tokenizer or fallback
            phonemes_str = self._phonemize(text, tokenizer)

            # 3. Map phoneme symbols to canonical visemes
            viseme_seq = self._map_to_visemes(phonemes_str, text)
            if not viseme_seq:
                viseme_seq = ["AA", "EE", "Rest"]

            # 4. Allocate weighted durations
            weights = [PHONETIC_WEIGHTS.get(v, 1.0) for v in viseme_seq]
            total_weight = sum(weights)
            scale = voiced_duration / total_weight if total_weight > 0 else 1.0

            raw_frames: List[VisemeFrame] = []

            # Pre-speech silence frame
            if t_start > 0.03:
                raw_frames.append(self._create_frame("Rest", 0.0, t_start, 0.95, chunk_id))

            # Speech viseme frames
            curr_time = t_start
            for v, w in zip(viseme_seq, weights):
                dur = max(0.03, w * scale)
                raw_frames.append(self._create_frame(v, curr_time, dur, 0.90, chunk_id))
                curr_time += dur

            # Post-speech trailing silence frame
            if total_duration - curr_time > 0.03:
                trailing_dur = total_duration - curr_time
                raw_frames.append(self._create_frame("Rest", curr_time, trailing_dur, 0.95, chunk_id))

            # 5. Coalesce consecutive identical visemes
            return self._coalesce_frames(raw_frames)

        except Exception as e:
            # Safe fallback: create rhythmic cadence across audio duration
            return self._generate_fallback_frames(text, audio_bytes, chunk_id)

    def _detect_voice_boundaries(
        self,
        audio_bytes: bytes,
        sample_rate: int
    ) -> Tuple[float, float, float]:
        """Calculates total duration and voice onset/offset times via RMS energy."""
        if sf is None or np is None:
            # Fallback duration estimate from bytes (16-bit mono PCM in WAV)
            dur = max(0.2, (len(audio_bytes) - 44) / (sample_rate * 2.0))
            return dur, 0.02, dur - 0.02

        try:
            with io.BytesIO(audio_bytes) as f:
                data, sr = sf.read(f)

            if len(data.shape) > 1:
                data = data[:, 0]

            total_duration = len(data) / float(sr) if sr > 0 else 0.5

            # RMS windowing (20ms window, 10ms hop)
            win_size = max(1, int(sr * 0.02))
            hop_size = max(1, int(sr * 0.01))
            n_frames = max(1, (len(data) - win_size) // hop_size)

            rms = np.array([
                np.sqrt(np.mean(data[i * hop_size : i * hop_size + win_size] ** 2))
                for i in range(n_frames)
            ])

            max_rms = float(np.max(rms)) if len(rms) > 0 else 0.0
            threshold = max(0.005, max_rms * 0.08)

            active_indices = np.where(rms > threshold)[0]
            if len(active_indices) > 0:
                t_start = max(0.0, float(active_indices[0] * hop_size / sr))
                t_end = min(total_duration, float((active_indices[-1] * hop_size + win_size) / sr))
            else:
                t_start = 0.0
                t_end = total_duration

            return total_duration, t_start, t_end
        except Exception:
            dur = max(0.2, (len(audio_bytes) - 44) / (sample_rate * 2.0))
            return dur, 0.02, dur - 0.02

    def _phonemize(self, text: str, tokenizer: Optional[Any] = None) -> str:
        """Phonemizes text using Kokoro tokenizer when available."""
        if tokenizer and hasattr(tokenizer, "phonemize"):
            try:
                return tokenizer.phonemize(text)
            except Exception:
                pass

        # Try accessing Kokoro singleton if available
        try:
            from backend.services.tts_service import tts_service
            if tts_service.kokoro and tts_service.kokoro._kokoro_instance:
                k = tts_service.kokoro._kokoro_instance
                if hasattr(k, "tokenizer") and hasattr(k.tokenizer, "phonemize"):
                    return k.tokenizer.phonemize(text)
        except Exception:
            pass

        return ""

    def _map_to_visemes(self, phonemes_str: str, text: str) -> List[str]:
        """Maps IPA string or text characters to canonical Saki visemes."""
        visemes: List[str] = []

        if phonemes_str:
            i = 0
            n = len(phonemes_str)
            while i < n:
                matched = False
                # Try 2-char then 1-char IPA combinations
                for sz in [2, 1]:
                    if i + sz <= n:
                        sub = phonemes_str[i:i+sz]
                        if sub in IPA_TO_VISEME:
                            visemes.append(IPA_TO_VISEME[sub])
                            i += sz
                            matched = True
                            break
                if not matched:
                    ch = phonemes_str[i]
                    v = PHONEME_TO_VISEME_MAP.get(ch.upper(), "Rest" if ch.isspace() else "AA")
                    visemes.append(v)
                    i += 1
            return visemes

        # Fallback to orthographic text character mapping
        for ch in text.lower():
            if ch in 'aeiou':
                if ch in 'aäáà': visemes.append('AA')
                elif ch in 'eéèê': visemes.append('EE')
                elif ch in 'iíìî': visemes.append('IH')
                elif ch in 'oóòô': visemes.append('OH')
                elif ch in 'uúùû': visemes.append('OU')
            elif ch in 'fv':
                visemes.append('FV')
            elif ch in 'mbp':
                visemes.append('MBP')
            elif ch in 'l':
                visemes.append('L')
            elif ch in 'wr':
                visemes.append('WQ')
            elif ch in 'tdsznkgcjh':
                visemes.append('TH')
            elif ch in ' ,.!?':
                visemes.append('Rest')

        return visemes

    def _coalesce_frames(self, frames: List[VisemeFrame]) -> List[VisemeFrame]:
        """Merges consecutive frames of the same viseme into a single frame."""
        if not frames:
            return []

        coalesced: List[VisemeFrame] = []
        for f in frames:
            if coalesced and coalesced[-1].viseme == f.viseme:
                coalesced[-1].duration = round(coalesced[-1].duration + f.duration, 3)
            else:
                coalesced.append(f)

        return coalesced

    def _create_frame(
        self,
        viseme: str,
        start_time: float,
        duration: float,
        confidence: float,
        chunk_id: str
    ) -> VisemeFrame:
        """Constructs a VisemeFrame with authoritative blend shape mappings."""
        # Ensure viseme is in canonical list
        canonical = viseme if viseme in ALL_VISEMES else "Rest"
        weight = 0.85 if canonical != "Rest" else 0.0

        # Create multi-format target map for Godot and Blender consumers
        targets = {
            canonical: weight,
            f"Viseme_{canonical}": weight,
            f"viseme_{canonical.lower()}": weight
        }

        return VisemeFrame(
            viseme=canonical,
            start_time=round(start_time, 3),
            duration=round(duration, 3),
            confidence=round(confidence, 2),
            chunk_id=chunk_id,
            blendshape_targets=targets
        )

    def _generate_fallback_frames(
        self,
        text: str,
        audio_bytes: bytes,
        chunk_id: str
    ) -> List[VisemeFrame]:
        """Safe fallback generator producing standard rhythmic mouth motion."""
        total_duration = max(0.4, (len(audio_bytes) - 44) / 48000.0)
        words = text.split()
        num_syllables = max(2, len(words) * 2)
        step = total_duration / float(num_syllables)

        cadence = ["AA", "EE", "OH", "TH", "MBP", "Rest"]
        frames = []
        cur = 0.0
        for i in range(num_syllables):
            v = cadence[i % len(cadence)]
            frames.append(self._create_frame(v, cur, step, 0.50, chunk_id))
            cur += step

        return frames


# Global singleton aligner
phoneme_viseme_aligner = PhonemeVisemeAligner()
