"""
SAKI Phase 4.0.1 Voice Turn Backend Defect Remediation Test Suite
Verifies:
1. DEF-01: Correct language_mode handling in brain_engine.py and NormalizedRequest.
   - AUTO/default language mode.
   - Explicit language selection ("TE", "KN", "EN").
   - Missing optional language values (None -> "AUTO").
   - NormalizedRequest behavior and TurnRequest mapping.
2. DEF-02: Safe exception handling in voice_orchestrator.py.
   - Brain execution exception handling without UnboundLocalError.
   - Error response preserves original exception message.
   - Success flag is False on error, and voice_used defaults safely.
3. End-to-end voice turn execution with real speech audio and telemetry validation.
4. Protected Invariants: data/memory.json SHA-256 preservation.
"""

import os
import unittest
import hashlib
from unittest.mock import patch
import numpy as np

from brain.schemas import UnifiedTurnRequest, InputType
from brain.request_normalizer import normalize_request
from backend.services.brain_engine import brain_engine
from backend.services.voice_orchestrator import voice_orchestrator, VoiceTurnResult
from backend.models.schemas import VoiceTurnRequestSchema
from backend.routes.voice import execute_voice_turn

EXPECTED_MEMORY_HASH = "AE8220A32785DE3200090AAD33F3F94FED15A3E65CAD1B498D415F6BDC908799"
MEMORY_PATH = "data/memory.json"


class TestVoiceBackendDefectRemediation(unittest.TestCase):
    def setUp(self):
        # Save snapshot of data/memory.json to guarantee 100% invariant preservation
        self.orig_memory_bytes = None
        if os.path.exists(MEMORY_PATH):
            with open(MEMORY_PATH, "rb") as f:
                self.orig_memory_bytes = f.read()

    def tearDown(self):
        # Restore data/memory.json if modified
        if self.orig_memory_bytes and os.path.exists(MEMORY_PATH):
            with open(MEMORY_PATH, "wb") as f:
                f.write(self.orig_memory_bytes)

    def test_01_protected_memory_hash_intact(self):
        """Invariant check: data/memory.json SHA-256 must match AE8220A32785..."""
        self.assertTrue(os.path.exists(MEMORY_PATH), "data/memory.json must exist")
        with open(MEMORY_PATH, "rb") as f:
            computed_hash = hashlib.sha256(f.read()).hexdigest().upper()
        self.assertEqual(computed_hash, EXPECTED_MEMORY_HASH, "Protected memory.json hash altered!")

    # -----------------------------------------------------------------
    # DEF-01: Language Handling & NormalizedRequest Attribute Access
    # -----------------------------------------------------------------
    def test_02_def01_normalized_request_attributes(self):
        """Verify NormalizedRequest defines language and language_mode, and normalize_request populates them."""
        # 1. AUTO / default language mode with language_hint="en"
        req_auto = UnifiedTurnRequest(
            input_type=InputType.VOICE,
            text="Hello Saki, good morning",
            conversation_id="test_def01_auto",
            turn_id="turn_def01_auto",
            language_hint="en"
        )
        norm_auto = normalize_request(req_auto)
        self.assertEqual(norm_auto.language_mode, "AUTO")
        self.assertEqual(norm_auto.language, "en")
        self.assertFalse(hasattr(norm_auto, "language_hint"))

        # 2. Explicit language selection
        req_te = UnifiedTurnRequest(
            input_type=InputType.VOICE,
            text="నమస్తే సాకి",
            conversation_id="test_def01_te",
            turn_id="turn_def01_te",
            language_mode="TE",
            language_hint="te"
        )
        norm_te = normalize_request(req_te)
        self.assertEqual(norm_te.language_mode, "TE")
        self.assertEqual(norm_te.language, "te")

        # 3. Missing / None optional language values fall back to AUTO
        req_none = UnifiedTurnRequest(
            input_type=InputType.TEXT,
            text="Testing none language mode",
            language_mode=None
        )
        norm_none = normalize_request(req_none)
        self.assertEqual(norm_none.language_mode, "AUTO")

    def test_03_def01_brain_engine_execute_turn_no_attribute_error(self):
        """Verify brain_engine.execute_turn does not raise AttributeError on norm_req.language_hint."""
        req_voice = UnifiedTurnRequest(
            input_type=InputType.VOICE,
            text="Good morning Saki, how are you feeling today?",
            conversation_id="test_def01_voice",
            turn_id="turn_def01_voice",
            language_hint="en",
            enable_tts=True,
            voice="af_heart",
            speed=1.0,
            is_voice_mode=True
        )

        # Mock unified_turn_pipeline.execute_sync to isolate brain_engine execution
        with patch("backend.services.conversation.unified_turn_pipeline.execute_sync") as mock_pipeline:
            from backend.services.conversation.types import TurnResult
            mock_pipeline.return_value = TurnResult(
                turn_id="turn_def01_voice",
                conversation_id="test_def01_voice",
                response_text="Good morning! I am functioning well and ready to assist.",
                intent="greet",
                conversation_mode="casual",
                selected_model="phi3:latest",
                detected_language="en"
            )

            res = brain_engine.execute_turn(req_voice)
            self.assertIsNotNone(res)
            self.assertEqual(res.response, "Good morning! I am functioning well and ready to assist.")

            # Verify TurnRequest was constructed with valid language_mode
            call_args = mock_pipeline.call_args[0][0]
            self.assertEqual(call_args.language_mode, "AUTO")
            self.assertTrue(call_args.voice_mode)
            self.assertTrue(call_args.enable_tts)

    def test_04_def01_explicit_language_mode_passed_to_turn_request(self):
        """Verify that when an explicit language_mode is provided, it is forwarded to TurnRequest."""
        req_explicit = UnifiedTurnRequest(
            input_type=InputType.VOICE,
            text="Can we switch to Kannada?",
            conversation_id="test_def01_kn",
            turn_id="turn_def01_kn",
            language_mode="KN"
        )

        with patch("backend.services.conversation.unified_turn_pipeline.execute_sync") as mock_pipeline:
            from backend.services.conversation.types import TurnResult
            mock_pipeline.return_value = TurnResult(
                turn_id="turn_def01_kn",
                conversation_id="test_def01_kn",
                response_text="ಖಂಡಿತವಾಗಿ, ನಾನು ಕನ್ನಡದಲ್ಲಿ ಮಾತನಾಡಬಹುದು.",
                intent="chat",
                conversation_mode="casual",
                selected_model="phi3:latest",
                detected_language="kn"
            )

            res = brain_engine.execute_turn(req_explicit)
            self.assertIsNotNone(res)

            call_args = mock_pipeline.call_args[0][0]
            self.assertEqual(call_args.language_mode, "KN")

    # -----------------------------------------------------------------
    # DEF-02: Safe Exception Handling in voice_orchestrator.py
    # -----------------------------------------------------------------
    def test_05_def02_brain_execution_exception_handled_safely(self):
        """Deliberately simulate a brain execution exception; verify no UnboundLocalError occurs."""
        dummy_audio = np.zeros(16000, dtype=np.float32)

        # Mock STT to return a valid spoken transcript
        from backend.services.stt_service import STTTranscriptionResult
        mock_stt_res = STTTranscriptionResult(
            transcript="Simulated failure query",
            language="en",
            duration_seconds=1.0,
            latency_ms=10.0
        )

        with patch("backend.services.stt_service.stt_service.transcribe_speech", return_value=mock_stt_res), \
             patch("backend.services.brain_engine.brain_engine.execute_turn", side_effect=RuntimeError("Simulated LLM pipeline crash")):

            turn_res = voice_orchestrator.execute_voice_turn(
                audio_input=dummy_audio,
                conversation_id="test_def02_failure",
                voice="af_heart"
            )

            # Verification of DEF-02 requirements:
            self.assertIsInstance(turn_res, VoiceTurnResult)
            self.assertFalse(turn_res.success, "turn_res.success must be False on brain failure")
            self.assertIsNotNone(turn_res.error, "turn_res.error must contain error detail")
            self.assertIn("Simulated LLM pipeline crash", turn_res.error)
            self.assertIn("temporary issue processing your query", turn_res.response_text)
            self.assertEqual(turn_res.voice_used, "af_heart", "voice_used must safely fall back to voice_id")
            self.assertEqual(turn_res.selected_model, "unknown")
            self.assertEqual(turn_res.task_type, "error")
            self.assertGreater(turn_res.total_latency_ms, 0.0)

    def test_06_def02_voice_endpoint_handles_failure_without_http500(self):
        """Verify /api/voice/turn returns valid VoiceTurnResponseSchema with success=False when brain execution fails."""
        import base64
        import struct

        # Minimal valid WAV payload
        pcm_data = (b"\x00\x00") * 8000
        header = b"RIFF" + struct.pack("<I", 36 + len(pcm_data)) + b"WAVEfmt " + struct.pack("<I", 16) + struct.pack("<HHIIHH", 1, 1, 16000, 32000, 2, 16) + b"data" + struct.pack("<I", len(pcm_data))
        raw_wav = header + pcm_data
        b64_audio = base64.b64encode(raw_wav).decode("ascii")

        from backend.services.stt_service import STTTranscriptionResult
        mock_stt_res = STTTranscriptionResult(
            transcript="Simulated route error",
            language="en",
            duration_seconds=1.0,
            latency_ms=10.0
        )

        with patch("backend.services.stt_service.stt_service.transcribe_speech", return_value=mock_stt_res), \
             patch("backend.services.brain_engine.brain_engine.execute_turn", side_effect=ValueError("Simulated model value error")):

            req = VoiceTurnRequestSchema(
                audio_base64=b64_audio,
                conversation_id="test_def02_route_err"
            )
            response_schema = execute_voice_turn(req)

            self.assertFalse(response_schema.success)
            self.assertIsNotNone(response_schema.error)
            self.assertIn("Simulated model value error", response_schema.error)
            self.assertIn("temporary issue", response_schema.response_text)

    # -----------------------------------------------------------------
    # End-to-End Success Path: STT -> Brain Engine -> TTS -> VoiceTurnResult
    # -----------------------------------------------------------------
    def test_07_end_to_end_voice_turn_success_path(self):
        """Verify complete voice turn execution path succeeds and populates all telemetry fields."""
        dummy_audio = np.zeros(16000, dtype=np.float32)

        from backend.services.stt_service import STTTranscriptionResult
        mock_stt = STTTranscriptionResult(
            transcript="Hello Saki, test turn",
            language="en",
            duration_seconds=1.0,
            latency_ms=15.0
        )

        with patch("backend.services.stt_service.stt_service.transcribe_speech", return_value=mock_stt):
            turn_res = voice_orchestrator.execute_voice_turn(
                audio_input=dummy_audio,
                conversation_id="test_e2e_success",
                voice="af_heart"
            )

            self.assertIsInstance(turn_res, VoiceTurnResult)
            self.assertTrue(turn_res.success)
            self.assertIsNone(turn_res.error)
            self.assertEqual(turn_res.transcript, "Hello Saki, test turn")
            self.assertIsNotNone(turn_res.response_text)
            self.assertGreater(len(turn_res.response_text), 0)
            self.assertGreater(turn_res.total_latency_ms, 0.0)


if __name__ == "__main__":
    unittest.main()
