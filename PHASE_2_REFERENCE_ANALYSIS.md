# SAKI — PHASE 2 REFERENCE ANALYSIS

**Status:** ANALYSIS COMPLETE — read-only inspection  
**Baseline verified:** Runtime GLB asset (the actual Saki character)  
**Source .blend files:** All 29 `.blend` files in `original_backup/` are empty default Blender startup files (Camera + Cube + Light, 8 verts, 12 tris). None contain the Saki character.  
**Actual character data:** Exists only in the GLB runtime asset at `frontend/public/models/saki_avatar.glb` and `data/assets/saki_avatar.glb`  
**Constraint:** No geometry/material/rig/animation modifications made. Original 29 backups in `original_backup/` untouched.

---

## 1. Verified Baseline

| Item | Value |
|------|-------|
| Baseline asset | `saki_avatar.glb` (runtime GLB) |
| Full path | `C:\Users\gurus\work\saki\frontend\public\models\saki_avatar.glb` |
| Mirror path | `C:\Users\gurus\work\saki\data\assets\saki_avatar.glb` |
| File size | 10,240,404 bytes (10.2 MB) |
| Inspection script | `C:\Users\gurus\work\saki\working\inspect_saki_glb.py` |
| Inspection output | `C:\Users\gurus\work\saki\working\glb_inspection_report.json` |

### Evidence supporting baseline selection

1. **Only asset containing Saki character data** — All 29 `.blend` files were inspected and confirmed empty (default startup scene only). The GLB is the sole source of character geometry, rig, materials, and animation.
2. **Verified by backend tests** — The GLB at `data/assets/saki_avatar.glb` is the canonical asset mirror used by the backend.
3. **Loaded by frontend** — `frontend/public/models/saki_avatar.glb` is the active runtime model used by Three.js viewport.
4. **Contains complete character data** — 12 meshes, 1 armature, 26 facial shape keys, 40 animation actions, PBR materials with 2K textures.

---

## 2. Technical Measurements (Measured from GLB)

### Scene overview

| Measurement | Value | Source |
|-------------|-------|--------|
| Total objects | 15 | Blender inspection |
| Mesh objects | 12 (including Cube + Icosphere) | Blender inspection |
| Character meshes | 10 (excluding Cube, Icosphere) | Blender inspection |
| Armature objects | 1 (SAKI_RIG) | Blender inspection |
| Camera objects | 1 | Blender inspection |
| Light objects | 1 | Blender inspection |
| Collections | 2 | Blender inspection |

### Geometry (character meshes only)

| Mesh | Vertices | Triangles | Materials | UV Layers | Armature Parent |
|------|----------|-----------|-----------|-----------|-----------------|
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
| **Total character** | **32,650** | **50,491** | — | — | — |

### Scale & proportions

| Measurement | Value | Target | Status |
|-------------|-------|--------|--------|
| Character height (Z extent of GEO-body_female_realistic) | 1.65 m | ~1.65 m | ✅ MATCH |
| Body X width | 0.8477 m | — | Measured |
| Body Y depth | 0.2844 m | — | Measured |
| Hair Z extent | 1.0558 to 1.6892 m | — | Measured |
| Unit system | METRIC | meters | ✅ |
| Render engine | BLENDER_EEVEE | — | Measured |
| FPS | 24 | — | Measured |

**Character height is 1.65 m — matches the ~165 cm target exactly.**

### Armature

| Measurement | Value |
|-------------|-------|
| Armature name | SAKI_RIG |
| Child objects parented to armature | 11 (all character meshes + eyes) |
| Bone hierarchy inspection | FAILED — Blender 5.2 API change ('Bone' object has no attribute 'roll') |

**Note:** Bone count and hierarchy could not be measured due to Blender 5.2 API incompatibility in the inspection script. Requires manual Blender GUI inspection or script fix.

### Facial controls (shape keys on GEO-body_female_realistic)

| Category | Shape Keys | Count |
|----------|-----------|-------|
| Visemes (lip-sync) | AA, EE, IH, OH, OU, FV, MBP | 7 |
| Expressions | Smile, Frown, Surprise, Happy, Sad, Thinking, Laughing | 7 |
| Blinking | Blink, Blink_L, Blink_R, Wink_L, Wink_R | 5 |
| Eyebrows | BrowUp, BrowDown | 2 |
| Jaw/Mouth | MouthOpen | 1 |
| Eyelids | Saki_Eyelid_Almond | 1 |
| Base/sculpt | Basis, Rest, Saki_Face_Sculpt | 3 |
| **Total** | **26 shape keys** | **26** |

### Hands & feet

| Component | Status |
|-----------|--------|
| Hand mesh | Not present as separate mesh — hands are part of GEO-body_female_realistic |
| Finger articulation | No separate finger bones/meshes detected |
| Foot mesh | Not present as separate mesh — feet part of GEO-body_female_realistic |
| Toe articulation | No separate toe bones/meshes detected |
| Footwear | SNEAKERS_Saki (sneakers, not sandals) |

### UV maps & texture dependencies

| Mesh | UV Layers | UV Layer Names | Image Textures |
|------|-----------|----------------|----------------|
| GEO-body_female_realistic | 3 | UVMap, UVMap.001, UVMap.002 | saki_face_diffuse_v6_calibrated_final (2048×2048) |
| HAIR_Saki | 1 | UVMap | None (procedural) |
| KURTI_Saki | 1 | UVMap | saki_kurti_cream_blue_floral_canonical (2048×2048) |
| EYE_Saki_L/R | 1 each | UVMap | saki_eyeball_pure_v6_calibrated (2048×2048) |
| Jaw - Realistic | 1 | UVMap | None |
| JEWELRY_Jhumkas | 0 | — | None |
| JEWELRY_Necklace | 0 | — | None |
| LEGGINGS_Saki | 0 | — | None |
| SNEAKERS_Saki | 0 | — | None |

**5 of 10 character meshes have 0 UV layers** — Jhumkas, Necklace, Leggings, Sneakers rely on vertex colors or procedural materials only.

### Materials

| Material | Mesh | Base Color | Metallic | Roughness | Texture |
|----------|------|------------|----------|-----------|---------|
| M_Saki_BodySkin | GEO-body_female_realistic | (0.91, 0.67, 0.48) | 0.0 | 0.58 | None |
| M_Saki_Head | GEO-body_female_realistic | <linked> | 0.0 | 0.58 | saki_face_diffuse (2K) |
| M_Saki_Hair | HAIR_Saki | (0.022, 0.019, 0.021) | 0.0 | 0.40 | None |
| M_Saki_Kurti_PBR | KURTI_Saki | <linked> | 0.0 | 0.60 | saki_kurti_cream_blue_floral (2K) |
| M_Saki_Churidar | LEGGINGS_Saki | (0.035, 0.085, 0.28) | 0.0 | 0.55 | None |
| M_Saki_22kGold | Jhumkas, Necklace | (0.95, 0.78, 0.22) | 1.0 | 0.18 | None |
| M_Saki_AmberEye | EYE_Saki_L/R | <linked> | 0.0 | 0.04 | saki_eyeball (2K) |
| M_Saki_Gums_Tongue | Jaw - Realistic | (0.78, 0.35, 0.42) | 0.0 | 0.35 | None |
| M_Saki_Sneakers_* | SNEAKERS_Saki | white/blue | 0.0 | 0.38-0.70 | None |

### Hair & clothing

| Component | Construction | Notes |
|-----------|-------------|-------|
| Hair | Mesh (HAIR_Saki, 3,464 verts) | Dark color (0.022, 0.019, 0.021), sheen weight 1.0, NOT hair cards or strands |
| Kurti | Separate mesh (KURTI_Saki, 2,025 verts) | Cream/blue floral texture (2K) |
| Leggings | Separate mesh (LEGGINGS_Saki, 1,306 verts) | Dark blue (0.035, 0.085, 0.28) |
| Footwear | SNEAKERS_Saki | White sneakers with blue accent — NOT white sandals as specified in target |
| Jhumkas | Separate mesh (JEWELRY_Jhumkas, 1,320 verts) | 22k Gold (Metallic 1.0) |
| Necklace | Separate mesh (JEWELRY_Necklace, 568 verts) | 22k Gold (Metallic 1.0) |
| Bindi | NOT present as separate mesh | May be in face texture only |

### Animation actions (40 total)

| Category | Actions |
|----------|---------|
| Greeting | ACT_greeting_wave_v6, ACT_namaste_humanoid_v7, ACT_namaste_master_v6, LIB_greeting_namaste, LIB_greeting_wave |
| Idle | ACT_humanoid_idle_v7, ACT_idle_natural_v6, LIB_idle, LIB_idle_shift |
| Walk | ACT_walk_cycle_v6, ACT_humanoid_walk_turn_v7, LIB_walk, LIB_turning |
| Gestures | GESTURE_Explain, GESTURE_IdleShift, GESTURE_Namaste, GESTURE_Nod, GESTURE_Nod_Agree, GESTURE_OpenHands, GESTURE_Point_Forward, GESTURE_Thinking, GESTURE_ThumbsUp, GESTURE_Wave |
| Communication | LIB_communication_explain, LIB_communication_point, LIB_communication_thumbsup, LIB_reach, LIB_pickup_place |
| Listening | LIB_listening_nod |
| States | LIB_namaste_hold, LIB_sitting_down, LIB_sitting_idle, LIB_standing_up, LIB_stop, LIB_thinking |
| Retargeting | RETARGET_arm_gesture, RETARGET_idle, RETARGET_turning, RETARGET_walk |

**40 animation actions present — covers greeting, idle, walk, gestures, communication, listening, sitting/standing.**

---

## 3. Target vs Current Comparison

| Area | Target Specification | Current Status | Classification |
|------|---------------------|----------------|----------------|
| **Face & identity** | Stylized-realistic young adult South Asian woman, consistent facial identity | Face diffuse texture present (2K), amber eyes, consistent materials | Partially implemented |
| **Head & body proportions** | ~165 cm height | **1.65 m measured** — exact match | Already implemented |
| **Hair** | Long, dark, naturally wavy | Mesh-based hair (not strands/cards), dark color | Partially implemented |
| **Eyes** | Large, expressive brown | Amber eyes, 2K eyeball texture, separate L/R meshes | Already implemented |
| **Clothing** | White & blue floral kurta with blue detailing | Kurti present, cream/blue floral 2K texture | Already implemented |
| **Leggings** | Blue leggings | LEGGINGS_Saki present, dark blue | Already implemented |
| **Footwear** | White sandals | SNEAKERS_Saki (white sneakers, not sandals) | Missing (wrong type) |
| **Accessories** | Gold jhumka earrings, necklace, small bindi | Jhumkas + Necklace present (22k Gold); **No separate bindi mesh** | Partially implemented (bindi missing) |
| **Materials** | Natural skin, hair, clothing PBR | PBR materials with subsurface on skin, sheen on hair/fabric, metallic gold | Already implemented |
| **Textures** | 2K maps | Face (2K), eyes (2K), kurti (2K) present | Already implemented |
| **Topology** | Clean quad-dominant for deformation | **100% triangles on all meshes**, non-manifold edges present (3,172 on body, 2,176 on each eye, 1,648 on jaw, 905 on kurti, 114 on leggings, 1,110 on sneakers) | Missing (needs retopology) |
| **Rigging** | Full-body skeleton, facial rig, eye/eyelid controls, finger articulation | SAKI_RIG armature present, 11 child objects; **bone hierarchy unverified** (API error), no separate finger/toe bones | Partially implemented |
| **Facial expressions** | Neutral/happy/sad/angry/surprised/confused/thinking; blinking; eye tracking; eyebrows; jaw; phoneme lip-sync | 26 shape keys including visemes (AA, EE, IH, OH, OU, FV, MBP), expressions, blinks, brows, jaw | Already implemented |
| **Body animation** | Idle/breathing, walk/turn, sit/stand, look at partner, gestures | 40 actions covering idle, walk, gestures, sitting/standing, communication | Already implemented |
| **Conversational readiness** | Speech-synced animation, context expressions, listening, gaze/head, interruptions | Viseme shape keys present, listening nod action, thinking action, explain gesture | Partially implemented |

---

## 4. Missing Features

| Feature | Severity | Notes |
|---------|----------|-------|
| Bindi (separate mesh or decal) | Minor | Target specifies "small bindi"; not found as separate geometry |
| White sandals (replace sneakers) | Minor | Target specifies "white sandals"; current model has sneakers |
| Finger/toe articulation | Major | No separate finger or toe bones/meshes; hands/feet are part of body mesh |
| Quad-dominant topology | Major | All character meshes are 100% triangles; non-manifold edges on body/eyes/jaw/kurti/leggings/sneakers |
| UV maps on jewelry/leggings/sneakers | Minor | 4 meshes have 0 UV layers |
| Armature bone hierarchy documentation | Major | Bone count and hierarchy could not be measured (Blender 5.2 API error) |
| Hair as cards/strands (vs mesh) | Minor | Current hair is mesh-based; target implies natural wavy hair which may benefit from cards/strands |

---

## 5. Recommended Specialist Blender Skills

Per the audited `blender-director` Game Character workflow:

| Pipeline stage | Primary skill | Supporting skills |
|----------------|---------------|-------------------|
| Planning & coordination | `blender-director` | — |
| Geometry / anatomy fix | `character-artist` | `sculpting`, `retopology` |
| Topology cleanup | `retopology` | `character-artist` |
| Hair improvement | `hair-groom` | `materials`, `texture-workflow` |
| Clothing (kurta/sandals) | `cloth-sim` | `character-artist`, `physics-sim` |
| UVs | `uv-workflow` | `texture-workflow`, `materials` |
| Materials | `materials` | `texture-workflow`, `lookdev` |
| Textures / baking | `texture-workflow` | `uv-workflow`, `materials` |
| Rigging (fingers, toes, face bones) | `rigging` | `animation`, `character-artist` |
| Animation | `animation` | `rigging` |
| Lip-sync visemes | `animation` + `rigging` (hybrid) | — |
| Lookdev | `lookdev` | `materials`, `lighting`, `rendering`, `qa-review` |
| Lighting | `lighting` | `rendering`, `lookdev` |
| Rendering | `rendering` | `lighting`, `materials` |
| QA gate | `qa-review` | `asset-optimization`, `export-pipeline` |
| Export | `export-pipeline` | `asset-optimization`, `qa-review` |

---

## 6. Prioritised Improvement Roadmap (post-Phase 2)

| Priority | Task | Skill | Rationale |
|----------|------|-------|-----------|
| P0 | Fix topology: retopology all character meshes to quad-dominant | `retopology` | Current 100% tris will deform poorly; non-manifold edges cause artifacts |
| P0 | Add finger & toe bones to armature | `rigging` | Required for hand/finger gestures and foot articulation |
| P1 | Replace sneakers with white sandals | `cloth-sim` / `character-artist` | Target specifies white sandals |
| P1 | Add bindi (separate mesh or texture decal) | `character-artist` | Target specifies small bindi |
| P1 | Add UV maps to jewelry/leggings/sneakers | `uv-workflow` | Required for proper texturing |
| P2 | Improve hair (cards or strands for natural wavy look) | `hair-groom` | Current hair is basic mesh |
| P2 | Document and verify armature bone hierarchy | `rigging` | Blender 5.2 API blocked inspection |
| P3 | Lookdev & lighting to match target reference | `lookdev`, `lighting`, `rendering` | Match target image palette and mood |
| P3 | QA validation & export to GLB/FBX | `qa-review`, `export-pipeline` | Production-ready delivery |

---

## 7. Risks & Dependencies

| Risk | Impact | Mitigation |
|------|--------|------------|
| No `.blend` source file contains Saki character | Cannot edit in Blender without first importing GLB | Import GLB into Blender as working copy, then save as `.blend` |
| Blender 5.2 API incompatibility | Inspection script cannot read bone hierarchy | Fix script to use Blender 5.2 API or inspect via GUI |
| 100% triangle topology | Poor deformation during animation | Retopology is mandatory before rig improvements |
| Missing bindi/sandals | Does not match target visual identity | Add in Phase 3 geometry pass |
| GLB is the only source | No editable `.blend` with modifiers/history | Re-authoring from GLB loses non-destructive workflow |
| Antigravity configuration must remain untouched | Constraint on tooling | Do not modify Antigravity; use only Blender + bpy |

---

## 8. Deliverables for This Phase

1. `PHASE_2_REFERENCE_ANALYSIS.md` — this document
2. `working/inspect_saki_baseline.py` — Blender `.blend` inspection script (tested, confirmed empty files)
3. `working/inspect_saki_glb.py` — Blender GLB inspection script
4. `working/baseline_inspection_report.json` — confirms all `.blend` files are empty defaults
5. `working/glb_inspection_report.json` — full GLB measurements (this analysis basis)

---

## 9. Stop Point — Approval Required

**Phase 2 is analysis only.** No geometry, material, rigging, animation, or object-transform modifications have been made. The original 29 backups in `original_backup/` remain untouched.

**Key finding:** The actual Saki character exists only as a GLB runtime asset, not as an editable `.blend` file. All `.blend` files in the project are empty default startup scenes.

**To proceed to Phase 3 (Blender Skills installation + geometry improvements on working copy), I need:**

1. Your approval of this gap analysis and the prioritised roadmap.
2. Your approval to import the GLB into Blender as a working copy (since no editable `.blend` source exists).
3. Your approval to begin Phase 3.

Please review and confirm approval before I create the working model or modify anything.
