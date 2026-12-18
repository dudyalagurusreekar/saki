# SAKI — Sitting Animation & Mesh Repair Report

## Modified Candidate Assets & Scripts
- Repair & export script: [repair_chair_sitting_assets.py](file:///c:/Users/gurus/work/saki/working/repair_chair_sitting_assets.py)
- Candidate checkpoint blend: `working/blender_expansion/checkpoints/saki_expansion_visual_fix.blend`
- Exported candidate runtime model: [saki_avatar_candidate.glb](file:///c:/Users/gurus/work/saki/frontend/public/models/saki_avatar_candidate.glb) (`SHA-256 = 1FC123E0DEF78B9D0C74A4A204C62516247CF13FD251C93C5065230B2FCABC3B`)
- Production GLB invariant check: [saki_avatar.glb](file:///c:/Users/gurus/work/saki/frontend/public/models/saki_avatar.glb) verified untouched (`SHA-256 = E3B051D149C87DB5665450CD091DCACA7A0EDFCF1AA00E3BE1A026A4B1E2F74A`).

## Summary of Fixes Implemented
1. **Clean Seam-Matched Action Rebuilds (`SAKI_sit_idle`, `SAKI_sit_down`, `SAKI_stand_up`, `LIB_sitting_idle`)**:
   - Rebuilt from clean baseline frames in `saki_expansion_working.blend` using `quat_shortest` continuity (`zero quaternion flips`).
   - Exact loop seam on `SAKI_sit_idle` (`frames 1..96`, `f=1 == f=96`) with rock-solid lower body (`DEF_hips`, `DEF_thigh_L/R`, `DEF_shin_L/R`, `DEF_foot_L/R`, `DEF_toes_L/R`) and subtle chest breathing (`DEF_spine_01`, `DEF_chest`) + micro head motion (`DEF_head`).
   - Exact transition seams: `SAKI_sit_down` (`f=1 == SAKI_idle_breathing f=1`, `f=60 == SAKI_sit_idle f=1`) and `SAKI_stand_up` (`f=1 == SAKI_sit_idle f=1`, `f=60 == SAKI_idle_breathing f=1`).
   - Modest thigh adduction (`DEG_THIGH = -4.5°` around local `+/-Z`) yielding `3.71 cm` inner knee gap with zero self-intersection.
2. **Palm-Down Lap Hand Pose Solver (`solve_palm_down_hand_quat`)**:
   - Computed exact `DEF_hand_L` / `DEF_hand_R` local quaternions from the seated forearm pose frame (`rx_deg = 12°`, `ry_mag = ±20°`, `rz_mag = ±75°`) so dorsal knuckles face upward/forward and fingertips drape softly downward over each thigh, clearing both armrests and clothing without palm-up supination.
3. **Pose-Space Inverse-Skinned `Seated_Skirt_Fold` (`1511` vertices on `KURTI_Saki`)**:
   - Replaced outward `surf_front_y` tenting with C1 Laplacian-smoothed (4 passes) forward thigh apron draping (`fwd_shift = -0.122 m`), smooth hip side extension (`front_w` extended past side seam via `(0.08 - bco.y)/0.17` to seal side-slit exposure), downward knee lip drop (`lip_drop = 0.112 m`), and inverse linear-blend skinning (`S3_inv @ delta_pose`).
   - Synchronized in [SakiAvatarViewport.tsx](file:///c:/Users/gurus/work/saki/frontend/src/components/avatar/SakiAvatarViewport.tsx#L753-L769) with `ChairPostureStateMachine` sit progression (`SITTING_DOWN`, `SEATED_IDLE`, `SEATED_SPEAKING`, `PREPARING_TO_STAND`, `STANDING_UP`).

## Quantitative Blender Clearance Measurements (`task-29633`)
- `SAKI_sit_idle` (`f = 1, 24, 48, 72, 96`):
  - `DEF_hips = (+0.000, +0.135, +0.694)` across all sampled frames (`0.000` hip/leg drift)
  - `kneeGap = 3.71 cm`, `calfBackY = -0.060 m`, `sandalsZ = [-0.009, +0.077]`
  - `cushionMinZ(leg/kurti) = (0.500 / 0.506)`, `kurtiFront(Y=-0.163, Z=0.575)`
- Surface clearances at `SAKI_sit_idle f=1`:
  - Left hand: `minZ = 0.5937`, `legGap = 0.57 cm`, `kurtiGap = 3.14 cm`, `ArmChairGap = 21.76 cm`, `WoodChairGap = 21.41 cm`
  - Right hand: `minZ = 0.5940`, `legGap = 0.62 cm`, `kurtiGap = 3.06 cm`, `ArmChairGap = 21.45 cm`, `WoodChairGap = 20.19 cm`
