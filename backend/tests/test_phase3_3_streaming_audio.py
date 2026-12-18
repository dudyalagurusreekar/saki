"""
Saki Phase 3.3 Streaming Audio Synthesis & Viseme Synchronization Test Suite
=============================================================================
Verifies sentence chunking, phoneme-to-viseme alignment, streaming TTS synthesis,
conversation event schema compliance, UnifiedTurnPipeline audio streaming,
cancellation handling, and Godot behavior speech polling.
"""

import io
import time
import json
import wave
import base64
import threading
import pytest
from unittest.mock import MagicMock, patch

from backend.services.audio.sentence_chunker import SentenceChunker, SentenceChunk
from backend.services.audio.phoneme_aligner import (
    PhonemeVisemeAligner,
    VisemeFrame,
    phoneme_viseme_aligner,
    CANONICAL_VISEMES,
    ALL_VISEMES,
    IPA_TO_VISEME
)
from backend.services.audio.streaming_synthesizer import (
    StreamingAudioSynthesizer,
    ActiveSpeechTracker,
    AudioChunkResult,
    streaming_synthesizer,
    active_speech_tracker
)
from backend.services.conversation.events import (
    ConversationEvent,
    ConversationEventType,
    make_event,
    SCHEMA_VERSION,
    LEGACY_SSE_MAP
)
from backend.services.conversation.types import (
    TurnRequest,
    TurnResult,
    chat_request_to_turn_request,
    turn_result_to_chat_response
)
from backend.models.schemas import ChatRequest
from backend.services.conversation.pipeline import UnifiedTurnPipeline, combine_wav_chunks
from backend.services.conversation.idempotency import idempotency_manager
import os


@pytest.fixture(autouse=True)
def preserve_memory_json():
    """Preserves and restores data/memory.json byte-for-byte across all Phase 3.3 tests."""
    idempotency_manager.clear()
    memory_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data", "memory.json")
    saved_bytes = None
    if os.path.exists(memory_path):
        with open(memory_path, "rb") as f:
            saved_bytes = f.read()
    yield
    idempotency_manager.clear()
    if saved_bytes is not None and os.path.exists(memory_path):
        with open(memory_path, "wb") as f:
            f.write(saved_bytes)


# =============================================================================
# 1. SENTENCE CHUNKER TESTS
# =============================================================================
class TestSentenceChunker:
    """Tests incremental token segmentation and boundary protection."""

    def test_single_sentence_chunking(self):
        chunker = SentenceChunker(min_chunk_chars=5)
        tokens = ["Hello", " world", "!"]
        emitted = []
        for t in tokens:
            emitted.extend(chunker.push(t))
        
        # When exclamation is pushed, a chunk should emit
        assert len(emitted) == 1
        assert emitted[0].text == "Hello world!"
        assert emitted[0].spoken_text == "Hello world!"
        assert emitted[0].sequence_number == 1
        assert not emitted[0].is_final

        # Flushing should produce no further chunks since buffer was consumed
        flushed = chunker.flush()
        assert len(flushed) == 0

    def test_multi_sentence_incremental_streaming(self):
        chunker = SentenceChunker(min_chunk_chars=5)
        stream = [
            "Good", " morning", " Saki.", " How", " are", " you", " today", "?",
            " I", " am", " testing", " speech", " streaming", "."
        ]
        emitted = []
        for token in stream:
            chunks = chunker.push(token)
            if chunks:
                emitted.extend(chunks)

        assert len(emitted) == 3
        assert emitted[0].text == "Good morning Saki."
        assert emitted[1].text == "How are you today?"
        assert emitted[2].text == "I am testing speech streaming."
        assert [c.sequence_number for c in emitted] == [1, 2, 3]

    def test_abbreviation_and_decimal_protection(self):
        chunker = SentenceChunker(min_chunk_chars=5)
        # Dr. and v2.5 and 3.14 should not split
        tokens = [
            "Dr.", " Watson", " updated", " to", " version", " v2.5", " with",
            " pi", " at", " 3.14", " approx.", " yesterday", "."
        ]
        emitted = []
        for t in tokens:
            emitted.extend(chunker.push(t))

        assert len(emitted) == 1
        assert "Dr. Watson" in emitted[0].text
        assert "v2.5" in emitted[0].text
        assert "3.14" in emitted[0].text

    def test_multilingual_punctuation_support(self):
        chunker = SentenceChunker(min_chunk_chars=5)
        # Hindi purna viram (।)
        text_stream = ["नमस्ते ", "सखी", "।", " आप ", "कैसी ", "हैं", "?"]
        emitted = []
        for token in text_stream:
            emitted.extend(chunker.push(token))

        assert len(emitted) == 2
        assert "नमस्ते सखी।" in emitted[0].text
        assert "आप कैसी हैं?" in emitted[1].text

    def test_clause_boundary_fallback_on_long_stream(self):
        chunker = SentenceChunker(min_chunk_chars=10, max_chunk_chars=180, clause_split_chars=60)
        # Long stream with no period, but with comma
        stream = [
            "This is a relatively long conversational sentence without any periods, ",
            "so the clause fallback splitter must segment it at the comma delimiter."
        ]
        emitted = []
        for token in stream:
            emitted.extend(chunker.push(token))

        assert len(emitted) >= 1
        assert "without any periods," in emitted[0].text

    def test_flush_remaining_tokens(self):
        chunker = SentenceChunker(min_chunk_chars=5)
        chunker.push("This text ends abruptly without ending punctuation")
        flushed = chunker.flush()
        assert len(flushed) == 1
        assert flushed[0].is_final
        assert "abruptly" in flushed[0].text


# =============================================================================
# 2. PHONEME & VISEME ALIGNER TESTS
# =============================================================================
class TestPhonemeVisemeAligner:
    """Tests phonetic transcription, acoustic boundary detection, and viseme mapping."""

    @pytest.fixture
    def dummy_wav_bytes(self):
        """Generates 0.6 seconds of 24kHz synthetic audio with 0.1s lead/trail silence."""
        sr = 24000
        total_samples = int(sr * 0.6)
        samples = [0] * total_samples
        # Add audible sine wave between 0.1s and 0.5s
        for i in range(int(sr * 0.1), int(sr * 0.5)):
            import math
            samples[i] = int(32767 * 0.5 * math.sin(2 * math.pi * 440 * i / sr))

        out_io = io.BytesIO()
        with wave.open(out_io, 'wb') as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(sr)
            w.writeframes(bytearray([s & 0xFF for s in samples for _ in (0,)]))
            # Pack as 16-bit signed
            int16_bytes = b"".join(s.to_bytes(2, byteorder='little', signed=True) for s in samples)
            out_io.seek(0)
            with wave.open(out_io, 'wb') as w2:
                w2.setnchannels(1)
                w2.setsampwidth(2)
                w2.setframerate(sr)
                w2.writeframes(int16_bytes)
        return out_io.getvalue()

    def test_canonical_viseme_vocabulary(self):
        assert set(CANONICAL_VISEMES) == {
            "AA", "EE", "IH", "OH", "OU", "FV", "MBP", "L", "WQ", "TH"
        }
        assert "Rest" in ALL_VISEMES

    def test_aligner_produces_valid_frames(self, dummy_wav_bytes):
        aligner = PhonemeVisemeAligner()
        frames = aligner.align("Hello Saki", dummy_wav_bytes, sample_rate=24000, chunk_id="chk_test1")

        assert len(frames) >= 2
        for f in frames:
            assert f.viseme in ALL_VISEMES
            assert f.duration > 0.0
            assert f.start_time >= 0.0
            assert f.confidence >= 0.5
            assert f.chunk_id == "chk_test1"
            # Blendshape targets must include Godot-compatible target keys
            assert f.viseme in f.blendshape_targets
            assert f"Viseme_{f.viseme}" in f.blendshape_targets

    def test_coalescing_prevents_duplicate_consecutive_visemes(self):
        aligner = PhonemeVisemeAligner()
        raw = [
            VisemeFrame("AA", 0.0, 0.1, 0.9),
            VisemeFrame("AA", 0.1, 0.1, 0.9),
            VisemeFrame("EE", 0.2, 0.15, 0.9)
        ]
        coalesced = aligner._coalesce_frames(raw)
        assert len(coalesced) == 2
        assert coalesced[0].viseme == "AA"
        assert coalesced[0].duration == 0.2
        assert coalesced[1].viseme == "EE"

    def test_fallback_on_empty_or_corrupt_input(self):
        aligner = PhonemeVisemeAligner()
        frames = aligner.align("", b"", sample_rate=24000)
        assert len(frames) >= 1
        assert frames[0].viseme == "Rest"


# =============================================================================
# 3. STREAMING AUDIO SYNTHESIZER TESTS
# =============================================================================
class TestStreamingAudioSynthesizer:
    """Tests chunk synthesis coordination, TTFPA tracking, and active speech tracker."""

    def test_active_speech_tracker_lifecycle(self):
        tracker = ActiveSpeechTracker()
        assert not tracker.get_status()["is_speaking"]

        dummy_chunk = AudioChunkResult(
            chunk_id="chk_001",
            sequence_number=1,
            text="Hello Saki",
            spoken_text="Hello Saki",
            audio_bytes=b"RIFFdummy",
            audio_base64="dummy",
            duration_seconds=1.5,
            viseme_frames=[
                VisemeFrame("AA", 0.0, 0.5, 0.9, "chk_001", {"Viseme_AA": 0.85}),
                VisemeFrame("EE", 0.5, 1.0, 0.9, "chk_001", {"Viseme_EE": 0.85})
            ]
        )

        tracker.start_speech("turn_123", "conv_abc", dummy_chunk)
        st = tracker.get_status()
        assert st["is_speaking"]
        assert st["turn_id"] == "turn_123"
        assert st["chunk_id"] == "chk_001"
        assert st["active_viseme"] in ["AA", "EE"]

        tracker.stop_speech("turn_123")
        assert not tracker.get_status()["is_speaking"]

    def test_synthesize_chunk_execution(self):
        chunk = SentenceChunk(
            chunk_id="chk_synth_1",
            sequence_number=1,
            text="Hello world.",
            spoken_text="Hello world.",
            is_final=False
        )

        # Execute synthesis using active Kokoro provider
        t0 = time.time()
        res = streaming_synthesizer.synthesize_chunk(
            chunk=chunk,
            voice="af_heart",
            turn_start_time=t0
        )

        assert res is not None
        assert res.chunk_id == "chk_synth_1"
        assert len(res.audio_bytes) > 1000
        assert res.duration_seconds > 0.3
        assert len(res.audio_base64) > 100
        assert len(res.viseme_frames) > 0
        assert res.ttfpa_ms > 0.0

    def test_cancellation_aborts_chunk_synthesis(self):
        cancel_evt = threading.Event()
        cancel_evt.set()

        chunk = SentenceChunk(
            chunk_id="chk_cancel_1",
            sequence_number=1,
            text="This should not be synthesized.",
            spoken_text="This should not be synthesized."
        )

        res = streaming_synthesizer.synthesize_chunk(
            chunk=chunk,
            cancel_token=cancel_evt
        )
        assert res is None


# =============================================================================
# 4. EVENT CONTRACT & SSE SCHEMA TESTS
# =============================================================================
class TestAudioEventContract:
    """Verifies Phase 3.3 events, schema versioning, and SSE wire compatibility."""

    def test_schema_version(self):
        assert SCHEMA_VERSION == "3.3.0"

    def test_event_types_present(self):
        assert ConversationEventType.ASSISTANT_AUDIO_STARTED == "assistant.audio.started"
        assert ConversationEventType.ASSISTANT_AUDIO_CHUNK == "assistant.audio.chunk"
        assert ConversationEventType.ASSISTANT_AUDIO_COMPLETED == "assistant.audio.completed"
        assert ConversationEventType.ASSISTANT_AUDIO_INTERRUPTED == "assistant.audio.interrupted"
        assert ConversationEventType.ASSISTANT_VISEME_STARTED == "assistant.viseme.started"
        assert ConversationEventType.ASSISTANT_VISEME_FRAME == "assistant.viseme.frame"
        assert ConversationEventType.ASSISTANT_VISEME_COMPLETED == "assistant.viseme.completed"

    def test_legacy_sse_mapping_fidelity(self):
        assert LEGACY_SSE_MAP[ConversationEventType.ASSISTANT_AUDIO_CHUNK] == "audio_chunk"
        assert LEGACY_SSE_MAP[ConversationEventType.ASSISTANT_VISEME_FRAME] == "viseme"
        assert LEGACY_SSE_MAP[ConversationEventType.ASSISTANT_AUDIO_INTERRUPTED] == "audio_interrupted"

    def test_audio_chunk_sse_wire_serialization(self):
        evt = make_event(
            event_type=ConversationEventType.ASSISTANT_AUDIO_CHUNK,
            conversation_id="conv_1",
            turn_id="turn_1",
            payload={
                "chunk_id": "chk_01",
                "sequence_number": 1,
                "audio_base64": "UklGRg==",
                "duration_seconds": 1.25,
                "is_final": False
            }
        )
        sse_str = evt.to_sse()
        assert sse_str.startswith("event: audio_chunk\n")
        assert "data: " in sse_str

        data_part = sse_str.split("data: ", 1)[1].rstrip("\n")
        data_json = json.loads(data_part)
        assert data_json["event_type"] == "audio_chunk"
        assert data_json["audio_base64"] == "UklGRg=="
        assert data_json["chunk_id"] == "chk_01"
        assert data_json["duration_seconds"] == 1.25

    def test_viseme_frame_sse_wire_serialization(self):
        evt = make_event(
            event_type=ConversationEventType.ASSISTANT_VISEME_FRAME,
            conversation_id="conv_1",
            turn_id="turn_1",
            payload={
                "viseme": "AA",
                "start_time": 0.12,
                "duration": 0.25,
                "blendshape_targets": {"Viseme_AA": 0.85}
            }
        )
        sse_str = evt.to_sse()
        assert sse_str.startswith("event: viseme\n")
        data_json = json.loads(sse_str.split("data: ", 1)[1].rstrip("\n"))
        assert data_json["viseme"] == "AA"
        assert data_json["duration"] == 0.25
        assert data_json["blendshape_targets"]["Viseme_AA"] == 0.85


# =============================================================================
# 5. UNIFIED TURN PIPELINE STREAMING INTEGRATION TESTS
# =============================================================================
class TestUnifiedTurnPipelineAudioStreaming:
    """Verifies that UnifiedTurnPipeline streams audio chunks and visemes in real time."""

    def test_execute_stream_emits_audio_and_viseme_events(self):
        pipeline = UnifiedTurnPipeline()
        turn_req = TurnRequest(
            user_input="Hello Saki! Please tell me one short sentence.",
            conversation_id="test-audio-stream-conv",
            enable_tts=True,
            voice_name="af_heart"
        )

        events = list(pipeline.execute_stream(turn_req))
        event_types = [e.event_type for e in events]

        # Verify foundational events
        assert ConversationEventType.TURN_STARTED in event_types
        assert ConversationEventType.ASSISTANT_THINKING in event_types
        assert ConversationEventType.ASSISTANT_BEHAVIOR in event_types
        assert ConversationEventType.ASSISTANT_TEXT_DELTA in event_types
        assert ConversationEventType.ASSISTANT_TEXT_COMPLETED in event_types

        # Verify streaming audio & viseme events
        assert ConversationEventType.ASSISTANT_AUDIO_STARTED in event_types
        assert ConversationEventType.ASSISTANT_VISEME_STARTED in event_types
        assert ConversationEventType.ASSISTANT_AUDIO_CHUNK in event_types
        assert ConversationEventType.ASSISTANT_VISEME_FRAME in event_types
        assert ConversationEventType.ASSISTANT_AUDIO_COMPLETED in event_types
        assert ConversationEventType.ASSISTANT_VISEME_COMPLETED in event_types
        assert ConversationEventType.TURN_COMPLETED in event_types

    def test_execute_sync_aggregates_audio_chunks_and_visemes(self):
        pipeline = UnifiedTurnPipeline()
        turn_req = TurnRequest(
            user_input="Hello Saki, confirm sync audio aggregation.",
            conversation_id="test-sync-audio-conv",
            enable_tts=True,
            voice_name="af_heart"
        )

        res: TurnResult = pipeline.execute_sync(turn_req)
        assert res.success
        assert res.has_audio
        assert res.audio_base64 is not None
        assert res.audio_duration_sec > 0.0
        assert len(res.audio_chunks) > 0
        assert len(res.viseme_frames) > 0
        assert res.ttfpa_ms > 0.0

        # Convert to ChatResponse and verify schema compatibility
        chat_resp = turn_result_to_chat_response(res)
        assert chat_resp.has_audio
        assert chat_resp.audio_base64 is not None
        assert chat_resp.audio_chunks is not None
        assert chat_resp.visemes is not None
        assert chat_resp.ttfpa_ms is not None

    def test_pipeline_cancellation_interruption(self):
        pipeline = UnifiedTurnPipeline()
        cancel_evt = threading.Event()
        cancel_evt.set()  # Cancel immediately

        turn_req = TurnRequest(
            user_input="This should be cancelled before or during execution.",
            conversation_id="test-cancel-conv",
            enable_tts=True,
            cancellation_token=cancel_evt
        )

        events = list(pipeline.execute_stream(turn_req))
        event_types = [e.event_type for e in events]

        assert ConversationEventType.TURN_INTERRUPTED in event_types


# =============================================================================
# 6. GODOT BEHAVIOR & SPEECH POLLING TESTS
# =============================================================================
class TestGodotBehaviorSpeechPolling:
    """Verifies that Godot can poll behavior and speech status."""

    def test_behavior_current_includes_speech_status(self):
        from backend.services.behavior_planner import behavior_planner
        status = behavior_planner.get_current_status()
        assert hasattr(status, "speech_status")
        assert hasattr(status, "state")
        assert status.state in ["IDLE", "SPEAKING", "THINKING", "LISTENING", "TRANSITIONING"]

    def test_behavior_speech_endpoint(self):
        from backend.routes.behavior import get_current_speech_status
        sp_status = get_current_speech_status()
        assert "is_speaking" in sp_status
        assert "active_viseme" in sp_status
        assert "blendshape_targets" in sp_status
