# SAKI — Voice, Avatar & Interruption Integration Report (Phase 5)

## End-to-End Turn Pipeline Architecture
```
Browser UI / Mic -> VAD (models/vad/silero_vad.onnx) -> Local ASR (faster-whisper-base int8 offline)
  -> Language Detection & Native Routing (gemma3:4b for TE/KN/mixed, SakiModelOrchestrator for EN)
  -> Local Memory Retrieval (SQLite WAL+FTS5 / data/memory.json) + Prompt Planning
  -> Ollama Streaming (127.0.0.1:11434, NO Gemini fallback)
  -> SentenceChunker -> Language-Aware Local TTS (Kokoro EN / MIT Piper Indic ONNX TE & KN)
  -> PhonemeVisemeAligner -> SSE audio_chunk + viseme events (single turn_id) + Avatar WebSocket
  -> Browser <audio> / AudioContext Playback -> Synchronized Lip-Sync + Chair SEATED_SPEAKING
  -> Barge-In (/api/voice/stop + cancellation_token) -> SEATED_IDLE / Ready Recovery
```

## Key Fixes Verified
1. **Language-Aware Streaming Chunk Synthesis ([streaming_synthesizer.py](file:///c:/Users/gurus/work/saki/backend/services/audio/streaming_synthesizer.py))**: Routed Telugu/Kannada/mixed chunks through `tts_service.synthesize_response(...)` instead of hardcoding Kokoro English.
2. **Balanced Viseme Completion ([pipeline.py](file:///c:/Users/gurus/work/saki/backend/services/conversation/pipeline.py))**: Emits `ASSISTANT_VISEME_COMPLETED` cleanly across both multi-chunk streaming and single-chunk fallback completion.
3. **Single `turn_id` Correlation**: Confirmed across live EN, TE, KN, and code-mixed SSE streams (`turn_13c8d0f69782`, `turn_1a64920d8140`, `turn_e2db36e622f5`, `turn_4fa38054152a`) in `scratch/test_offline_e2e_acceptance.py` (`task-30014`).
4. **Live Browser Audio Playback & Chair Stability**:
   - Decoded and played real WAV responses in headless Edge `<audio>` + `AudioContext` (`playStarted: true`, advancing `elCurrent` and `ctxTime`) across English (`0.768 s`), Telugu (`2.566 s`), Kannada (`2.705 s`), and Tenglish (`3.587 s`).
   - Verified `/api/voice/stop` barge-in endpoint (`HTTP 200`) and zero lower-body drift / clean sit-stand transitions in [SAKI_BROWSER_VISUAL_ACCEPTANCE_REPORT.md](file:///c:/Users/gurus/work/saki/SAKI_BROWSER_VISUAL_ACCEPTANCE_REPORT.md).
