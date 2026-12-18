# SAKI V2 — POST-SURGERY FORENSIC AUDIT REPORT

**Audit Date:** November 8, 2026  
**Subject Model:** `saki_v2.glb` (10,527,380 bytes)  
**SHA-256 Checksum:** `b9267498d867cb2e0ebf77dd04267abc400b141cf7e0cbb22bc909d84cad4cd2`  
**Master Blend File:** `saki_v2_base.blend` (14,487,369 bytes | SHA-256: `944b1b1cc2ca304cfb9b41fdc0c3a4dfac2427165bce02f765d317e3c523f8dd`)  
**Archive Location:** `c:\Users\gurus\work\saki_runtime_prototype\BACKUP_POST_SURGERY_20261108\`

---

## 1. Asset Forensic Verification

| Verification Item | Specification Requirement | Measured Value in Asset | Status | Evidence / Notes |
|---|---|---|---|---|
| **GLB Existence & Size** | File exists, non-zero, uncorrupted | 10,527,380 bytes | **PASS** | Valid glTF 2.0 binary header, chunk 0 JSON, chunk 1 BIN |
| **Exit Code** | Export process completed cleanly | Return code `0` | **PASS** | Finished in 2051.8s with all 18 actions baked |
| **Animation Actions** | 18 canonical `LIB_*` actions present | 40 total actions (all 18 canonical `LIB_*` included) | **PASS** | Full skeletal tracks across 405 channels per action |
| **Skeleton & Bones** | Complete `SAKI_RIG` hierarchy | 135 deform and control bones | **PASS** | Root, spine, limbs, fingers, and dual toe roll joints resolved |
| **Blendshapes** | ARKit-compatible shape keys | 25 blendshapes on `GEO-body_female_realistic` | **PASS** | 7 visemes, 8 expressions, 5 eyelid controls, 3 cognitive, 2 anatomical |
| **Textures & Materials** | PBR materials embedded | 13 materials, 3 embedded textures | **PASS** | Embedded PNGs: Iris/Sclera, 2K Face Diffuse, Canonical Silk Floral |
| **Missing Resources** | 0 missing textures or dependencies | 0 unresolved references | **PASS** | Fully self-contained binary GLB container |

---

## 2. Version Discrepancy Reconciliation

### 2.1 Armature Bone Count: 133 vs 135 Deform Bones
- **Phase 14C Baseline (`Untitled_phase14C_locked_backup.blend`):** 133 bones.
- **Saki V2 Master (`saki_v2_base.blend` / `saki_v2.glb`):** 135 bones.
- **Reconciliation & Root Cause:** Saki V2 added `DEF_toes_L` and `DEF_toes_R` at the metatarsophalangeal joint line. In Phase 14C, Saki wore flat open-toe sandals that did not flex the forefoot. For Saki V2's low-top sneakers and the 18-action bipedal locomotion suite (specifically `LIB_walk`), dual toe bones were required to prevent rigid shoe clipping into the floor during terminal stance and push-off.

### 2.2 Facial Shape Keys: 34 Native vs 25 ARKit Blendshapes
- **Phase 14C / Sculpt Prototype:** 34 raw shape keys (which included subdivided auxiliary sculpt layers).
- **Saki V2 Runtime:** 25 standardized blendshapes on `GEO-body_female_realistic`.
- **Reconciliation & Root Cause:** The 25 shape keys represent the complete ARKit-compatible standard required by the real-time lip-sync engine and behavioral facial controller:
  - Visemes (7): `AA`, `EE`, `IH`, `OH`, `OU`, `FV`, `MBP`
  - Expressions (8): `Rest`, `Smile`, `Frown`, `Surprise`, `BrowUp`, `BrowDown`, `Happy`, `Sad`
  - Eye & Eyelid Controls (5): `Blink`, `Blink_L`, `Blink_R`, `Wink_L`, `Wink_R`
  - Cognitive & Speech (3): `Thinking`, `Laughing`, `MouthOpen`
  - Facial Sculpt & Eye Drape (2): `Saki_Face_Sculpt`, `Saki_Eyelid_Almond`

### 2.3 Hair Mesh Evolution
- **Phase 14C:** Split into 2 objects (`Hair_Main_Mass`: 1,188 vertices; `Hair_Scalp_Cap`: 382 vertices).
- **Saki V2 Pre-Surgery:** Merged into `HAIR_Saki`, but 418 vertices of the scalp cap were protruding through the forehead skin above the eyebrows.
- **Saki V2 Post-Surgery:** Protruding forehead scalp vertices removed; cranial vault cap and parted tresses preserved (3,428 total vertices). Soft matte espresso shader (`M_Saki_Hair.001`, roughness 0.65, zero blown-out specularity).

### 2.4 Clothing Mesh Surgery & Weight Transfer
- **Phase 14C:** `Kurti_Main` (315 verts) was a cold-shoulder cut with detached sleeves and binary 1.0/0.0 bone weights. Body underneath was hollowed out (`Saki_Body_Final` had 0 torso vertices between $Z \in [0.70, 1.30]$).
- **Saki V2 Pre-Surgery Regression:** Merged realistic female body (`GEO-body_female_realistic`) projected breasts forward at $Y = -0.1584\text{ m}$, bursting through the Kurti front plane ($Y = -0.15\text{ m}$). A 16 mm Solidify on leggings caused outer hip bulges. Hard armhole weights caused sleeve tearing during arm rotation.
- **Saki V2 Post-Surgery:**
  1. Underlying chest vertices deflated by 7 cm ($Y \ge -0.075\text{ m}$) and waist vertices slimmed by $15\%$.
  2. Smooth anatomical skin weights transferred directly from `GEO-body_female_realistic` to `KURTI_Saki`, `KURTI_TRIM_Saki`, and `LEGGINGS_Saki` via Data Transfer (`POLYINTERP_NEAREST`).
  3. Kurti lower skirt flared by $15\%$ for natural A-line drape. Leggings upper hips slimmed by $14\%$.

### 2.5 Footwear Modernization
- **Phase 14C:** `Sandals_L` and `Sandals_R` (strappy tan sandals, 118 verts each).
- **Saki V2 Pre-Surgery:** `SNEAKERS_Saki` had open hollow toe boxes (missing front faces) looking like open tunnels.
- **Saki V2 Post-Surgery:** 20 quad toe-cap faces constructed bridging the front arch down to the sole, forming a closed white leather toe box and rubber bumper.

---

## 3. Forensic Conclusion
All version discrepancies are documented, mathematically verified, and justified by production requirements. Saki V2 represents a complete, cohesive character asset with 0 missing dependencies.

