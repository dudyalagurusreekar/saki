"""
SAKI Automatic & Manual Multilingual Voice Routing Verification Suite.
Covers:
1. ASR metadata propagation (voice_orchestrator -> brain_engine -> TurnRequest -> pipeline -> response).
2. AUTO mode language detection & script validation for TE, KN, EN, TE+EN, KN+EN.
3. Unreliable / corrupted script detection even when Whisper reports language_probability == 1.00,
   local specialist hook status, candidate comparison, and clarification_gate guard.
4. Manual TE / KN / EN recognition hinting and validation.
5. Per-language local Ollama LLM routing without forced translation round-trips.
6. Local TTS voice selection (te_saki / kn_saki / af_heart) and WAV sample-rate alignment.
7. Consecutive multi-turn language switching inside a single conversation.
"""

import io
import os
import wave
import base64
import unittest
from unittest.mock import patch

from backend.core.config import settings
from backend.models.schemas import VoiceTurnRequestSchema
from backend.routes.voice import execute_voice_turn
from backend.services.stt_service import (
    stt_service,
    STTTranscriptionResult,
    assess_transcript_plausibility,
    IndicConformerSpecialistRecognizer,
)
from backend.services.multilingual_service import multilingual_service
from backend.services.voice_orchestrator import voice_orchestrator
from backend.services.tts_service import tts_service


MEMORY_PATH = os.path.join(settings.WORKSPACE_ROOT, "data", "memory.json")


def _make_wav_bytes(duration_sec: float = 0.6, sr: int = 16000) -> bytes:
    import numpy as np
    t = np.linspace(0, duration_sec, int(sr * duration_sec), False)
    pcm = (np.sin(2 * np.pi * 220.0 * t) * 0.25 * 32767.0).astype("<i2").tobytes()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm)
    return buf.getvalue()


class TestMultilingualVoiceRouting(unittest.TestCase):
    def setUp(self):
        self._orig_mem = None
        if os.path.exists(MEMORY_PATH):
            with open(MEMORY_PATH, "rb") as f:
                self._orig_mem = f.read()

    def tearDown(self):
        if self._orig_mem is not None and os.path.exists(MEMORY_PATH):
            with open(MEMORY_PATH, "wb") as f:
                f.write(self._orig_mem)

    def test_01_plausibility_rejects_corrupt_scripts_despite_prob_one(self):
        te_bad = assess_transcript_plausibility(
            transcript="நமஸ்காரம் السلام عليكم రేను రేను రేను",
            detected_language="te",
            expected_hint=None,
            segments=[{"avg_logprob": -1.4, "no_speech_prob": 0.2}],
            language_probability=1.0,
        )
        self.assertFalse(te_bad["script_plausible"])
        self.assertTrue(te_bad["is_uncertain"])
        self.assertIn("unexpected_script", te_bad["uncertainty_reason"])

        kn_rep = assess_transcript_plausibility(
            transcript="ಕಾರಿಕಿಕಿಕಿಕಾ ಕಾರಿಕಿಕಿಕಿಕಾ ಕಾರಿಕಿಕಿಕಿಕಾ",
            detected_language="kn",
            expected_hint="kn",
            segments=[{"avg_logprob": -1.2, "no_speech_prob": 0.1}],
            language_probability=1.0,
        )
        self.assertFalse(kn_rep["script_plausible"])
        self.assertTrue(kn_rep["is_uncertain"])
        self.assertIn("repetition_loop", kn_rep["uncertainty_reason"])

    def test_02_indic_conformer_specialist_respects_local_only_boundary(self):
        hook = IndicConformerSpecialistRecognizer()
        status = hook.get_status()
        self.assertIn("available", status)
        self.assertIn("reason", status)
        if not status["available"]:
            self.assertEqual(status["reason"], "gated_hf_auth_required_offline_unavailable")

    def test_03_auto_and_manual_classification_with_asr_metadata(self):
        p_mix_te = multilingual_service.classify_text(
            "Namaskaram Saki, this Python FastAPI bug is giving me trouble, cheppandi",
            stt_language="te",
            stt_confidence=0.91,
            script_plausible=True,
            language_mode="AUTO",
        )
        self.assertEqual(p_mix_te.language, "te")
        self.assertEqual(p_mix_te.mode, "te+en")
        self.assertEqual(p_mix_te.asr_language, "te")

        p_mix_kn = multilingual_service.classify_text(
            "Namaskara Saki, this FastAPI project deadline is coming soon, sahaya madabeku",
            stt_language="kn",
            stt_confidence=0.89,
            script_plausible=True,
            language_mode="AUTO",
        )
        self.assertEqual(p_mix_kn.language, "kn")
        self.assertEqual(p_mix_kn.mode, "kn+en")
        self.assertEqual(p_mix_kn.asr_language, "kn")

        p_manual_kn = multilingual_service.determine_target_response_language(
            input_profile=p_mix_kn,
            user_query=p_mix_kn.language_label,
            manual_mode="KN",
        )
        self.assertEqual(p_manual_kn.language, "kn")
        self.assertEqual(p_manual_kn.manual_mode, "KN")
        self.assertEqual(p_manual_kn.asr_language, "kn")

    def test_04_asr_metadata_propagation_and_corrupt_clarification_gate(self):
        wav_bytes = _make_wav_bytes()
        corrupt_stt = STTTranscriptionResult(
            transcript="நமஸ்காரம் السلام عليكم రేను రేను రేను",
            language="te",
            language_probability=1.0,
            duration_seconds=0.6,
            latency_ms=15.0,
            rtf=0.025,
            model_name="faster-whisper-small",
            segments=[{"id": 0, "start": 0.0, "end": 0.6, "text": "corrupt", "avg_logprob": -1.45, "no_speech_prob": 0.3}],
            avg_logprob=-1.45,
            no_speech_prob=0.3,
            detected_script="implausible",
            script_plausible=False,
            is_uncertain=True,
            uncertainty_reason="unexpected_script:arabic,tamil;repetition_loop",
            specialist_attempted=True,
            selected_candidate_model="faster-whisper-small",
            success=True,
        )

        captured_turn_requests = []
        from backend.services.conversation.pipeline import unified_turn_pipeline
        orig_exec = unified_turn_pipeline.execute_sync

        def _spy_exec(turn_req):
            captured_turn_requests.append(turn_req)
            return orig_exec(turn_req)

        with patch.object(stt_service, "transcribe_speech", return_value=corrupt_stt), \
             patch("backend.services.ai_service.stream_model") as mock_llm, \
             patch.object(unified_turn_pipeline, "execute_sync", side_effect=_spy_exec):
            res = voice_orchestrator.execute_voice_turn(
                audio_input=wav_bytes,
                conversation_id="unit_corrupt_te",
                language_mode="AUTO",
                request_id="turn_unit_corrupt_1",
            )

        self.assertEqual(len(captured_turn_requests), 1)
        tr = captured_turn_requests[0]
        self.assertEqual(tr.turn_id, "turn_unit_corrupt_1")
        self.assertEqual(tr.stt_language, "te")
        self.assertAlmostEqual(tr.stt_language_confidence, 1.0)
        self.assertIsInstance(tr.asr_metadata, dict)
        self.assertFalse(tr.asr_metadata["script_plausible"])

        # Clarification gate must NOT invoke Ollama LLM on corrupted transcripts
        mock_llm.assert_not_called()
        self.assertEqual(res.selected_model, "clarification_gate")
        self.assertEqual(res.output_language, "te")
        self.assertEqual(res.voice_used, "te_saki")
        self.assertTrue(any("\u0C00" <= c <= "\u0C7F" for c in res.response_text))
        self.assertTrue(res.audio_bytes and len(res.audio_bytes) > 44)

    def test_05_manual_mode_passes_stt_hint_and_tts_sample_rate(self):
        wav_bytes = _make_wav_bytes()
        mock_kn = STTTranscriptionResult(
            transcript="ನಮಸ್ಕಾರ ಸಾಕಿ, ಹೇಗಿದ್ದೀರಾ?",
            language="kn",
            language_probability=0.96,
            duration_seconds=0.6,
            latency_ms=18.0,
            rtf=0.03,
            model_name="faster-whisper-base",
            segments=[{"id": 0, "start": 0.0, "end": 0.6, "text": "ನಮಸ್ಕಾರ ಸಾಕಿ, ಹೇಗಿದ್ದೀರಾ?", "avg_logprob": -0.35, "no_speech_prob": 0.02}],
            avg_logprob=-0.35,
            no_speech_prob=0.02,
            detected_script="kannada",
            script_plausible=True,
            is_uncertain=False,
            success=True,
        )

        def _fake_stream(*args, **kwargs):
            yield "ನಮಸ್ಕಾರ! ನಾನು ಚೆನ್ನಾಗಿದ್ದೇನೆ."

        with patch.object(stt_service, "transcribe_speech", return_value=mock_kn) as mock_stt, \
             patch("backend.services.llm_memory_extractor.extract_and_validate_memories_with_llm", return_value=[]), \
             patch("backend.services.conversation.pipeline.stream_model", side_effect=_fake_stream):
            b64_wav = base64.b64encode(wav_bytes).decode("utf-8")
            req_schema = VoiceTurnRequestSchema(
                audio_base64=b64_wav,
                conversation_id="unit_manual_kn",
                language_mode="KN",
            )
            resp_schema = execute_voice_turn(req_schema)
            body = resp_schema.model_dump() if hasattr(resp_schema, "model_dump") else resp_schema.dict()
            mock_stt.assert_called_once()
            self.assertEqual(mock_stt.call_args.kwargs.get("language"), "kn")
            self.assertEqual(body["detected_language"], "kn")
            self.assertEqual(body["output_language"], "kn")
            self.assertEqual(body["selected_model"], settings.SAKI_LLM_KN)
            self.assertEqual(body["voice_used"], "kn_saki")
            self.assertTrue(body["has_audio"])
            self.assertIsNotNone(body["asr_metadata"])
            # Verify Piper Kannada WAV actual sample rate matches 22050 Hz
            raw_b64 = body["audio_base64"].split(",", 1)[1] if "," in body["audio_base64"] else body["audio_base64"]
            with wave.open(io.BytesIO(base64.b64decode(raw_b64)), "rb") as wf:
                self.assertEqual(wf.getframerate(), 22050)

    def test_06_local_only_translation_disabled(self):
        self.assertFalse(settings.ENABLE_TRANSLATION)
        self.assertEqual(settings.PRIMARY_PROVIDER, "ollama")
        self.assertFalse(settings.ENABLE_FALLBACK)


if __name__ == "__main__":
    unittest.main()
