# SAKI — DISK USAGE REPORT (PHASE 5)

**Host Drive `C:\`**: `474.72 GB` total · `238.97 GB` free  
**Total Saki Workspace (`c:\Users\gurus\work\saki`)**: **`4.48 GB`** across directories + `2.71 MB` root files

## 1. Disk Usage by Top-Level Directory

| Category | Directory | Files | Size (MB) | Notes |
|---|---|---|---|---|
| **B (Blender Dev)** | `working/` | 1,501 | 1,180.76 | `phase5` `823.84 MB`, `blender_expansion` `122.10 MB`, `phase4` `87.28 MB`, `phase5b` `56.22 MB`, `phase6` `49.86 MB`, `phase3` `22.01 MB` |
| **A (Active Venv)** | `venv/` | 24,120 | 1,127.53 | Python 3.12 dependencies (`torch`/`whisper`/`onnxruntime`/`fastapi`) |
| **A+E (Frontend)** | `frontend/` | 23,281 | 707.19 | `node_modules` `437.36 MB`, `.next` `239.84 MB`, `public` `28.98 MB`, `src` `0.61 MB` |
| **B (Active Weights)** | `models/` | 9 | 533.48 | Local ONNX TTS voices (`te_saki`, `kn_saki`, Kokoro) |
| **A+E (Runtime Data)** | `data/` | 1,480 | 499.43 | `desktop_cache` `485.28 MB` (Electron/WebView HTTP cache), `assets` `9.47 MB`, `uploads` `2.43 MB`, DB/memory `~2 MB` |
| **A (VCS)** | `.git/` | 3,621 | 281.02 | Full Git object store |
| **D (Scratch)** | `scratch/` | 243 | 74.64 | Unreferenced old WAV/render test scratch files |
| **D/C (Renders/Ref)** | `references/` + `phase14C_before/` + `phase14C_after/` | 53 | 96.84 | `phase14C_after/` (`31.09 MB`) is an exact duplicate of `references/current_model_renders_phase14c/` |
| **C (Recovery)** | `original_backup/` + `backups/` + 10× `BACKUP_PRE_*` | 1,904 | 81.25 | Locked `.blend` checkpoints (`25.04 MB`) + 11 timestamped pre-phase code/data snapshots (`56.21 MB`) |
| **A (Source)** | `backend/` + `brain/` + `tests/` + `docs/` + `app/` | 411 | 5.69 | Core Python source code & documentation |
| **E (Caches)** | `.pytest_cache/` + `__pycache__/` | 8 | 0.20 | Reproducible bytecode caches |

## 2. Disk Usage by File Extension (Top 10)

| Extension | Count | Size (MB) | Primary Location |
|---|---|---|---|
| `.blend` | 99 | 521.60 | `working/`, `original_backup/`, `audit_runs/` |
| `.onnx` | 13 | 515.13 | `models/` (active voice weights) + `venv/` |
| `.dll` | 54 | 496.33 | `venv/` runtime libraries |
| `<no_ext>` | 6,098 | 490.53 | `data/desktop_cache` Chromium cache entries & `.git/` |
| `.png` | 840 | 455.70 | `phase14C_*`, `references/`, `working/` renders |
| `.pack` | 25 | 250.55 | `.git/objects/pack` |
| `.js` | 12,146 | 172.43 | `frontend/node_modules/` & `frontend/.next/` |
| `.blend1` | 22 | 169.61 | Blender auto-backup `.blend1` files in root & `working/` |
| `.ort` | 1 | 168.59 | `models/` ORT serialized TTS model |
| `.py` | 11,325 | 163.31 | `venv/` packages + `backend/`, `brain/`, `working/` |

## 3. Recoverable Space Summary

| Cleanup Tier | Reclaimable Size | Safety Level |
|---|---|---|
| Confirmed SHA-256 duplicate `.glb`, `.blend`, `.png` renders & superseded `BACKUP_PRE_*` uploads | **~197.87 MB** (subset highlighted in Manifest) | High after checkpoint confirmation |
| Historical temporary `scratch/`, `audit_runs/`, `phase14C_after/` (exact copy of `references/current_model_renders_phase14c/`), `.blend1` auto-backups, stale root logs | **~277.6 MB** (quarantine-ready after user approval) | Safe (zero runtime references) |
| Regenerable `data/desktop_cache` (`485.28 MB`) + `.pytest_cache/` | **~485.4 MB** (optional cache purge when desktop app is closed) | Reproducible at next launch |
| **Total Reclaimable Without Touching `venv`, `node_modules`, `models`, `saki_avatar.glb`, or Locked Checkpoints** | **~763 MB – ~960 MB** | Quarantine first; zero permanent deletion yet |
