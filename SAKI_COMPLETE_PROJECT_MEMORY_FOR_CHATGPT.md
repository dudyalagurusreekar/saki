# SAKI — COMPLETE PROJECT MEMORY DOSSIER (FOR CHATGPT)

> **How to use this file with ChatGPT:**
> 1. **Upload this entire file** to a ChatGPT Project (Recommended) or paste **Part 1 (Quick Memory Seed Prompt)** directly into a new ChatGPT chat / Custom Instructions.
> 2. Every fact below is verified against the actual repository at `c:\Users\gurus\work\saki` (Git repo: `https://github.com/dudyalagurusreekar/saki.git`, branch `p1`, `41` commits from `2026-04-30` to `2026-08-24` plus extensive Phase 1–16 / Nov–Dec 2026 local engineering).

---

## PART 1: COPY-PASTE MEMORY SEED PROMPT FOR CHATGPT

Copy and paste the block below directly into ChatGPT (`"Remember everything about my Saki project:"`):

```text
Remember every detail about my project **SAKI**:

1. **Identity & Product Goal**: Saki is my local-first, privacy-preserving, emotionally intelligent AI companion with a realistic 3D Indian woman avatar (built in Blender 5.2.1 LTS, rendered in Three.js) and a 3D Orbital Core UI. She speaks and understands **English, Telugu (తెలుగు), Kannada (ಕನ್ನಡ), and Tenglish/Kanglish code-mixing** natively without translating everything through English.

2. **Hardware & Stack**:
   - Host: Windows 11 laptop — AMD Ryzen 7 250, NVIDIA RTX 5060 Laptop GPU (8 GB VRAM), 16 GB RAM, 512 GB SSD (`C:\Users\gurus\work\saki`).
   - Backend: Python 3.12 (`./venv`), FastAPI (`127.0.0.1:8000`), unified execution via `UnifiedTurnPipeline` (`backend/services/conversation/pipeline.py`).
   - Frontend: Next.js 15.5.15, React 19.2.4, TypeScript, Tailwind CSS 4, Three.js 0.187.0 (`127.0.0.1:3000`). Views: **Chat** (`/`), **Voice** (`/voice` — pure black `#000000` orbital WebGL core), **Avatar** (`/avatar` — 3D parlor/study rooms with interactive armchair/wooden chair).
   - Desktop Mode: `start_saki.py` / `start_saki_desktop.py` / `run_saki.bat` / `launch_saki_silent.vbs` via `backend/core/process_supervisor.py` (Windows Job Object, `CREATE_NO_WINDOW`, `SW_HIDE`, zero flashing CMD windows, rotating logs in `data/logs/`).
   - Local Code Graph: Graphify (`graphify-out/`, AST-only, 6,409 nodes, 13,864 edges).

3. **AI & Speech Stack (100% Local by Default)**:
   - LLM Runtime: Ollama (`http://localhost:11434`) with installed models: `gemma3:4b` (3.3 GB, Telugu routing), `qwen3:8b` (5.2 GB, Kannada & deep reasoning routing), `phi3:latest` (2.2 GB, fast English chat), `qwen2.5-coder:7b` (4.7 GB, coding), `nous-hermes2:latest` (6.1 GB, emotional/structured EN). `LOCAL_ONLY_MODE=true`, `ENABLE_TRANSLATION=false`.
   - Capability Router & Consent Gate: `CapabilityRouter` classifies 9 intents (`LOCAL_KNOWLEDGE`, `LOCAL_RAG`, `CURRENT_TIME` via OS clock, plus cloud-only `LIVE_WEB`, `MAPS`, `FUTURE_EVENTS`, `LIVE_WEATHER`, `EXTERNAL_VERIFICATION`, `UNKNOWN`). External Gemini (`gemini-2.5-flash`, `x-goog-api-key` Search/Maps grounding) NEVER runs without explicit user click-approval (`CloudConsentManager`, default DENIED).
   - Memory & RAG: SQLite WAL+FTS5 + Ollama embeddings (`data/saki_memory.db`) alongside `data/memory.json` and `data/conversations.json` (928 sessions), plus `UnifiedKnowledgeEngine` & `KnowledgeGraphEngine`.
   - Local ASR (STT): Hybrid offline router in `stt_service.py`: `faster-whisper` (`tiny`, `base`, `small`) for English & fast Language-ID + `sherpa-onnx` AI4Bharat IndicConformer INT8 ONNX (`models/asr/indicconformer/{te,kn}/model.int8.onnx`, 188.4 MB each, 0 MB VRAM, ~180–690 ms) for native Telugu & Kannada Unicode scripts.
   - Local TTS & Lip-Sync: Kokoro-82M ONNX (`af_heart`, 24 kHz EN) + MIT Piper VITS Indic ONNX (`te_IN-maya-medium` for `te_saki`, `kn_IN-google-medium` for `kn_saki`, 22.05 kHz) + 60 FPS `PhonemeVisemeAligner` + `<audio>.onplay`-locked morph animation + `<30 ms` barge-in interruption. Pending upgrade evaluated: switching Kannada to `knf_01779 (sid=14)` (~265 Hz) & English to `af_jessica` / `af_heart+af_jessica` blend for a younger voice matching Saki's avatar.

4. **3D Model Built in Blender (`saki_avatar_candidate.glb` vs untouched `saki_avatar.glb`)**:
   - Production GLB (`frontend/public/models/saki_avatar.glb`, 9.9 MB) is preserved untouched; active development uses `saki_avatar_candidate.glb` (13.9 MB, 136 joints, 65 clips = 25 `SAKI_*` + 40 `LIB_*`/`ML_*`, 25 facial morph targets including sculpted mouth rim at `y=1.4746m` + recessed `SAKI_RecessedTeethInterior`, plus `Seated_Skirt_Fold` garment morph on `KURTI_Saki`).
   - Outfit/Meshes: realistic female body (`GEO-body_female_realistic`), eyes, jaw, `Mesh_Hair`, Indian kurti (`Mesh_Kurti`/`KURTI_Saki`), `Mesh_Leggings`, `Mesh_Jhumkas`, `Mesh_Necklace`, `SNEAKERS_Saki_Mesh` / sandals.
   - Interactive Chair System: `ChairPostureStateMachine` (9 explicit states from `STANDING` -> `APPROACHING_CHAIR` -> `ALIGNING_WITH_CHAIR` -> `SITTING_DOWN` -> `SEATED_IDLE` -> `SEATED_SPEAKING` -> `PREPARING_TO_STAND` -> `STANDING_UP` -> `LEAVING_CHAIR`), obstacle detouring, calibrated against `ArmChair_01` and `WoodenChair_01`, zero lower-body bone drift, palm-down lap hands.

5. **Our Target**: Keep Saki a rock-solid, zero-leak, 100% offline-capable multilingual desktop AI companion with natural youthful voice, authentic 3D body/lip-sync/chair presence, and strict privacy-gated cloud grounding only when explicitly approved.
```

---

## PART 2: PROJECT VISION, CHARACTER IDENTITY & NON-NEGOTIABLE RULES

1. **Core Vision**: Build **Saki**, a personal desktop AI companion who feels warm, natural, technically sharp, and alive — combining a local cognitive brain, persistent memory & local RAG, real-time multilingual speech (Telugu, Kannada, English, and Indian code-switching), and an interactive 3D avatar — running **100% locally on a single laptop** without cloud lock-in or silent telemetry.
2. **Saki's Persona (`backend/core/saki_persona.py`)**:
   - Warm, emotionally intelligent, grounded, playfully witty when appropriate, never corporate/robotic (strict bans on assistant clichés like *"How may I assist you today?"* or *"As an AI model..."*).
   - Dynamic conversational modes: **Casual**, **Support**, **Thinking**, **Builder**, and **Vision**.
   - Speaks natively in Telugu (`తెలుగు`), Kannada (`ಕನ್ನಡ`), English, Tenglish, and Kanglish — keeping code/frameworks (`Python`, `FastAPI`, `React`, `Next.js`) in English cleanly inside native sentences.
   - Invisible memory & emotion: uses remembered user facts and time-of-day tone naturally without quoting system prompts or dumping metadata.
3. **Final Privacy & Provider Routing Policy (`SAKI_GEMINI_INTEGRATION_REPORT.md` & `.env`)**:
   - Local Ollama models run by default (`PRIMARY_PROVIDER=ollama`, `LOCAL_ONLY_MODE=true`, `ALLOW_CLOUD_FALLBACK=false`, `ENABLE_FALLBACK=false`, `ENABLE_TRANSLATION=false`, `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`).
   - Gemini (`gemini-2.5-flash` via `x-goog-api-key`) is **never** used for local reasoning, never used for translation or speech, and never used merely because local models are slow.
   - Every external cloud request requires **explicit user approval** through the Privacy Consent Gate (`default: DENIED`), showing the sanitized query, target provider/tools (Google Search / Maps), and excluded private data (history, memory, raw audio).

---

## PART 3: COMPLETE 1-YEAR BUILD TIMELINE (APRIL – DECEMBER 2026)

| Timeline Window | Milestone / Phase | What Was Built & Achieved |
|---|---|---|
| **Apr – Jun 2026** | **Project Genesis & Core App** (`3c6aa0b` -> `585b653`) | Initial repository created (`2026-04-30`), FastAPI backend + Next.js frontend established, refactored Ollama from CLI subprocesses to direct local HTTP API (`http://localhost:11434`). |
| **Aug 2026** | **Unified Brain, Sprints 0–20 & Web Hardening** (`98948c0` -> `e99b96c`) | Built the S0–S20 modular cognitive stack (`Orchestrator`, `ActionEngine`, `PrivacyPolicyEngine`, `WorldAccessManager`, `EvidenceEngine`, `ResearchPlanner`, `BrowserController`, `ComputerController`, `DevelopmentCapability`, `GitGitHubCapability`, `PersistentTasks`, `PersonalContext`, `UnifiedKnowledgeEngine`, `KnowledgeFusion`, `KnowledgeGraphEngine`, `AdaptiveIntelligence`, `AutonomousWorkflow`), Brain Telemetry HUD, web hallucination/prompt-injection firewall, and reliability benchmark suites. |
| **Sep – Nov 2026** | **Blender 3D Character Construction & Phases 4–16** (`original_backup/` checkpoints, Blender 5.2.1 LTS) | Built custom realistic 3D female Saki character in `Untitled.blend` with Indian attire (cream/blue-bordered Kurti, leggings, jhumkas, necklace, sandals), rigged (`SAKI_RIG`, 136 exported joints), sculpted 25 facial/viseme shape keys, created `build_phase12_animation_library.py` & `build_phase14_gesture_library.py` (`65` total GLB clips: `25` `SAKI_*` + `40` `LIB_*`/`ML_*`), built Phase 13 real-time lipsync engine (`saki_lipsync_engine.py`) and Phase 15–16 Local Blender Control Server (`127.0.0.1:8765`), and prototyped Godot 4.7.2 runtime (`c:\Users\gurus\work\saki_runtime_prototype`) before unifying rendering into Next.js + Three.js (`saki_avatar.glb` & `saki_avatar_candidate.glb`). |
| **Nov 10–12, 2026** | **Phase 2 Memory Architecture (Phases 2.1–2.6)** | Built SQLite WAL + FTS5 repository (`data/saki_memory.db`, 6 tables + audit log), dual-retrieval RRF hybrid ranking + Ollama embeddings, memory admission firewall (poisoning defense), user memory transparency API (`/api/memory/*`), backup/rollback suites, and Canary migration controller (`canary_service.py`) keeping legacy `data/memory.json` safe. |
| **Nov 12–17, 2026** | **Phase 3–4 Unification, Audio & WebSocket Hardening** | Unified chat/stream/voice into single `UnifiedTurnPipeline`; built streaming `SentenceChunker` + 60 FPS `VisemeTrajectoryGenerator` + `/ws/avatar` bridge; diagnosed & fixed Chromium `AudioRecorder.ts` silent-capture bug (`ScriptProcessorNode -> muteGain -> ctx.destination`); added local Silero VAD, Spacebar/mouse PTT, `"Hey Saki"` wake-word spotter, `< 30 ms` voice barge-in interruption; rebuilt Orbital Core (`/voice`, `/core`) in pure `#000000` WebGL canvas. |
| **Nov 20–29, 2026** | **Phase 5 Desktop App, Visual Surgery & Chair Sitting Repair** | Built single-window Edge WebView2 Desktop Container (`start_saki_desktop.py`) and Windows Process Supervisor (`process_supervisor.py`, zero flashing terminals, rotating logs); repaired baked `Saki_Face_Sculpt` lip morphs (`y=1.4746m`), added `SAKI_RecessedTeethInterior`, locked visemes to `<audio>.onplay`; built `ChairPostureStateMachine` (9 states), `ArmChair_01` / `WoodenChair_01` geometry calibration, zero-drift `SAKI_sit_idle`, palm-down lap hand solver, and inverse-skinned `Seated_Skirt_Fold` (`1,511` kurti vertices) verified in Playwright WebGL across front/side/3-quarter/rear angles. |
| **Nov 29–30, 2026** | **Local-First Privacy, Gemini Consent Gate, Graphify, Multilingual STT/TTS** | Installed local Graphify AST graph (`graphify-out/`); completed full privacy & workspace cleanup audit; fixed Gemini `x-goog-api-key` auth; built 9-class `CapabilityRouter` + `CloudConsentManager` (default DENIED) + `GeminiCloudGateway`; benchmarked Ollama models on TE/KN/EN (`te` -> `gemma3:4b`, `kn` -> `qwen3:8b`) & fixed Telugu/Kannada IME + idempotency bugs; solved Whisper Indic corruption by integrating offline `sherpa-onnx` AI4Bharat `IndicConformer` (`te`/`kn` INT8 ONNX) verified end-to-end in live Chromium Edge fake-mic sessions (`TE`, `KN`, `EN`, `TE+EN`, `KN+EN`, continuous `TE->KN` switching); audited youthful female TTS candidates (`knf_01779 sid=14`, `af_jessica`). |

---

## PART 4: COMPLETE TECHNICAL ARCHITECTURE & FILE MAP

### 4.1 Workspace Top-Level Structure (`c:\Users\gurus\work\saki`)
- **`backend/`** (`287` files, ~4.86 MB): FastAPI app (`127.0.0.1:8000`)
  - `main.py`: FastAPI entrypoint wiring routers under `/api` plus `/microphone`, `/api/v1/saki/behavior`, and `/ws/avatar`.
  - `core/`: `config.py` (central settings + `.env` loader), `events.py` (`SakiState`/`SakiEvent`), `privacy.py` (`PrivacyPolicyEngine`, PII + `AQ.A...` / `AIzaSy...` secret redaction), `process_supervisor.py` (`SakiProcessSupervisor`, Job Object, `hidden_subprocess_kwargs`), `saki_persona.py`, `saki_state.py`.
  - `routes/`: `chat.py` (chat, SSE `/api/chat/stream`, `/api/chat/cloud-consent`, sessions), `voice.py` (`/api/voice/turn`, `/transcribe`, `/speak`, `/synthesize`, `/stop`, `/interrupt`, `/session/*`), `memory.py`, `system.py`, `microphone.py`, `behavior.py`, `avatar_ws.py`.
  - `services/conversation/`:
    - `pipeline.py`: Single authoritative `UnifiedTurnPipeline` (idempotency -> multilingual script/ASR validation -> `clarification_gate` -> memory/RAG -> `SakiModelOrchestrator` -> `CapabilityRouter` -> `CloudConsentManager`/OS clock -> behavior planning -> Ollama streaming -> chunked TTS & 60 FPS visemes -> persistence).
    - `types.py`, `events.py`, `idempotency.py`, `persistence.py`.
  - `services/audio/`: `sentence_chunker.py`, `phoneme_aligner.py`, `trajectory_generator.py`, `streaming_synthesizer.py`, `avatar_websocket.py`.
  - `services/memory/`: `connection.py`, `repository.py` (`SQLiteMemoryRepository`), `retrieval.py`, `extraction.py`, `admission.py`, `migrator.py`, `canary_service.py`, `embeddings/ollama_embedding.py`.
  - `services/providers/`: `ollama_provider.py`, `gemini_provider.py`, `manager.py`.
  - Key top-level services: `stt_service.py`, `tts_service.py`, `voice_orchestrator.py`, `microphone_service.py`, `interruption_controller.py`, `multilingual_service.py`, `capability_router.py`, `cloud_consent_gate.py`, `gemini_cloud_gateway.py`, `orchestrator.py`, `brain_engine.py`, `behavior_planner.py`, `animation_state_machine.py`, `animation_state_manager.py`, `context_behavior_engine.py`, `gesture_coordinator.py`, `vision_service.py`, `temporal_service.py`, `resource_manager.py`.
- **`brain/`**: Core shared schemas (`brain/schemas.py`) and detector (`brain/language_detector.py` — EN/TE/KN + Romanized Indic).
- **`frontend/`**: Next.js 15.5.15 App Router UI (`127.0.0.1:3000`)
  - Routes: `/` (`ChatWindow`), `/voice` (`SakiCorePage`), `/core` (`SakiCorePage`), `/avatar` (`AvatarExperiencePage`).
  - Core Engine (`frontend/src/components/core/engine/`): `AudioRecorder.ts` (exclusive single mic owner, 16 kHz PCM WAV, adaptive VAD + 3s silence countdown), `SakiVoicePlayer.ts`, `AudioAnalyzer.ts`, `WakeWordDetector.ts`, `CoreRenderer.ts`, `EnergySphere.ts`, `ParticleSystem.ts`, `OrbitalRings.ts`, `HudGeometry.ts`.
  - Avatar Engine (`frontend/src/components/avatar/`): `SakiAvatarViewport.tsx` (Three.js WebGL), `AvatarAnimationController.ts`, `AvatarExpressionController.ts`, `AvatarVisemeController.ts`, `AvatarGazeController.ts`, `AvatarRoomEnvironment.ts` (`ArmChair_01`, `WoodenChair_01`, parlour/study rooms & HDR/lighting presets), `ChairPostureStateMachine.ts`.
  - UI & API: `ChatWindow.tsx`, `InputBox.tsx`, `LanguageSelector.tsx` (`AUTO | EN | TE | KN`), `MessageBubble.tsx` (with grounding source chips), `BrainPanel.tsx`, `MemoryModal.tsx`, `SettingsModal.tsx`, `src/lib/api.ts`, `src/lib/avatarWebSocket.ts`.
- **`models/`**:
  - `models/asr/indicconformer/`: `tokens.txt` + `te/model.int8.onnx` (188.44 MB) + `kn/model.int8.onnx` (188.44 MB). (+ faster-whisper `tiny.en`, `tiny`, `base`, `small` cached offline in HuggingFace hub).
  - `models/tts / kokoro / piper`: `models/kokoro/kokoro-v1.0.onnx` (310.45 MB) + `voices-v1.0.bin` (26.91 MB); `models/piper/te_IN-maya-medium.onnx` (60.03 MB), `te_IN-padmavathi-medium.onnx` (60.57 MB), `kn_IN-google-medium.onnx` (73.28 MB, 45 speakers: 20 female + 25 male).
  - `models/vad/`: `silero_vad.onnx` (2.22 MB).
- **`data/`**: `memory.json`, `conversations.json` (`928` sessions), `saki_memory.db` (SQLite WAL+FTS5), `settings.json`, `persistent_tasks.json`, `assets/saki_avatar.glb`, `logs/` (`supervisor.log`, `backend.log`, `frontend.log`), `tts_audition_samples/`, `voice_acceptance_recordings/`.
- **`original_backup/`** & **`working/`**: Locked `.blend` checkpoints from Phases 4–16 (`original_backup/*.blend`) and Blender/Three.js repair/verification tooling (`working/repair_chair_sitting_assets.py`, `working/verify_chair_sitting_browser.py`).
- **`graphify-out/`**: Local AST code graph (`graph.json`, `graph.html`, `GRAPH_REPORT.md` — 6,409 nodes, 13,864 edges, 324 communities).

---

## PART 5: VERIFIED MODELS, ROUTING & DESIGN DECISIONS

### 5.1 Local Ollama Model Fleet & Language Routing
| Local Ollama Model | Disk Size | Active Role in Saki | Benchmark Findings |
|---|---|---|---|
| **`gemma3:4b`** | `3.3 GB` | **Telugu (`te`, `te+en`) & Translation fallback** (`SAKI_LLM_TE`) | `~98 tok/s`, clean native Telugu script (`0` wrong script leakage), warm latency `< 1s` text / ~2.9–3.4s cold benchmarks. |
| **`qwen3:8b`** | `5.2 GB` | **Kannada (`kn`, `kn+en`) & Reasoning/Knowledge/Abstention** (`SAKI_LLM_KN`) | `3.4–7.1s`, only local model scoring `3/3` clean Kannada script with `0` Telugu glyph leakage (with `think: false`). |
| **`phi3:latest`** | `2.2 GB` | **Fast Casual English (`en`)** | Fastest English responses; broken on Telugu/Kannada so strictly gated to `en`. |
| **`qwen2.5-coder:7b`** | `4.7 GB` | **Coding / Technical / Builder Mode (`en`)** | Selected by `SakiModelOrchestrator` for programming/debugging turns. |
| **`nous-hermes2:latest`** | `6.1 GB` | **Empathetic / Structured English (`en`)** | Selected for deep emotional support / structured analytical EN queries. |

### 5.2 Speech Pipeline Summary (Verified End-to-End in Chromium Browser)
- **Why Whisper Alone Failed for Telugu/Kannada**: `faster-whisper` (`tiny`, `base`, `small`, and `large-v3-turbo-ct2`) reliably gets `en` (`0.000` CER) and gives strong encoder LID signals on `small`, **but fails on Indic decoding** (emitting Devanagari, Tamil/Arabic, Gujarati, or garbled Latin).
- **Working Hybrid Local ASR**:
  - `AUTO` -> `faster-whisper-base` `detect_language()`:
    - Clean English (`p_en >= 0.85`, `p_te < 0.03`, `p_kn < 0.03`) -> `faster-whisper-base`.
    - Ambiguous/Indic -> `faster-whisper-small` LID disambiguates `te` vs `kn` -> `sherpa-onnx` AI4Bharat `IndicConformer-TE` or `IndicConformer-KN` INT8 ONNX (`179–251 ms` decode).
  - Manual `TE` / `KN` UI mode -> skips straight to `IndicConformer-TE` / `IndicConformer-KN` (`~313–694 ms` end-to-end STT).
  - Unplausible / empty / repetition transcripts never hit the LLM; `clarification_gate` politely asks the user to repeat in their detected language.

### 5.3 3D Avatar Model & Chair Calibration Details
- **Two GLBs Preserved Carefully**:
  - Production GLB (`frontend/public/models/saki_avatar.glb`, `9,905,780 B`) — kept strictly untouched.
  - Candidate GLB (`frontend/public/models/saki_avatar_candidate.glb`, `13,911,428 B`) — active in dev (`SAKI_USE_CANDIDATE_MODEL=true`), containing `136` joints, `65` animations (`25` `SAKI_*` + `40` `LIB_*`/`ML_*`), sculpted `M_Saki_Head` viseme/expression targets at mouth seam `y = 1.4746 m`, `SAKI_RecessedTeethInterior`, and `Seated_Skirt_Fold` (`557`/`1,511` vertices sculpted via inverse-LBS for realistic seated kurti lap drape).
- **Chair Posture State Machine (`ChairPostureStateMachine.ts`)**:
  - 9 explicit states: `STANDING` <-> `APPROACHING_CHAIR` -> `ALIGNING_WITH_CHAIR` -> `SITTING_DOWN` -> `SEATED_IDLE` <-> `SEATED_SPEAKING` -> `PREPARING_TO_STAND` -> `STANDING_UP` -> `LEAVING_CHAIR` -> `STANDING`.
  - Calibrated per chair (`ArmChair_01` seat height `0.495 m`, `WoodenChair_01` seat height `0.4916 m`) with path detouring, `0.0 m` hip/leg drift in `SEATED_IDLE`, and safe mid-sit reversal.

### 5.4 TTS Evaluation Status (Current Baseline vs. Audited Youthful Upgrade)
- **Active Baseline**: `af_heart` (English Kokoro `24 kHz`, `F0 = 193.5 Hz`), `te_saki` (`te_IN-maya-medium` `22.05 kHz`, `F0 = 248–279 Hz`), `kn_saki` (`kn_IN-google-medium sid=1 knf_00254`, `F0 = 212–223 Hz`). All run at `0 MB` VRAM.
- **Audited Youthful Candidates (Awaiting User Switch Approval — Audition WAVs Saved in `data/tts_audition_samples/comparison_matrix/`)**:
  - **Kannada**: `knf_01779 (sid=14)` at `speed=1.04` (`F0 = 262.5–268.9 Hz`, matches Maya's age cleanly) or `knf_06123 (sid=7)` (`245–251 Hz`, `178 ms` warm).
  - **Telugu**: Keep `te_IN-maya-medium` (`248–279 Hz`, clearly younger/brighter than `padmavathi`'s `214–221 Hz`) at `speed=1.04`.
  - **English**: `af_jessica` (`F0 = 206.9 Hz`, `1.22 s`) or `0.40 * af_heart + 0.60 * af_jessica` style blend (`200.0 Hz`, `1.30 s`).
  - **AI4Bharat `Indic Parler-TTS`** (`Lalitha`/`Anu`/`Mary`): Offline adapter `IndicParlerTTSProvider` implemented cleanly, currently unavailable offline without `HF_TOKEN` (gated HF repo `HTTP 401`) and `parler-tts`/`transformers` packages.

---

## PART 6: CURRENT HEALTH, KNOWN LIMITATIONS & ROADMAP TARGETS

### Verified Health Snapshot
- **Frontend Production Build**: Clean (`npx tsc --noEmit && npm run build`, Next.js `15.5.15`, `8/8` static routes, 0 errors).
- **Backend Regression Suites**: `97 passed` (`0` failures) across local-first/cloud fallback routing, TE/KN typed & voice routing, streaming audio/visemes, WebSocket/process supervisor, Phase 8C animations, and provider architecture. (One legacy test `test_protected_memory_invariant` expects an old Phase 4 SHA-256 hash on `data/memory.json` from before live session appends.)
- **Real Browser Checks Verified**:
  - Silent startup with `0` console window popups & clean child cleanup.
  - WebGL sit/stand chair physics across Front/Side/3Q/Rear views & both chairs (`ArmChair_01`, `WoodenChair_01`).
  - Live Edge microphone capture across `AUTO` (`TE`, `KN`, `EN`, `TE+EN`, `KN+EN`), manual `TE`/`KN` hints, and mid-session `TE -> KN` switching without restarting voice mode.

### Open Targets & Next Planned Steps
1. **Youthful Voice Cutover (Pending User Listening Approval)**: Listen to `data/tts_audition_samples/comparison_matrix/*.wav` and apply chosen `sid=14` (Kannada) + `af_jessica` / blend (English) + `1.04` speed to production config (plus optionally unlock `ai4bharat/indic-parler-tts` if `HF_TOKEN` is added).
2. **Real Human Acoustic Validation**: Verify `sherpa-onnx` IndicConformer & VAD accuracy on live spoken room audio from the physical laptop microphone (so far browser mic tests used Edge fake-mic WAV capture).
3. **Workspace Storage Quarantine Cleanup (Pending User Approval)**: Safely quarantine ~763–960 MB of verified duplicates/backups/caches (`SAKI_CLEANUP_MANIFEST.md`) without touching active assets or `original_backup/`.
4. **Desktop & SQLite Memory Promotion**: Complete full SQLite production promotion (`SAKI_MEMORY_BACKEND=sqlite` / `canary` rollout) and keep packaging/polishing the zero-popup single-window Saki desktop companion experience.
