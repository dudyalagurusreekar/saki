# SAKI — Chair Interaction Audit

## Scope
Audited the end-to-end chair sitting, seated idle/speaking, standing, and transition system across the Saki frontend controller, scene geometry, rig keyframes, and GLB assets without modifying production `frontend/public/models/saki_avatar.glb` (`SHA-256 = E3B051D149C87DB5665450CD091DCACA7A0EDFCF1AA00E3BE1A026A4B1E2F74A`).

## Inspected Components
- `frontend/src/components/avatar/types.ts` (`ChairPostureState`, `ChairGeometryCalibration`, `EnvironmentInteractionAnchors`)
- `frontend/src/components/avatar/ChairPostureStateMachine.ts` (`ChairPostureStateMachine`, `ALLOWED_CHAIR_TRANSITIONS`, `buildChairSafePath`, `computeSitDownRootFraction`, `computeStandUpRootFraction`)
- `frontend/src/components/avatar/AvatarRoomEnvironment.ts` (`ROOM_STYLE_MAP`, `CHAIR_SPEC_MAP`, `computeAnchors`)
- `frontend/src/components/avatar/AvatarAnimationController.ts` (`AvatarAnimationController`, `SAKI_ANIMATION_REGISTRY`, `setChairState`, `playAtTime`, `applySeatedSpeakingLayer`, `restoreSeatedSpeakingLayer`)
- `frontend/src/components/avatar/SakiAvatarViewport.tsx` (chair state tick loop, `Seated_Skirt_Fold` influence blending, `requestSit` / `requestStand` choreography, debug hooks)
- Blender rig & actions (`SAKI_RIG`, `SAKI_sit_down`, `SAKI_sit_idle`, `SAKI_stand_up`, `SAKI_walk`, `SAKI_walk_stop`, `SAKI_turning`, `KURTI_Saki` shape key `Seated_Skirt_Fold`)

## Root Causes Identified
1. **Unscaled Chair Depth & Floating Perception**: Unscaled `ArmChair_01` seat depth exceeded Saki's femur length (~0.278 m), causing misalignment between pelvic root placement (`sitRootOffsetZ`) and the backrest/cushion crest, producing visible seat float or rear calf proximity in earlier builds.
2. **Stale Pre-Rebuild Running Server / Bundle**: Previously running Saki instances on ports `3000`/`8000` served stale GLB/bundle versions showing floating posture and lap separation (`WSAEADDRINUSE` during live probe before isolated port verification).
3. **Seated Kurti Drape & Hip Side-Slit Artifacts**:
   - Earlier `surf_front_y` pushing lifted the front kurti edge outward (`Y = -0.21`), creating a lap tenting gap and exposing upper thigh/groin skin (`M_Saki_BodySkin`) during seated and mid-stand frames.
   - Aggressive front-only forward shifting across the side seam (`bco.y` near `0`) pried open a small side-slit triangle over the hip visible in side profile on armless `WoodenChair_01`.
4. **Seated Hand Pronation**: Earlier `make_hand_quat` Euler signs (`+76°` / `-76°` around hand Y) supinated both palms upward instead of resting naturally palm-down over the thighs.
5. **State Machine & Additive Layer Safeguards Verified**:
   - `ChairPostureStateMachine` enforces valid transitions (`STANDING -> APPROACHING_CHAIR -> ALIGNING_WITH_CHAIR -> SITTING_DOWN -> SEATED_IDLE / SEATED_SPEAKING -> PREPARING_TO_STAND -> STANDING_UP -> LEAVING_CHAIR -> STANDING`) plus mid-approach and mid-sit/mid-stand reversals (`reverseTimeFrac`).
   - `buildChairSafePath` routes around `avoidanceRadius` so Saki walks to `approachOffsetZ` in front of the chair without walking through the chair mesh.
   - `AvatarAnimationController.restoreSeatedSpeakingLayer()` / `applySeatedSpeakingLayer()` isolates additive chest, forearm, and hand conversational inflection to upper body only while keeping `DEF_hips` and lower-body bones locked.
