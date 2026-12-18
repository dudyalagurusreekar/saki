# SAKI — WORKSPACE AND ENVIRONMENT INVENTORY (PHASE 1)

**Audit Timestamp**: `2026-11-29T23:50+05:30`  
**Project Root**: `c:\Users\gurus\work\saki`

---

## 1. Runtime & Environment Summary

| Component | Inspected Value / Location |
|---|---|
| **Working Directory** | `c:\Users\gurus\work\saki` |
| **Python Environment** | `.\venv\Scripts\python.exe` — Python `3.12.10` (`24,120` files, `1,127.53 MB`) |
| **Node.js / npm** | Node `v24.19.0`, npm `11.17.0` (`frontend/package.json`: Next.js `15.5.15`, React `19.2.4`, Three `0.187.0`) |
| **Package / Tool Managers** | `pip` in `venv`, `npm` in `frontend/`, `uv` at `C:\Users\gurus\.local\bin\uv.exe`, `graphify` (`graphifyy==0.9.123`) |
| **Disk Capacity (`C:\`)** | `474.72 GB` total, **`238.97 GB` free**; workspace directories total `4.48 GB` (`2.71 MB` root files) |
| **Environment Loading** | [backend/core/config.py](file:///c:/Users/gurus/work/saki/backend/core/config.py) calls `load_dotenv()` on [.env](file:///c:/Users/gurus/work/saki/.env) at import |
| **Startup Scripts** | [run_saki.bat](file:///c:/Users/gurus/work/saki/run_saki.bat), [start_saki.py](file:///c:/Users/gurus/work/saki/start_saki.py), [start_saki_desktop.py](file:///c:/Users/gurus/work/saki/start_saki_desktop.py), `launch_saki_silent.vbs`, managed via [process_supervisor.py](file:///c:/Users/gurus/work/saki/backend/core/process_supervisor.py) |
| **Active Listening Services** | `127.0.0.1:3000` (PID `6920`, `node`), `127.0.0.1:8000` (PID `15404`, `python`), `127.0.0.1:11434` (PID `24960`, `ollama`), plus companion processes (`python` PIDs `27416`, `31316`, `31448`; `pythonw` PIDs `11048`, `21952`) |
| **Execution Sandbox Note** | Agent command tool executes inside a Windows Sandbox (`BypassSandbox: false`) blocking localhost/external sockets with `WinError 10013` unless `BypassSandbox: true`; normal user launches via `run_saki.bat` / `start_saki.py` run directly on the Windows host without this sandbox |

---

## 2. Sanitized `.env` Configuration Status (Secrets Never Printed)

| Key | Status / Value |
|---|---|
| `GEMINI_API_KEY` | `SET` (`length = 53`, placeholder = `false`, format `AQ.A...VdPQ` — masked) |
| `PRIMARY_PROVIDER` | `ollama` |
| `FALLBACK_PROVIDER` | `none` |
| `ENABLE_FALLBACK` | `false` |
| `LOCAL_ONLY_MODE` | `true` |
| `ALLOW_CLOUD_FALLBACK` | `false` |
| `SEARCH_PROVIDER` | `none` |
| `ENABLE_GEMINI_SEARCH` | `false` |
| `GEMINI_MODEL` | `gemini-2.5-flash` |
| `GEMINI_TIMEOUT_SEC` | `25.0` |
| `OLLAMA_BASE_URL` | `http://localhost:11434` (`connect: 2.0s`, `request: 30.0s`) |
| `ENABLE_TRANSLATION` | `false` (`TRANSLATION_MODEL=gemma3:4b`) |
| `SAKI_TTS_VOICE_EN/TE/KN` | `af_heart`, `te_saki`, `kn_saki` |
| `SAKI_MEMORY_BACKEND` | `json` (`PRIVACY_MODE=MEDIUM`, `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`) |

---

## 3. Directory Inventory, Sizes, Last Modified Dates & Dependencies

| Directory | Files | Size (MB) | Latest Modified | Runtime / Architectural Dependency |
|---|---|---|---|---|
| `working/` | 1,501 | 1,180.76 | `2026-11-29T14:33:27` | Blender dev stages; `working/phase5/phase5c/assets/saki_avatar_phase5c.glb` referenced by [behavior.py](file:///c:/Users/gurus/work/saki/backend/routes/behavior.py#L198-L213) (`phase5c-model`); rest is Blender scratch/checkpoints |
| `venv/` | 24,120 | 1,127.53 | `2026-11-29T16:21:09` | **ACTIVE** Python 3.12 runtime for FastAPI backend, Whisper STT, Piper/Kokoro TTS |
| `frontend/` | 23,281 | 707.19 | `2026-11-29T21:43:58` | **ACTIVE** Next.js 15 app (`node_modules` `437.36 MB`, `.next` `239.84 MB`, `public` `28.98 MB`, `src` `0.61 MB`, `scripts` `0.01 MB`) |
| `models/` | 9 | 533.48 | `2026-11-29T16:21:54` | **ACTIVE** Local offline ONNX TTS weights (`te_saki`, `kn_saki`, Kokoro) |
| `data/` | 1,480 | 499.43 | `2026-11-29T23:37:40` | **ACTIVE** App state (`conversations.json`, `memory.json`, `saki_memory.db`, `settings.json`, `data/assets/saki_avatar.glb`, `logs/`, `desktop_cache` `485.28 MB`) |
| `.git/` | 3,621 | 281.02 | `2026-11-29T23:46:28` | **ACTIVE** Git repository history & objects |
| `scratch/` | 243 | 74.64 | `2026-11-29T21:09:16` | Historical scratch diagnostics, temporary WAV/render probes (unreferenced at runtime) |
| `references/` | 21 | 34.60 | `2026-11-25T19:35:21` | Reference target images & Phase 14C comparison renders (duplicating `phase14C_after/`) |
| `phase14C_before/` | 16 | 31.15 | `2026-09-22T00:41:39` | Visual baseline PNG renders from Sept 2026 |
| `phase14C_after/` | 16 | 31.09 | `2026-09-22T00:41:39` | Duplicated in `references/current_model_renders_phase14c/` |
| `original_backup/` | 32 | 25.04 | `2026-11-23T13:27:16` | **RECOVERY CHECKPOINT** (`Untitled_phase13_locked_backup.blend`, `Untitled_phase14C_locked_backup.blend`, etc.) |
| `backups/` | 373 | 8.58 | `2026-11-20T23:07:43` | Snapshot backups (`BACKUP_PRE_PHASE3_4_HARDENING_*`, etc.) |
| `BACKUP_PRE_*` (10 dirs) | 1,499 | 47.63 | `2026-11-10` to `2026-11-17` | Code/data snapshots taken before Phases 1–3.4; contain 10–12 identical duplicate copies of `data/uploads/*` |
| `backend/` | 287 | 4.86 | `2026-11-29T22:32:04` | **ACTIVE** FastAPI backend, cognitive pipeline, STT/TTS/LLM services & pytest suite |
| `audit_runs/` | 4 | 1.70 | `2026-10-29T16:14:32` | Historical `.blend` copies from Oct 2026 audit (`phase15_test.blend`, `phase16_test.blend`) |
| `tests/` | 54 | 0.56 | `2026-08-21T00:15:47` | Legacy standalone test scripts |
| `docs/` | 32 | 0.16 | `2026-08-20T12:47:14` | Documentation Markdown notes |
| `brain/` | 30 | 0.11 | `2026-11-29T22:16:11` | **ACTIVE** Core language detector, schemas, orchestrator adapters |
| `.pytest_cache/`, `__pycache__/` | 8 | 0.20 | `2026-11-29` | Regenerable Python/pytest bytecode caches |
| `app/`, `.freebuff/`, `recovery_renders/` | 9 | 0.00 | `2026-08` to `2026-10` | Minimal legacy stubs / empty render directory (`0` bytes in `recovery_renders`) |

---

## 4. Notable Duplicate Asset Findings (SHA-256 Verified)

Total cross-workspace duplicate overhead detected across hashed non-`venv`/non-`node_modules` files >= 10 KB: **169 groups (`197.87 MB` excess copies)**. Major duplicate groups include:
- **`saki_avatar.glb` (`9,905,780` bytes × 5 copies)**: `data/assets/saki_avatar.glb`, `frontend/public/models/saki_avatar.glb`, plus 3 identical copies inside `working/` (`phase5/motion_library/metadata/saki_avatar_copy.glb`, `phase5b_character_refinement/backup/saki_phase6_canonical_backup.glb`, `phase6/exports/saki_avatar_phase6_canonical.glb`).
- **`saki_working.blend` (`8,055,423` bytes × 4 copies)**: Identical Blender files across `working/phase4`, `working/phase5`, `working/phase5b_character_refinement`, and `working/production_glb_import`.
- **`phase14C_after/*` renders (~2 MB each × 2 copies)**: Exact SHA-256 duplicates in `references/current_model_renders_phase14c/*`.
- **`ChatGPT Image Aug 14, 2026...png` (`2,544,390` bytes × 12 copies)**: Replicated across 9 `BACKUP_PRE_*` directories, `data/uploads/`, `references/`, and `working/phase5/`.
