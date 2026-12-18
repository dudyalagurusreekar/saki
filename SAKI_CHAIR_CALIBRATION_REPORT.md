# SAKI — Chair Geometry Calibration Report

## Calibrated Chair Coordinate System
Chair geometry calibration is computed per room preset in [AvatarRoomEnvironment.ts](file:///c:/Users/gurus/work/saki/frontend/src/components/avatar/AvatarRoomEnvironment.ts#L150-L185) (`CHAIR_SPEC_MAP` and `computeAnchors`), defining local seat height (`seatHeightY`), usable seat depth (`seatDepthZ`), usable seat width (`seatWidthX`), front edge (`seatFrontEdgeZLocal`), backrest inner plane (`backrestInnerZLocal`), armrest envelope (`hasArmrests`, `armrestInnerXLocal`, `armrestTopYLocal`), collision avoidance (`avoidanceRadius`), standing approach point (`approachOffsetZ`), and seated root placement (`sitRootOffsetZ`).

Room world anchor placement (`computeAnchors`):
- Veranda / Parlor (`classic_parlor`): chair position `x = 0.84, z = -0.34`, `chairYaw = -0.44` rad.
- Cozy Study (`study`): `chairModel = WoodenChair_01` calibrated at scaled dimensions below.

## Measured Runtime Calibration Parameters
Observed directly from `window.__sakiAvatarDebug.chairCalibration` in live browser verification:

| Metric | ArmChair_01 (`classic_parlor`) | WoodenChair_01 (`study`) |
|---|---:|---:|
| `chairScale` | `[0.98, 0.99, 0.74]` | `[1.08, 1.09, 1.04]` |
| `seatSurfaceCenterLocal` | `[0, 0.495, 0.0385]` | `[0, 0.4916, 0.0301]` |
| `seatHeightY` | `0.495 m` | `0.4916 m` |
| `seatDepthZ` | `0.4721 m` | `0.4327 m` |
| `seatWidthX` | `0.5096 m` | `0.5357 m` |
| `seatFrontEdgeZLocal` | `+0.2745 m` | `+0.2465 m` |
| `backrestInnerZLocal` | `-0.1976 m` | `-0.1862 m` |
| `hasArmrests` | `true` | `false` |
| `armrestInnerXLocal` | `0.2548 m` | `0 m` |
| `armrestTopYLocal` | `0.6732 m` | `0 m` |
| `chairForwardLocal` | `[0, 0, 1]` | `[0, 0, 1]` |
| `avoidanceRadius` | `0.52 m` | `0.38 m` |
| `sitRootOffsetZ` | `0.244 m` | `0.216 m` |
| `approachOffsetZ` | `0.46 m` | `0.42 m` |

## Avatar-to-Chair Relationship
- **Vertical Grounding**: `SAKI_sit_idle` keeps `SANDALS_Saki` bottom bounds at `z_min = -0.009 m` (`top = +0.077 m`) in Blender coordinates (`y ~ 0.018 m` ankle/toes in Three.js `CTRL_foot_ik_L/R`), while placing seated thigh/kurti cushion bottom at `0.500 m` (leggings) / `0.506 m` (kurti), matching the `0.495 m` `ArmChair_01` cushion crest and clearing `0.4916 m` `WoodenChair_01` seat surface cleanly.
- **Armrest & Backrest Clearances (Blender Multi-Frame Audit)**:
  - Left hand to `ArmChair_01`: `21.76 cm` minimum gap
  - Right hand to `ArmChair_01`: `21.45 cm` minimum gap
  - `WoodenChair_01` hand minimum gap: `21.41 cm` (L) / `20.19 cm` (R)
  - Minimum walk distance to chair center during approach (`ArmChair_01` browser run): `0.4215 m`.
