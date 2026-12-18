"""
Saki Audio Services Package (Phase 3.3)
=======================================
Provides sentence chunking, Kokoro neural speech synthesis, phoneme-to-viseme
alignment, and real-time audio streaming synchronization for Saki companion avatars.
"""

from backend.services.audio.sentence_chunker import SentenceChunk, SentenceChunker
from backend.services.audio.phoneme_aligner import (
    VisemeFrame,
    PhonemeVisemeAligner,
    phoneme_viseme_aligner,
    CANONICAL_VISEMES,
    ALL_VISEMES
)
from backend.services.audio.streaming_synthesizer import (
    AudioChunkResult,
    StreamingAudioSynthesizer,
    ActiveSpeechTracker,
    streaming_synthesizer,
    active_speech_tracker
)
from backend.services.audio.trajectory_generator import (
    TrajectorySample,
    VisemeTrajectory,
    VisemeTrajectoryGenerator,
    viseme_trajectory_generator
)

__all__ = [
    "SentenceChunk",
    "SentenceChunker",
    "VisemeFrame",
    "PhonemeVisemeAligner",
    "phoneme_viseme_aligner",
    "CANONICAL_VISEMES",
    "ALL_VISEMES",
    "AudioChunkResult",
    "StreamingAudioSynthesizer",
    "ActiveSpeechTracker",
    "streaming_synthesizer",
    "active_speech_tracker",
    "TrajectorySample",
    "VisemeTrajectory",
    "VisemeTrajectoryGenerator",
    "viseme_trajectory_generator"
]
