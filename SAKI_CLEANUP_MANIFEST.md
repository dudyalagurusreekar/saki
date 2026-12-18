# SAKI — WORKSPACE CLEANUP CLASSIFICATION & QUARANTINE MANIFEST (PHASE 5)

**Policy Enforced**: Read-only classification audit. **Zero files have been deleted or moved**. Preserves `.env`, `package.json`/lockfiles, `memory.json`/`saki_memory.db`, `frontend/public/models/saki_avatar.glb`, `data/assets/saki_avatar.glb`, `frontend/public/models/saki_avatar_candidate.glb`, `working/phase5/phase5c/assets/saki_avatar_phase5c.glb`, locked `.blend` recovery checkpoints, and active STT/TTS weights.

---

## Classification Legend
- **A. ACTIVE** — Required by the live frontend, backend, startup scripts, or runtime data.
- **B. PRODUCTION ASSET** — Production 3D GLB/Blender models, TTS weights, or actively served avatar models.
- **C. RECOVERY CHECKPOINT** — Locked `.blend` checkpoints (`original_backup/`) and milestone backups preserved until verified.
- **D. REDUNDANT** — SHA-256 verified duplicate copy or superseded scratch/audit artifact with **zero runtime code references**.
- **E. GENERATED** — Reproducible build/cache/log files (`.next`, `desktop_cache`, `__pycache__`, `.pytest_cache`).
- **F. UNKNOWN** — Items whose downstream usefulness has not been explicitly signed off; **do not delete**.

---

## Proposed Cleanup & Preservation Manifest

| Exact Path | Size | Last Modified | Class | Referenced By | Reason / Recommended Action |
|---|---|---|---|---|---|
| [frontend/public/models/saki_avatar.glb](file:///c:/Users/gurus/work/saki/frontend/public/models/saki_avatar.glb) | 9.45 MB | 2026-11-28 | **B. PRODUCTION ASSET** | `SakiAvatarViewport.tsx`, `test_phase5_desktop_companion.py` | **KEEP (Mandatory)** |
| [data/assets/saki_avatar.glb](file:///c:/Users/gurus/work/saki/data/assets/saki_avatar.glb) | 9.45 MB | 2026-11-28 | **B. PRODUCTION ASSET** | `test_phase5_desktop_companion.py` | **KEEP (Mandatory)** |
| `frontend/public/models/saki_avatar_candidate.glb` | — | 2026-11-29 | **B. PRODUCTION ASSET** | [behavior.py](file:///c:/Users/gurus/work/saki/backend/routes/behavior.py#L190), `test_phase8c_saki_animations.py` | **KEEP (Candidate Rig Endpoint)** |
| `working/phase5/phase5c/assets/saki_avatar_phase5c.glb` | — | 2026-11-27 | **B. PRODUCTION ASSET** | [behavior.py](file:///c:/Users/gurus/work/saki/backend/routes/behavior.py#L208) | **KEEP (Served by `/api/behavior/phase5c-model`)** |
| `models/*`, `data/memory.json`, `data/saki_memory.db`, `data/conversations.json`, `.env` | 535.0 MB | 2026-11-29 | **A. ACTIVE** | `config.py`, `pipeline.py`, `tts_service.py` | **KEEP (Mandatory Core Data/Weights)** |
| `original_backup/*` (incl. `Untitled_phase13_locked_backup.blend`, `Untitled_phase14C_locked_backup.blend`) | 25.04 MB | 2026-11-23 | **C. RECOVERY CHECKPOINT** | User locked backups | **KEEP Until Explicitly Retired** |
| `working/phase5/motion_library/metadata/saki_avatar_copy.glb` | 9.45 MB | 2026-11-28 | **D. REDUNDANT** | None in `backend/` or `frontend/` | Exact SHA-256 duplicate of `saki_avatar.glb` -> **Quarantine (`quarantine_20261129/`)** |
| `working/phase5b_character_refinement/backup/saki_phase6_canonical_backup.glb` | 9.45 MB | 2026-11-28 | **D. REDUNDANT** | None in `backend/` or `frontend/` | Exact SHA-256 duplicate of `saki_avatar.glb` -> **Quarantine** |
| `working/phase6/exports/saki_avatar_phase6_canonical.glb` | 9.45 MB | 2026-11-28 | **D. REDUNDANT** | None in `backend/` or `frontend/` | Exact SHA-256 duplicate of `saki_avatar.glb` -> **Quarantine** |
| `phase14C_after/` (`16` PNGs) | 31.09 MB | 2026-09-22 | **D. REDUNDANT** | None | Exact SHA-256 duplicates of `references/current_model_renders_phase14c/` -> **Quarantine** |
| `audit_runs/` (`phase15_test.blend`, `phase16_test.blend`, `4` files) | 1.70 MB | 2026-10-29 | **D. REDUNDANT** | None | Exact duplicates of `original_backup/Untitled_phase14C_locked_backup.blend` (`881,642` bytes) -> **Quarantine** |
| `scratch/` (`243` files) | 74.64 MB | 2026-11-29 | **D. REDUNDANT** | None at runtime | Legacy temporary test/WAV/render dumps -> **Quarantine after review** |
| Root `Untitled.blend1`, `saki_control.log`, `godot_run.log`, `godot_interactive_run.log` | 1.24 MB | 2026-09 to 2026-11 | **D. REDUNDANT** | None (Godot/Oct logs unused by Next/FastAPI) | Stale root logs + Blender `.blend1` auto-backup -> **Quarantine** |
| `working/**/*.blend1` (`22` files across `working/` + root) | 169.61 MB | 2026-09 to 2026-11 | **D. REDUNDANT** | None | Blender automatic `.blend1` rollbacks duplicating `.blend` scenes -> **Quarantine** |
| `BACKUP_PRE_PHASE1_*` through `BACKUP_PRE_PHASE3_4_*` (10 dirs) + `backups/` | 56.21 MB | 2026-11-10 to 2026-11-20 | **C / D (Archive Snapshots)** | None (superseded by Git history & newer checkpoints) | Contain 10–12 redundant copies of `data/uploads/*` (`2.43 MB` each); keep in quarantine or archive outside workspace after approval |
| `working/phase3/`, `working/phase4/`, `working/phase5/` non-served intermediate renders & scripts (`~850 MB`) | ~850 MB | 2026-11-29 | **F. UNKNOWN / REVIEW** | Only `working/phase5/phase5c/assets/saki_avatar_phase5c.glb` is imported | Contains 100+ historical Blender sculpting PNGs/FBXs; **do not delete until user confirms which Blender milestones to archive** |
| `data/desktop_cache/` (`1,452` files) | 485.28 MB | 2026-11-29 | **E. GENERATED** | PySide6/Chromium desktop shell when running | Reproducible Chromium cache; safe to clear only when desktop app is stopped |
| `frontend/.next/` | 239.84 MB | 2026-11-29 | **E. GENERATED** | Active `next start` server | Keep while frontend is running; rebuilt by `npm run build` |
| `.pytest_cache/`, `__pycache__/` | 0.20 MB | 2026-11-29 | **E. GENERATED** | Python/pytest runtime | Safe to regenerate anytime |
| `recovery_renders/` (0 files) | 0.00 MB | 2026-10-31 | **D. REDUNDANT** | None | Empty directory -> **Safe to quarantine/remove on approval** |

**Estimated Immediate Safe Quarantine Recovery (Tier D items above)**: **~288–350 MB** immediately without touching `working/phase5c` or any active/locked asset (up to **~835 MB** if `data/desktop_cache` and old `BACKUP_PRE_*` snapshots are included after approval).
