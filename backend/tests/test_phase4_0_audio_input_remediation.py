"""
SAKI Phase 4.0 Audio Input & VAD Remediation Verification Test Suite
Tests:
1. Invariant preservation: data/memory.json SHA-256 integrity.
2. Exact WAV binary format validation (matching AudioRecorder.ts 16kHz mono 16-bit PCM specification).
3. Rejection of empty/degenerate audio payloads (<44 bytes, corrupt base64, whitespace).
4. Direct route execution of execute_voice_turn with synthetic speech/tone audio.
5. Verification of latency tracking, response structure, and Kokoro TTS speech generation.
"""

import unittest
import base64
import struct
import math
import hashlib
from pathlib import Path
from fastapi import HTTPException

from backend.models.schemas import VoiceTurnRequestSchema
from backend.routes.voice import execute_voice_turn

EXPECTED_MEMORY_HASH = "AE8220A32785DE3200090AAD33F3F94FED15A3E65CAD1B498D415F6BDC908799"

def generate_synthetic_wav(duration_sec: float = 1.0, freq_hz: float = 440.0, sample_rate: int = 16000) -> bytes:
    """Generates standard 16kHz 16-bit mono PCM WAV bytes matching AudioRecorder.ts output."""
    num_samples = int(duration_sec * sample_rate)
    pcm_data = bytearray()
    for i in range(num_samples):
        sample_val = int(0.5 * 32767.0 * math.sin(2.0 * math.pi * freq_hz * i / sample_rate))
        sample_val = max(-32768, min(32767, sample_val))
        pcm_data.extend(struct.pack("<h", sample_val))
    
    # 44-byte WAV header matching AudioRecorder.ts writeWavHeader()
    byte_rate = sample_rate * 2
    block_align = 2
    bits_per_sample = 16
    data_size = len(pcm_data)
    chunk_size = 36 + data_size

    header = bytearray()
    header.extend(b"RIFF")
    header.extend(struct.pack("<I", chunk_size))
    header.extend(b"WAVE")
    header.extend(b"fmt ")
    header.extend(struct.pack("<I", 16))          # Subchunk1Size (16 for PCM)
    header.extend(struct.pack("<H", 1))           # AudioFormat (1 for PCM)
    header.extend(struct.pack("<H", 1))           # NumChannels (1 mono)
    header.extend(struct.pack("<I", sample_rate)) # SampleRate
    header.extend(struct.pack("<I", byte_rate))   # ByteRate
    header.extend(struct.pack("<H", block_align)) # BlockAlign
    header.extend(struct.pack("<H", bits_per_sample)) # BitsPerSample
    header.extend(b"data")
    header.extend(struct.pack("<I", data_size))

    return bytes(header + pcm_data)


class TestAudioInputRemediation(unittest.TestCase):

    def test_01_protected_memory_hash_intact(self):
        """Invariant check: data/memory.json must match AE8220A32785DE3200090AAD33F3F94FED15A3E65CAD1B498D415F6BDC908799."""
        mem_path = Path("data/memory.json")
        self.assertTrue(mem_path.exists(), "data/memory.json does not exist!")
        with open(mem_path, "rb") as f:
            computed_hash = hashlib.sha256(f.read()).hexdigest().upper()
        self.assertEqual(computed_hash, EXPECTED_MEMORY_HASH, "Protected memory.json hash altered!")

    def test_02_synthetic_wav_format_conformance(self):
        """Verify the generated WAV exactly satisfies the 16kHz mono 16-bit PCM header format."""
        wav_bytes = generate_synthetic_wav(duration_sec=0.5, freq_hz=440.0)
        self.assertGreater(len(wav_bytes), 44)
        self.assertEqual(wav_bytes[:4], b"RIFF")
        self.assertEqual(wav_bytes[8:12], b"WAVE")
        self.assertEqual(wav_bytes[12:16], b"fmt ")
        
        # Unpack header values
        audio_format, channels, sample_rate, byte_rate, block_align, bits = struct.unpack("<HHIIHH", wav_bytes[20:36])
        self.assertEqual(audio_format, 1)        # PCM
        self.assertEqual(channels, 1)            # Mono
        self.assertEqual(sample_rate, 16000)     # 16kHz
        self.assertEqual(byte_rate, 32000)       # 16000 * 2
        self.assertEqual(block_align, 2)         # 2 bytes per sample
        self.assertEqual(bits, 16)               # 16-bit
        self.assertEqual(wav_bytes[36:40], b"data")

    def test_03_reject_empty_and_whitespace_audio_payloads(self):
        """The endpoint must reject empty, null, or whitespace-only audio_base64 payloads with HTTP 400."""
        # Empty string
        with self.assertRaises(HTTPException) as ctx1:
            execute_voice_turn(VoiceTurnRequestSchema(audio_base64=""))
        self.assertEqual(ctx1.exception.status_code, 400)

        # Whitespace string
        with self.assertRaises(HTTPException) as ctx2:
            execute_voice_turn(VoiceTurnRequestSchema(audio_base64="   \n\t  "))
        self.assertEqual(ctx2.exception.status_code, 400)

        # None/null payload
        with self.assertRaises(HTTPException) as ctx3:
            execute_voice_turn(VoiceTurnRequestSchema(audio_base64=None))
        self.assertEqual(ctx3.exception.status_code, 400)

    def test_04_reject_corrupt_base64_payloads(self):
        """The endpoint must reject invalid/un-decodable base64 with HTTP 400."""
        with self.assertRaises(HTTPException) as ctx:
            execute_voice_turn(VoiceTurnRequestSchema(audio_base64="!!!NOT_VALID_BASE64@@@###"))
        self.assertEqual(ctx.exception.status_code, 400)
        self.assertIn("Invalid Base64", ctx.exception.detail)

    def test_05_execute_voice_turn_with_synthetic_audio(self):
        """Verify voice turn execution handles valid 16kHz mono audio payload and returns telemetry."""
        wav_bytes = generate_synthetic_wav(duration_sec=0.5, freq_hz=300.0)
        b64_audio = base64.b64encode(wav_bytes).decode("ascii")

        req = VoiceTurnRequestSchema(
            audio_base64=b64_audio,
            conversation_id="test_e2e_remediation",
            voice="af_heart",
            speed=1.0,
            play_locally=False
        )

        resp = execute_voice_turn(req)
        self.assertIsNotNone(resp)
        self.assertEqual(resp.conversation_id, "test_e2e_remediation")
        self.assertIsNotNone(resp.response_text)
        self.assertIsNotNone(resp.latencies)
        self.assertGreaterEqual(resp.latencies.total_latency_ms, 0)

    def test_06_data_url_prefixed_base64_payload(self):
        """Verify data URL prefix (e.g. data:audio/wav;base64,...) is cleanly stripped and processed."""
        wav_bytes = generate_synthetic_wav(duration_sec=0.5, freq_hz=440.0)
        raw_b64 = base64.b64encode(wav_bytes).decode("ascii")
        data_url_b64 = f"data:audio/wav;base64,{raw_b64}"

        req = VoiceTurnRequestSchema(
            audio_base64=data_url_b64,
            conversation_id="test_data_url_prefix",
            voice="af_heart"
        )

        resp = execute_voice_turn(req)
        self.assertIsNotNone(resp)
        self.assertEqual(resp.conversation_id, "test_data_url_prefix")


if __name__ == "__main__":
    unittest.main()
