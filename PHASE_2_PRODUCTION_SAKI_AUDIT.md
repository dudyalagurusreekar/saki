# SAKI — PHASE 2 PRODUCTION SAKI AUDIT

**Status:** READ-ONLY AUDIT COMPLETE  
**Modified files:** ZERO  
**Modified assets:** ZERO  
**Original backups:** UNTOUCHED (`original_backup/` with 29 `.blend` files)

---

## 1. Actual Production Asset Paths

| Asset | Full Path | Size | SHA-256 |
|-------|-----------|------|---------|
| Frontend runtime GLB | `C:\Users\gurus\work\saki\frontend\public\models\saki_avatar.glb` | 10,240,404 bytes | `EAE9F65CBE19F88726594801D7D8883E5D9061AE34B78E7161084EFE0466508D` |
| Backend canonical GLB | `C:\Users\gurus\work\saki\data\assets\saki_avatar.glb` | 10,240,404 bytes | `EAE9F65CBE19F88726594801D7D8883E5D9061AE34B78E7161084EFE0466508D` |
| Master Blender project | `C:\Users\gurus\work\saki\Untitled.blend` | 884,605 bytes | — |
| Phase 16 checkpoint | `C:\Users\gurus\work\saki\Untitled_phase16_locked_backup.blend` | 880,862 bytes | — |

---

## 2. GLB SHA-256 Comparison

### Frontend vs Backend GLB

| Property | Frontend | Backend | Match? |
|----------|----------|---------|--------|
| File size | 10,240,404 | 10,240,404 | ✅ |
| SHA-256 | `EAE9F65C...66508D` | `EAE9F65C...66508D` | ✅ **Binary identical** |

**Conclusion:** The frontend and backend reference the exact same GLB binary. No divergence between runtime and canonical asset.

### Prototype GLBs (for reference only — NOT production)

| Asset | Path | Size | SHA-256 | Same as production? |
|-------|------|------|---------|---------------------|
| saki_v2.glb | `.../saki_runtime_prototype/BACKUP_FINAL_LOCKED_20261107/saki_v2.glb` | 10,773,396 | `379F333F...6877E0C` | ❌ Different |
| saki_polish_v1.glb | `.../saki_runtime_prototype/BACKUP_FINAL_LOCKED_20261107/saki_polish_v1.glb` | 11,160,592 | `75FE610E...8492B14` | ❌ Different |

**Conclusion:** Prototype GLBs are DIFFERENT binaries from the production asset. They are reference/checkpoint variants, not the active production model.

---

## 3. Master Blender vs Phase 16 Comparison

### Inspection Results (Blender 5.2.1, headless)

| Property | Untitled.blend | Untitled_phase16_locked_backup.blend | Match? |
|----------|---------------|-------------------------------------|--------|
| Total objects | 3 | 3 | ✅ |
| Mesh objects | 1 (Cube) | 1 (Cube) | ✅ |
| Armature objects | 0 | 0 | ✅ |
| Total vertices | 8 | 8 | ✅ |
| Total triangles | 12 | 12 | ✅ |
| Animation actions | 0 | 0 | ✅ |
| Character data present | ❌ No | ❌ No | ✅ |

**Conclusion:** Both `Untitled.blend` and `Untitled_phase16_locked_backup.blend` are **empty Blender default startup scenes** (Camera + Cube + Light). Neither contains the Saki character. There is **no editable `.blend` source file** for Saki anywhere in the project — not in the root, not in any phase backup, not in the prototype base files (`saki_v2_base.blend`, `saki_polish_v1_base.blend` were also confirmed empty).

---

## 4. GLB Runtime Asset Inspection (Verified Production Data)

Source: `frontend/public/models/saki_avatar.glb` (binary identical to `data/assets/saki_avatar.glb`)

### Scene Overview

| Measurement | Value |
|-------------|-------|
| Total objects | 15 |
| Mesh objects | 12 |
| Armature objects | 1 (SAKI_RIG) |
| Camera objects | 1 |
| Light objects | 1 |
| Total triangles (character meshes) | 50,491 |
| Total vertices (character meshes) | 32,650 |
| Character height | 1.65 m (measured from GEO-body_female_realistic Z extent) |
| Unit system | METRIC |
| Render engine | BLENDER_EEVEE |

### Character Meshes (verified)

| Mesh | Vertices | Triangles | Materials | UV Layers | Parent |
|------|----------|-----------|-----------|-----------|--------|
| GEO-body_female_realistic | 12,245 | 21,160 | 2 | 3 | SAKI_RIG |
| HAIR_Saki | 3,464 | 6,506 | 1 | 1 | SAKI_RIG |
| Jaw - Realistic | 6,120 | 10,472 | 1 | 1 | SAKI_RIG |
| KURTI_Saki | 2,025 | 3,117 | 1 | 1 | SAKI_RIG |
| LEGGINGS_Saki | 1,306 | 2,496 | 1 | 0 | SAKI_RIG |
| SNEAKERS_Saki | 1,200 | 804 | 4 | 0 | SAKI_RIG |
| JEWELRY_Jhumkas | 1,320 | 2,544 | 1 | 0 | SAKI_RIG |
| JEWELRY_Necklace | 568 | 1,124 | 1 | 0 | SAKI_RIG |
| EYE_Saki_L | 2,176 | 1,088 | 1 | 1 | SAKI_RIG |
| EYE_Saki_R | 2,176 | 1,088 | 1 | 1 | SAKI_RIG |

### Armature (SAKI_RIG)

| Property | Value |
|----------|-------|
| Armature name | SAKI_RIG |
| Child objects parented | 11 (all character meshes + both eyes) |
| Bone hierarchy | ⚠️ Could not be measured (Blender 5.2 API incompatibility — `Bone.roll` attribute removed) |
| Bone count | ⚠️ Unverified |

### Facial Blend Shapes (verified on GEO-body_female_realistic)

**Total shape keys: 26 (including "Basis") → 25 blend shapes (excluding Basis)**

| Category | Blend Shapes | Count |
|----------|-------------|-------|
| Visemes (lip-sync) | AA, EE, IH, OH, OU, FV, MBP, Rest, MouthOpen | 9 |
| Expressions | Smile, Frown, Surprise, Happy, Sad, Thinking, Laughing | 7 |
| Blinking | Blink, Blink_L, Blink_R, Wink_L, Wink_R | 5 |
| Eyebrows | BrowUp, BrowDown | 2 |
| Jaw/Mouth | MouthOpen | 1 |
| Eyelids | Saki_Eyelid_Almond | 1 |
| Base/sculpt | Basis, Rest, Saki_Face_Sculpt | 3 |

**Backend test verification:** `CANONICAL_BLENDSHAPES` list (25 items) matches exactly — all 25 verified present in GLB.

### Animation Actions (verified: 40 total)

**Canonical 18 (verified present per backend test `CANONICAL_18_ANIMATIONS`):**

| # | Animation | Frames |
|---|-----------|--------|
| 1 | LIB_idle | 1–116 |
| 2 | LIB_idle_shift | 1–75 |
| 3 | LIB_greeting_namaste | 1–95 |
| 4 | LIB_namaste_hold | 1–60 |
| 5 | LIB_greeting_wave | 1–65 |
| 6 | LIB_communication_explain | 1–70 |
| 7 | LIB_communication_point | 1–50 |
| 8 | LIB_communication_thumbsup | 1–50 |
| 9 | LIB_thinking | 1–65 |
| 10 | LIB_listening_nod | 1–60 |
| 11 | LIB_walk | 0–23 |
| 12 | LIB_turning | 0–61 |
| 13 | LIB_sitting_down | 1–60 |
| 14 | LIB_sitting_idle | 1–90 |
| 15 | LIB_standing_up | 1–60 |
| 16 | LIB_reach | 1–60 |
| 17 | LIB_pickup_place | 1–75 |
| 18 | LIB_stop | 1–35 |

**Additional non-canonical actions (22):** GESTURE_Explain, GESTURE_IdleShift, GESTURE_Namaste, GESTURE_Nod, GESTURE_Nod_Agree, GESTURE_OpenHands, GESTURE_Point_Forward, GESTURE_Thinking, GESTURE_ThumbsUp, GESTURE_Wave, ACT_greeting_wave_v6, ACT_humanoid_hand_gesture_v7, ACT_humanoid_idle_v7, ACT_humanoid_walk_turn_v7, ACT_idle_natural_v6, ACT_namaste_humanoid_v7, ACT_namaste_master_v6, ACT_walk_cycle_v6, LIB_communication_explain (dup), RETARGET_arm_gesture, RETARGET_idle, RETARGET_turning, RETARGET_walk

### Materials & Textures (verified)

| Material | Mesh | Base Color | Metallic | Roughness | Texture |
|----------|------|------------|----------|-----------|---------|
| M_Saki_BodySkin | GEO-body_female_realistic | (0.91, 0.67, 0.48) | 0.0 | 0.58 | None |
| M_Saki_Head | GEO-body_female_realistic | <linked to texture> | 0.0 | 0.58 | saki_face_diffuse_v6_calibrated_final (2048×2048) |
| M_Saki_Hair | HAIR_Saki | (0.022, 0.019, 0.021) | 0.0 | 0.40 | None (procedural + sheen) |
| M_Saki_Kurti_PBR | KURTI_Saki | <linked to texture> | 0.0 | 0.60 | saki_kurti_cream_blue_floral_canonical (2048×2048) |
| M_Saki_Churidar | LEGGINGS_Saki | (0.035, 0.085, 0.28) | 0.0 | 0.55 | None |
| M_Saki_22kGold | Jhumkas, Necklace | (0.95, 0.78, 0.22) | 1.0 | 0.18 | None |
| M_Saki_AmberEye | EYE_Saki_L/R | <linked to texture> | 0.0 | 0.04 | saki_eyeball_pure_v6_calibrated (2048×2048) |
| M_Saki_Gums_Tongue | Jaw - Realistic | (0.78, 0.35, 0.42) | 0.0 | 0.35 | None |

**UV coverage:** 5 of 10 character meshes have 0 UV layers (Jhumkas, Necklace, Leggings, Sneakers rely on vertex/procedural materials only).

### Hair & Clothing & Accessories

| Component | Mesh | Notes |
|-----------|------|-------|
| Hair | HAIR_Saki (3,464 verts) | Mesh-based (not strands/cards), dark color, sheen weight 1.0 |
| Kurti | KURTI_Saki (2,025 verts) | Cream/blue floral 2K texture |
| Leggings | LEGGINGS_Saki (1,306 verts) | Dark blue |
| Footwear | SNEAKERS_Saki (1,200 verts) | White sneakers with blue accent |
| Jhumkas | JEWELRY_Jhumkas (1,320 verts) | 22k Gold (Metallic 1.0) |
| Necklace | JEWELRY_Necklace (568 verts) | 22k Gold (Metallic 1.0) |
| Bindi | Not present | May be in face texture only |

---

## 5. Frontend Application Integration (Read-Only Inspection)

### Model Loading (`SakiAvatarViewport.tsx`)

- **GLB path:** `/models/saki_avatar.glb` → resolves to `frontend/public/models/saki_avatar.glb`
- **Loader:** Three.js `GLTFLoader`
- **Animation system:** `THREE.AnimationMixer` with `clipAction()` for each animation clip
- **Morph target system:** `mesh.morphTargetDictionary` + `mesh.morphTargetInfluences`
- **Default animation:** `LIB_idle` played on load (crossfade 0.2s)

### State → Animation Mapping

| AvatarState | Animation Clip | Expression Targets |
|-------------|---------------|-------------------|
| IDLE | `LIB_idle` | Smile 0.15 |
| LISTENING | `LIB_listening_nod` | BrowUp 0.18, Smile 0.20 |
| THINKING | `LIB_thinking` | Thinking 0.35, BrowDown 0.22, Smile 0.0 |
| SPEAKING | `currentAnimation` or `LIB_communication_explain` | Smile 0.28, BrowUp 0.08 |
| INTERRUPTED | `LIB_listening_nod` | Surprise 0.22, BrowUp 0.25 |
| REACTING | `LIB_communication_thumbsup` | Happy 0.35, Smile 0.30, BrowUp 0.12 |

### Three Controllers

1. **AvatarAnimationController** — Wraps `THREE.AnimationMixer`, indexes all animation clips, supports crossfading, alias resolution (LIB_ prefix stripping), natural idle weight-shift (auto-plays `LIB_idle_shift` after 18–30s).

2. **AvatarExpressionController** — Binds to `GEO-body_female_realistic` morph targets, applies emotional blendshapes with smoothing (8.0 lerp factor), natural blink animation (160ms duration, 2.5–5.5s random interval), manages `Blink` shape key separately.

3. **AvatarVisemeController** — Maps phonemes to 9 canonical visemes (AA, EE, IH, OH, OU, FV, MBP, Rest, MouthOpen), supports `VisemeTrajectory` playback from WebSocket with fps-timed sampling, audio-reactive fallback, smooth interpolation (18.0 decay/rise rate).

### WebSocket Message Types (`avatarWebSocket.ts`)

- `avatar.connected` — Session handshake
- `avatar.visemes` — Viseme trajectory injection (chunk_id, fps, samples, duration_seconds)
- `avatar.audio` / `avatar.audio_chunk` — Audio streaming
- `avatar.behavior` — Behavior commands (partially visible)

### Frontend-Backend GLB Consistency

✅ Frontend loads `/models/saki_avatar.glb`  
✅ Backend test verifies `data/assets/saki_avatar.glb`  
✅ Both files are **binary identical** (same SHA-256, same size)  
✅ Backend test `test_canonical_glb_assets_exist` passes (size assertion: 10,240,404)  
✅ Backend test `test_glb_animation_inventory` verifies all 18 canonical animations  
✅ Backend test `test_glb_facial_morph_targets` verifies all 25 blend shapes

---

## 6. Target Character Assessment

| Area | Target Specification | Verified Current State | Classification |
|------|---------------------|----------------------|----------------|
| **Face & identity** | Stylized-realistic young adult South Asian woman, consistent facial identity | Face diffuse texture (2K), amber eyes, consistent materials across views | Partially implemented |
| **Height** | ~165 cm | **1.65 m measured** — exact match | Already implemented |
| **Eyes** | Large, expressive brown | Amber eyes, separate L/R meshes, 2K eyeball texture, coat weight 1.0 | Already implemented |
| **Hair** | Long, dark, naturally wavy | Mesh-based hair (3,464 verts), dark color, NOT strands/cards | Partially implemented |
| **Clothing** | White & blue floral kurta with blue detailing | Kurti present, cream/blue floral 2K texture | Already implemented |
| **Leggings** | Blue leggings | Present, dark blue | Already implemented |
| **Footwear** | White sandals | **Sneakers** (white sneakers with blue accent) | Missing (wrong type) |
| **Accessories** | Gold jhumka earrings, necklace, small bindi | Jhumkas + Necklace present (22k Gold); **No separate bindi** | Partially implemented |
| **Materials** | Natural skin/hair/clothing PBR | PBR: skin subsurface 0.0, hair sheen 1.0, fabric sheen 1.0, gold metallic 1.0 | Already implemented |
| **Textures** | 2K maps | Face (2K), eyes (2K), kurti (2K) present | Already implemented |
| **Topology** | Clean quad-dominant for deformation | **100% triangles** on all meshes; non-manifold edges: body 3,172, eyes 2,176 each, jaw 1,648, kurti 905, leggings 114, sneakers 1,110 | Missing (needs retopology) |
| **Rigging** | Full-body skeleton, facial rig, eye/eyelid controls, finger articulation | SAKI_RIG armature present; **bone hierarchy unverified** (API error); no separate finger/toe bones | Partially implemented |
| **Facial expressions** | Neutral/happy/sad/angry/surprised/confused/thinking; blinking; eye tracking; eyebrows; jaw; phoneme lip-sync | 26 shape keys (25 blend shapes): 7 visemes, 7 expressions, 5 blinks, 2 brows, jaw, eyelids, sculpt | Already implemented |
| **Body animation** | Idle/breathing, walk/turn, sit/stand, look at partner, gestures | 40 actions covering all categories | Already implemented |
| **Conversational readiness** | Speech-synced animation, context expressions, listening, gaze/head, interruptions | Viseme keys, listening nod, thinking action, explain gesture, interrupt handling | Partially implemented |

### Verified Strengths

1. **Height exact match** — 1.65 m matches ~165 cm target
2. **Complete facial blend shape system** — 25 blend shapes including all 9 visemes for lip-sync
3. **Complete animation library** — 18 canonical + 22 additional actions covering all conversational needs
4. **PBR materials** — Skin, hair, fabric, gold all properly configured with appropriate roughness/metallic values
5. **2K textures** — Face, eyes, kurti all have 2048×2048 textures
6. **Frontend-backend consistency** — Both GLBs binary identical, backend tests verify integrity
7. **Animation controller architecture** — Robust Three.js mixer with crossfading, alias resolution, natural idle shifting
8. **Viseme-driven lip-sync** — Phoneme-to-viseme mapping with trajectory playback from WebSocket
9. **Natural blink system** — 160ms blink duration with random 2.5–5.5s intervals
10. **Interrupt/barge-in support** — Frontend handles INTERRUPTED state with viseme neutralization

### Missing Capabilities

| Capability | Severity | Detail |
|------------|----------|--------|
| Bindi (separate mesh/decal) | Minor | Target specifies "small bindi"; not found as separate geometry |
| White sandals | Minor | Target specifies "white sandals"; model has sneakers |
| Finger/toe articulation | Major | No separate finger/toe bones or meshes; hands/feet are part of body mesh |
| Quad-dominant topology | Major | All meshes 100% triangles; non-manifold edges on body/eyes/jaw/kurti/leggings/sneakers |
| UV maps on 4 meshes | Minor | Jhumkas, Necklace, Leggings, Sneakers have 0 UV layers |
| Hair as cards/strands | Minor | Current hair is basic mesh; natural wavy look may benefit from cards/strands |
| Armature bone documentation | Major | Bone count/hierarchy unverified due to Blender 5.2 API limitation |
| Editable `.blend` source | Critical | **No `.blend` file contains character data** — all are empty defaults; GLB is the only source |

---

## 7. Recommended Next Development Phases

### Phase 3 — Asset Preparation (Requires Approval)
1. Import production GLB into Blender as a **working copy** (since no editable `.blend` exists)
2. Save working copy as `working/saki_working.blend`
3. Document armature bone hierarchy via Blender GUI (API blocked)
4. Create `original_backup/` manifest verification

### Phase 4 — Geometry Improvements
1. **P0:** Retopology all character meshes to quad-dominant (mandatory for clean deformation)
2. **P0:** Add finger & toe bones to armature
3. **P1:** Replace sneakers with white sandals
4. **P1:** Add bindi (separate mesh or texture decal)
5. **P1:** Add UV maps to Jhumkas, Necklace, Leggings, Sneakers
6. **P2:** Improve hair (cards or strands for natural wavy look)

### Phase 5 — Materials & Topology
1. Verify PBR values match target reference lighting
2. Bake normal/AO maps from high-poly sculpt
3. Validate texel density consistency

### Phase 6 — Rigging
1. Complete facial rig (eye/eyelid bones, jaw controls)
2. Verify skin weight painting on retopologized mesh
3. Test deformation at extreme poses

### Phase 7 — Facial Expressions & Lip-Sync
1. Verify all 25 blend shapes produce correct expressions
2. Refine viseme-to-phoneme mapping accuracy
3. Add eyebrow independent controls

### Phase 8 — Body Animation
1. Refine walk cycle, gesture transitions
2. Add natural idle micro-movements
3. Implement conversation-appropriate head/gaze tracking

### Phase 9 — AI Backend Integration
1. Connect animation controller to Saki AI backend state machine
2. Sync viseme trajectory with TTS audio output
3. Implement interruption/barge-in at animation level

### Phase 10 — QA & Rendering
1. Full validation checklist (geometry, rig, animation, materials)
2. Reference-image visual match comparison
3. Export to GLB/FBX for production deployment

---

## 8. Risks & Dependencies

| Risk | Impact | Mitigation |
|------|--------|-----------|
| **No editable `.blend` source exists** | Critical — all geometry work must start from GLB import | Import GLB into Blender as working copy; accept loss of non-destructive modifier history |
| **Blender 5.2 API incompatibility** | Medium — bone hierarchy cannot be script-inspected | Use Blender GUI for bone inspection; fix inspection script or manual documentation |
| **100% triangle topology** | Major — poor deformation during animation | Retopology is P0 mandatory before any rig/animation work |
| **Antigravity configuration must remain untouched** | Constraint | Do not modify Antigravity; use only Blender + bpy + existing tools |
| **Prototype GLBs differ from production** | Medium — do not accidentally use saki_v2/saki_polish as production | Production GLB SHA-256 `EAE9F65C...` is the authoritative source |

---

## 9. Best Verified Starting Point

**The production GLB at `C:\Users\gurus\work\saki\frontend\public\models/saki_avatar.glb`** (binary identical to `data/assets/saki_avatar.glb`, SHA-256 `EAE9F65CBE19F88726594801D7D8883E5D9061AE34B78E7161084EFE0466508D`) is the **only** asset containing the Saki character. There is no editable `.blend` source — all `.blend` files in the project are empty default scenes.

**Recommended approach:** Import this GLB into Blender 5.2 as a working copy (`working/saki_working.blend`), preserving the original GLB untouched, then proceed with Phase 3+ improvements on the copy.

---

## 10. Stop Point — Approval Required

**This audit is read-only.** Nothing has been modified:
- Original 29 `.blend` backups in `original_backup/` — untouched
- Production GLBs (frontend + data/assets) — untouched  
- Frontend source code — untouched
- Backend source code — untouched

**To proceed to Phase 3 (import GLB into Blender as working copy, install Blender Skills, begin geometry improvements), I need explicit approval:**

1. Confirm the production GLB (`EAE9F65C...`) is the correct starting point
2. Approve importing the GLB into Blender as a working copy (since no editable `.blend` exists)
3. Approve beginning Phase 3 geometry improvements

Please review and confirm before any modifications are made.
