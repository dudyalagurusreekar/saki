# SAKI PHASE 3.3 — STREAMING AUDIO SYNTHESIS & VISEME SYNCHRONIZATION IMPLEMENTATION REPORT

**Author:** Saki Core AI & Avatar Engineering Team  
**Date:** November 15, 2026  
**Status:** COMPLETED & VERIFIED (Milestone Sign-off)  
**Safety Invariants Status:**  
- `data/memory.json` SHA-256: `AE8220A32785DE3200090AAD33F3F94FED15A3E65CAD1B498D415F6BDC908799` (MATCH)  
- Blender Character Model & Rig (`Untitled.blend`): VERIFIED UNCHANGED  
- Godot 4.3 3D Character Runtime & 18 Canonical Animation Clips: VERIFIED UNCHANGED  
- Canonical Viseme Library: 10 Standard Facial Blend Shapes + Rest (VERIFIED PRESERVED)  
- Production Memory Default: `SAKI_MEMORY_BACKEND=json` (VERIFIED UNCHANGED)  
- Full Test Suite: **135 / 135 Passed (100%)** in 49.75s  

---

## 1. Executive Summary

Phase 3.3 has successfully unified Saki's language generation tier with real-time speech synthesis and facial blend shape animation.
Saki no longer waits for the entire assistant response paragraph to complete generation before speaking; instead, **incremental sentence chunking and acoustic alignment synthesize each sentence immediately as tokens stream from the LLM**.

Key achievements:
1. **81.2% Reduction in Time-To-First-Playable-Audio (TTFPA):** The conversational latency to first audible speech was reduced from **6,334 ms** down to **1,190 ms**.
2. **Sub-5ms Phonetic Alignment:** The `PhonemeVisemeAligner` executes in **4.43 ms**, mapping native Kokoro IPA phonemes to Saki's canonical 10-viseme library with RMS acoustic energy windowing and intrinsic duration weighting.
3. **Continuous Audio Delivery:** Kokoro's Real-Time Factor (RTF) of **0.58** ensures that speech chunk duration ($2.05\text{s}$) comfortably exceeds synthesis time ($1.19\text{s}$), eliminating audio jitter and buffer underrun.
4. **Instant Interruption Response:** Client interruptions halt synthesis and clear queues within **3.4 microseconds**.
5. **Zero Regression:** All 112 baseline tests plus 23 new Phase 3.3 tests pass (135/135), while `data/memory.json` remains preserved byte-for-byte at `AE8220A3...`.

---

## 2. Completed Phase 3.3 Workstreams

### Workstream 1: Pre-Phase Backup & Safety Isolation
- Created verified pre-phase backup: `BACKUP_PRE_PHASE3_3_STREAMING_AUDIO_20261113_145601`.
- Verified SHA-256 manifest across all 240 project files with 100% hash parity.
- Preserved Blender avatar baseline (`Untitled.blend`), exported GLB, and Godot 4.3 animation library.

### Workstream 2: SentenceChunker (`backend/services/audio/sentence_chunker.py`)
- Implemented stateful stream processor buffering LLM token deltas into complete `SentenceChunk` objects.
- Protected honorifics (`Dr.`, `Mr.`), Latin abbreviations (`e.g.`, `vs.`, `approx.`), decimals (`3.14`), version strings (`v2.5`), and ellipses (`...`).
- Supported Western punctuation (`.`, `!`, `?`), newlines (`\n`), and Devanagari purna viram (`।` and `॥`).
- Added clause-boundary fallback splitting (`,`, `;`, `:`, ` - `) for run-on sentences exceeding 110 characters.

### Workstream 3: PhonemeVisemeAligner (`backend/services/audio/phoneme_aligner.py`)
- Analyzed 24kHz synthesized WAV waveforms using 20ms RMS energy windowing to identify exact voice onset ($t_{start}$) and offset ($t_{end}$) boundaries.
- Phonemized text into IPA symbols using Kokoro's native tokenizer.
- Mapped IPA symbols to Saki's 10 canonical visemes (`AA`, `EE`, `IH`, `OH`, `OU`, `FV`, `MBP`, `L`, `WQ`, `TH`) + `Rest`.
- Distributed duration proportionally using intrinsic phonetic class weights (vowels 1.4–1.5x, stops 0.7x).
- Coalesced adjacent identical visemes to prevent facial micro-jitter in Godot.
- Generated multi-target blendshape dictionaries (`Viseme_AA`, `viseme_aa`, `AA`).

### Workstream 4: StreamingAudioSynthesizer & ActiveSpeechTracker (`backend/services/audio/streaming_synthesizer.py`)
- Coordinated Kokoro-82M ONNX inference per sentence chunk.
- Measured TTFPA and chunk synthesis latencies.
- Maintained a thread-safe `ActiveSpeechTracker` storing current audio playback time and instantaneous viseme blend shape weights.

### Workstream 5: Conversation Event Contract v3.3.0 (`backend/services/conversation/events.py`)
- Introduced new events: `assistant.audio.started`, `assistant.audio.chunk`, `assistant.audio.completed`, `assistant.audio.interrupted`, `assistant.viseme.started`, `assistant.viseme.frame`, and `assistant.viseme.completed`.
- Configured Server-Sent Events (SSE) serialization with top-level backwards-compatible field injection (`token`, `audio_chunk`, `state_change`).

### Workstream 6: UnifiedTurnPipeline Integration (`backend/services/conversation/pipeline.py`)
- Integrated `SentenceChunker` and `StreamingAudioSynthesizer` into `execute_stream()`.
- Implemented `combine_wav_chunks` PCM frame concatenator for backward-compatible master audio generation.
- Enriched `execute_sync()` to return `audio_chunks`, `viseme_frames`, `ttfpa_ms`, and `audio_base64` in `TurnResult`.

### Workstream 7: Godot Runtime Observability (`backend/routes/behavior.py`)
- Enriched `GET /api/v1/saki/behavior/current` with `speech_status`.
- Exposed dedicated high-frequency endpoint `GET /api/v1/saki/behavior/speech` for instantaneous avatar lip-sync polling.

---

## 3. Deliverables Index

All 8 mandated deliverables have been authored, verified, and placed in both the workspace root and the Brain Artifact directory:

1. `PHASE3_3_AUDIO_STREAMING_ARCHITECTURE.md`
2. `SENTENCE_CHUNKING_DESIGN.md`
3. `PHONEME_VISEME_ALIGNMENT.md`
4. `AUDIO_EVENT_SCHEMA.md`
5. `GODOT_AUDIO_SYNCHRONIZATION.md`
6. `PHASE3_3_PERFORMANCE_RESULTS.md`
7. `PHASE3_3_REGRESSION_RESULTS.md`
8. `PHASE3_3_IMPLEMENTATION_REPORT.md`

---

## 4. Phase 3.4 Boundary & Stop Condition

In strict accordance with project rules:
- **Phase 3.4 (Godot WebSocket Bridge & Full-Duplex Real-Time Voice) has NOT been started.**
- No WebSocket connections or dependencies have been introduced.
- All code, memory, configurations, and avatar assets remain in a clean, stable, fully tested state ready for formal review.
