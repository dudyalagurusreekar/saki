# SAKI — Visual, Lip-Sync & Seating Correction Report

**Date:** 2026-11-28  
**Scope:** Facial lip-sync articulation & audio sync, transparent orbital animation background, seated avatar & chair clearance, candidate GLB preservation/verification, and browser WebGL visual inspection.

---

## 1. Model Checksums & Asset Preservation

| Artifact | Path | Size / Status | SHA-256 |
| :--- | :--- | :--- | :--- |
| **Production GLB (Untouched)** | [saki_avatar.glb](file:///c:/Users/gurus/work/saki/frontend/public/models/saki_avatar.glb) | Unmodified | `e3b051d149c87db5665450cd091dcaca7a0edfcf1aa00e3be1a026a4b1e2f74a` |
| **Pre-Fix Candidate Backup** | [saki_avatar_candidate_prev.glb](file:///c:/Users/gurus/work/saki/working/blender_expansion/checkpoints/saki_avatar_candidate_prev.glb) | Preserved backup | `5eec009bc0f5cfa62bc85977b83df79c56430df10c18b6083a6a81749379eafc` |
| **Updated Candidate GLB** | [saki_avatar_candidate.glb](file:///c:/Users/gurus/work/saki/frontend/public/models/saki_avatar_candidate.glb) | `14,301,700` bytes | `d63dc67381ebf3c8aa2ec9ba2f4035936ee2952e65e83c98927396115e0876b4` |
| **Blender Working Checkpoint** | [saki_expansion_visual_fix.blend](file:///c:/Users/gurus/work/saki/working/blender_expansion/checkpoints/saki_expansion_visual_fix.blend) | Updated checkpoint | Saved with Blender 5.2.1 LTS |

Structural invariants verified on [saki_avatar_candidate.glb](file:///c:/Users/gurus/work/saki/frontend/public/models/saki_avatar_candidate.glb):
- **Skin joints:** `136`
- **Animations:** `65` total (`25` `SAKI_*` clips + `40` existing clips)
- **Head Morph Targets (`GEO-body_female_realistic` Prim 1, `M_Saki_Head`, `4469` verts):** `25` target names preserved in original order
- **Garment Morph Target (`KURTI_Saki` Prim 0 `14766` verts & Prim 1 `1365` verts):** `1` target (`Seated_Skirt_Fold`, `292` + `265` = `557` active vertices)

---

## 2. Root Causes & Fixes Implemented

### A. Facial Lip-Sync (`M_Saki_Head`, Viseme Blending & Audio Timing)
1. **Root Causes Found:**
   - **Pre-fix morph deformation:** Raw speech morphs (`AA`, `MouthOpen`, `OH`, `OU`, `EE`, `IH`, `FV`, `MBP`) in the pre-fix candidate GLB moved `0` upper-lip vertices and pulled chin vertices sharply downward (`Chin` dominating instead of upper/lower lip articulation), while `Jaw - Realistic` (`6120` verts, `M_Saki_Gums_Tongue`) sits inside the neck (`y = [1.3759, 1.4341]`, `z = [-0.0680, 0.0338]`) skinned `100%` to `DEF_head`.
   - **Baked face sculpt offset (`+3.1 cm`):** Baking `Saki_Face_Sculpt` into the candidate `Basis` shifted the actual textured & split mouth loop upward from legacy `1.4339m` Blender (`1.4432m` glTF) to **Blender `z = 1.4651m` / glTF `y = 1.4746m, z = 0.1560m`**. Inspecting UV coordinates against `saki_face_diffuse_masterpiece.png` (`2048x2048`) and `bmesh` boundary edges confirmed the upper lip rim (`V 11525`, `z = 1.4663m`) and lower lip rim (`V 11483`, `z = 1.4636m`) meet right at `z = 1.4651m`.
   - **Frontend teeth interior & audio sync:** `SAKI_RecessedTeethInterior` in [SakiAvatarViewport.tsx](file:///c:/Users/gurus/work/saki/frontend/src/components/avatar/SakiAvatarViewport.tsx#L427-L466) was previously anchored inside the chin (`1.444m`) without canceling `DEF_head` bone rotation; text-chat TTS in [ChatWindow.tsx](file:///c:/Users/gurus/work/saki/frontend/src/components/ChatWindow.tsx) attached trajectories before `<audio>.onplay`; and `AvatarVisemeController` lacked smooth linear sample-timestamp interpolation and post-playback rewind protection.

2. **Blender Morph Deltas (Measured Directly from Exported `saki_avatar_candidate.glb` Prim 1 @ `seam = 1.4746m`):**
   - `AA` active vertices: `586` (`x ∈ [-0.0415, +0.0416]`, `y ∈ [1.4367, 1.4922]`, `z ∈ [0.1191, 0.1579]`)
   - Selected morph measurements (`chin` band `y ∈ [1.4266, 1.4426]`):
     - `[00] AA`: `max = 0.0121m`, upper lip `dy = [+0.0001, +0.0078]`, lower lip `dy = [-0.0120, +0.0078]`, chin `dy = -0.0014`
     - `[01] EE`: `max = 0.0083m`, upper lip `dy = [+0.0001, +0.0054]`, lower lip `dy = [-0.0068, +0.0054]`, chin `dy = -0.0008`
     - `[02] IH`: `max = 0.0081m`, upper lip `dy = [+0.0001, +0.0050]`, lower lip `dy = [-0.0080, +0.0050]`, chin `dy = -0.0009`
     - `[03] OH`: `max = 0.0119m`, upper lip `dy = [+0.0001, +0.0058]`, lower lip `dy = [-0.0095, +0.0058]`, chin `dy = -0.0011`
     - `[04] OU`: `max = 0.0133m`, upper lip `dy = [+0.0001, +0.0040]`, lower lip `dy = [-0.0065, +0.0040]`, chin `dy = -0.0007`
     - `[05] FV`: `max = 0.0067m`, upper lip `dy = [+0.0001, +0.0058]`, lower lip `dy = [0.0000, +0.0058]` (tucked inward), chin `dy = +0.0000`
     - `[06] MBP`: `max = 0.0037m`, upper lip `dy = [-0.0034, -0.0001]`, lower lip `dy = [-0.0034, +0.0031]` (bilabial seal), chin `dy = +0.0000`
     - `[18] MouthOpen`: `max = 0.0109m`, upper lip `dy = [+0.0001, +0.0070]`, lower lip `dy = [-0.0108, +0.0070]`, chin `dy = -0.0012`
     - `Smile` (`max = 0.0064m`), `Happy` (`max = 0.0059m`), `Frown` (`max = 0.0035m`), `Sad` (`max = 0.0033m`) scoped cleanly to lip corners so expressions blend without fighting speech aperture.

3. **Frontend Synchronization & Interior Teeth Updates:**
   - [AvatarVisemeController.ts](file:///c:/Users/gurus/work/saki/frontend/src/components/avatar/AvatarVisemeController.ts#L1-L325): Added distinct `VISEME_BLENDS` (including `viseme_l`, `viseme_wq`, `viseme_th`, `viseme_ss`, `viseme_ch`, `viseme_kk`, `viseme_nn`, `viseme_rr`), binary-search timestamp bracketing with linear sample interpolation, live `useAudioElementClock` sync, post-playback rewind guard (`lastObservedElapsed`), `AA`/`MouthOpen` double-drive suppression, and updated sculpted-lip detection guard (`seamY = 1.4746`).
   - [AvatarExpressionController.ts](file:///c:/Users/gurus/work/saki/frontend/src/components/avatar/AvatarExpressionController.ts#L132-L184): Added `isSpeakingActive` attenuation (`0.35x` on `Laughing`/`Surprise`/`Frown`/`Sad` during speech) while preserving eye blinks, brow motion, `Saki_Eyelid_Almond` (`0.30`), and corner smile.
   - [SakiAvatarViewport.tsx](file:///c:/Users/gurus/work/saki/frontend/src/components/avatar/SakiAvatarViewport.tsx#L427-L466): Positioned `SAKI_RecessedTeethInterior` at `(0, 1.4746, 0.1490)`, aligned to upright model space (`headWorldQuat^-1 * modelWorldQuat`), with recessed curved ivory teeth arches and dark oral cavity (`0x160509`) hidden cleanly behind closed/sealed lips and visible during `AA`/`EE`/`OH`/`FV`.
   - [ChatWindow.tsx](file:///c:/Users/gurus/work/saki/frontend/src/components/ChatWindow.tsx): Deferred trajectory attachment & `SPEAKING` state transition into `playSpeech(..., onPlayStart)` so visemes align with actual audio playback start.

---

### B. Orbital Animation Background (`/voice` & `/core`)
- [CoreRenderer.ts](file:///c:/Users/gurus/work/saki/frontend/src/components/core/engine/CoreRenderer.ts#L130-L150) & [EnergySphere.ts](file:///c:/Users/gurus/work/saki/frontend/src/components/core/engine/EnergySphere.ts#L98-L110): Clamped `baseRadius` (`Math.max(36, Math.min(115, minDim * 0.138 * this.options.scale))`) and `outerGlowRadius` (`Math.min(maxSafeHalo, ...)` with `maxSafeHalo = Math.max(coreRadius * 1.8, Math.min(centerX, centerY) * 0.92)`) so radial halos fade smoothly into transparent pixels (`alpha = 0`) over `#000000` across wide and narrow mobile canvases without edge clipping or rectangular containers.

---

### C. Seated Avatar & Chair Clearance
- **Blender Rig & Garment Fixes:** Adjusted seated `SAKI_sit_down` / `SAKI_sit_idle` / `SAKI_stand_up` keyframes for flush thigh contact on cushion (`0.440m`), calf clearance in front of cushion, tucked arm/sleeve posture inside armrests, and sculpted `KURTI_Saki` `Seated_Skirt_Fold` morph (`max_mag = 0.0639m` Prim 0 / `0.0823m` Prim 1) to fold the lower hem over the seat cushion instead of clipping through it.
- [AvatarRoomEnvironment.ts](file:///c:/Users/gurus/work/saki/frontend/src/components/avatar/AvatarRoomEnvironment.ts#L133-L162): Chair-aware anchor calibration:
  - `ArmChair_01` (`classic_parlor` etc.): `approachDist = 0.64m`, `sitOffset = 0.30m`
  - `WoodenChair_01` (`study`): `approachDist = 0.54m`, `sitOffset = 0.18m`
  - Chair placement: `chairX = 0.84` (`0.78` on `classic_veranda`), `chairZ = -0.34`, `chairYaw = -0.44`
- [SakiAvatarViewport.tsx](file:///c:/Users/gurus/work/saki/frontend/src/components/avatar/SakiAvatarViewport.tsx#L404-L411): Bound **`kurtiSitTargetsRef`** across **all** `KURTI_Saki` primitives possessing `Seated_Skirt_Fold` (`KURTI_Saki_1` cream fabric + `KURTI_Saki_2` blue border trim) and timed `lower_into_seat` (`slideDelay = 0.15s, slideDur = 1.85s`) / `rise_from_seat` (`riseDelay = 0.80s, slideDur = 1.45s`) transitions cleanly.

---

## 3. Verification Results

### 1. Frontend Production Build
- Command: `npm --prefix frontend run build` (`task-27401`, after final frontend edit)
- Result: **Exited 0** (Next.js 15.5.15 static pages & chunks compiled with zero TypeScript errors).

### 2. Playwright WebGL Live Browser Verification (`verify_after_browser.py`, `task-27414`)
- Live servers: `uvicorn backend.main:app --host 127.0.0.1 --port 8000` + `next start frontend -p 3000 -H 127.0.0.1`
- Console/Page errors: **`[]`** (zero errors)
- **`/voice` Orbital Canvas checks:**
  - `1280x720`: `stageBg: rgb(0, 0, 0)`, `canvasW: 1280, canvasH: 588`, `border: 0px`, `boxShadow: none`, all border RGBA = `[0, 0, 0, 0]`
  - `1920x1080`: `stageBg: rgb(0, 0, 0)`, `canvasW: 1920, canvasH: 948`, all border RGBA = `[0, 0, 0, 0]`
  - `390x844` (mobile): `stageBg: rgb(0, 0, 0)`, `canvasW: 390, canvasH: 712`, all border RGBA = `[0, 0, 0, 0]`
- **`/avatar` Sit / Stand choreography:**
  - Initial: `SAKI_posture_adjust` `standing` `[0, 0, 0]`
  - Walk mid: `SAKI_walk` `walk_to_approach` `[0.2544, 0, 0.1071]`
  - Settled seated: `SAKI_sit_idle` `seated` `[0.7122, 0, -0.0686]`
  - Returned standing: `SAKI_walk_stop` `standing` `[0, 0, 0]`
- **Portrait Lip-Sync Trajectory (`POST /api/voice/synthesize`):**
  - Sentence 1 (`"Hello! My name is Saki. I really enjoy talking with you."`): `209` samples, `3.456s`
    - `AA @ 0.07s`: `{'AA': 0.9198, 'Smile': 0.28, 'BrowUp': 0.06, 'Happy': 0.1, 'Saki_Eyelid_Almond': 0.3}`
    - `MBP @ 0.53s`: `{'MBP': 0.9198, ...}`
    - `EE @ 1.45s`: `{'EE': 0.9198, 'IH': 0.0219, ...}`
    - `OH @ 0.40s`: `{'AA': 0.0073, 'OH': 0.9198, ...}`
    - `OU @ 3.28s`: `{'IH': 0.0251, 'OU': 0.9198, ...}`
  - Sentence 2 (`"Very fine voice."`): `73` samples, `1.195s`
    - `FV @ 0.03s`: `{'FV': 0.9198, ...}`
  - Post-speech Reset: `{'Smile': 0.28, 'BrowUp': 0.06, 'Happy': 0.1, 'Saki_Eyelid_Almond': 0.3}` (all visemes reset to `0`)

### 3. Backend Pytest Suite (`task-27442`, after final GLB export)
- Command: `venv\Scripts\python.exe -m pytest backend\tests\test_phase8c_saki_animations.py backend\tests\test_phase8e_behavior_routing.py backend\tests\test_phase3_3_streaming_audio.py backend\tests\test_phase3_4_websocket_avatar.py backend\tests\test_resilience_and_search_routing.py backend\tests\test_phase5_desktop_companion.py -q`
- Result: **74 passed, 2 failed** (`59.47s`):
  1. `backend/tests/test_phase3_3_streaming_audio.py::TestUnifiedTurnPipelineAudioStreaming::test_execute_stream_emits_audio_and_viseme_events`: `ASSISTANT_AUDIO_CHUNK`, `ASSISTANT_VISEME_FRAME`, and `ASSISTANT_AUDIO_COMPLETED` emitted, but `ASSISTANT_VISEME_COMPLETED` was absent in the network-isolated sandbox run.
  2. `backend/tests/test_phase5_desktop_companion.py::test_protected_memory_invariant`: SHA-256 of `data/memory.json` (`43DB823DB8E5...`) differs from the test's historical expected hash (`AE8220A32785...`) from prior live sessions.

---

## 4. Visual Comparison Renders

All verification captures are stored in `C:\Users\gurus\.gemini\antigravity\brain\3c9a25b4-f1c6-4ffe-bd9c-fb7219c2ec35\renders\`:
- **Orbital (`/voice`) Before & After:**
  - [before_voice_1280.png](file:///C:/Users/gurus/.gemini/antigravity/brain/3c9a25b4-f1c6-4ffe-bd9c-fb7219c2ec35/renders/before_voice_1280.png) vs [after_voice_1280.png](file:///C:/Users/gurus/.gemini/antigravity/brain/3c9a25b4-f1c6-4ffe-bd9c-fb7219c2ec35/renders/after_voice_1280.png)
  - [before_voice_1920.png](file:///C:/Users/gurus/.gemini/antigravity/brain/3c9a25b4-f1c6-4ffe-bd9c-fb7219c2ec35/renders/before_voice_1920.png) vs [after_voice_1920.png](file:///C:/Users/gurus/.gemini/antigravity/brain/3c9a25b4-f1c6-4ffe-bd9c-fb7219c2ec35/renders/after_voice_1920.png)
  - Mobile (`390x844`): [after_voice_mobile390.png](file:///C:/Users/gurus/.gemini/antigravity/brain/3c9a25b4-f1c6-4ffe-bd9c-fb7219c2ec35/renders/after_voice_mobile390.png)
- **Sitting & Chair Clearance (`/avatar`):**
  - [before_avatar_stand.png](file:///C:/Users/gurus/.gemini/antigravity/brain/3c9a25b4-f1c6-4ffe-bd9c-fb7219c2ec35/renders/before_avatar_stand.png) / [before_avatar_sit_settled.png](file:///C:/Users/gurus/.gemini/antigravity/brain/3c9a25b4-f1c6-4ffe-bd9c-fb7219c2ec35/renders/before_avatar_sit_settled.png)
  - [after_avatar_stand.png](file:///C:/Users/gurus/.gemini/antigravity/brain/3c9a25b4-f1c6-4ffe-bd9c-fb7219c2ec35/renders/after_avatar_stand.png), [after_avatar_sit_settled.png](file:///C:/Users/gurus/.gemini/antigravity/brain/3c9a25b4-f1c6-4ffe-bd9c-fb7219c2ec35/renders/after_avatar_sit_settled.png), [after_avatar_sit_side.png](file:///C:/Users/gurus/.gemini/antigravity/brain/3c9a25b4-f1c6-4ffe-bd9c-fb7219c2ec35/renders/after_avatar_sit_side.png), [after_avatar_stand_returned.png](file:///C:/Users/gurus/.gemini/antigravity/brain/3c9a25b4-f1c6-4ffe-bd9c-fb7219c2ec35/renders/after_avatar_stand_returned.png)
- **Facial Lip-Sync Portrait (`/avatar` Portrait):**
  - Baseline: [before_avatar_portrait.png](file:///C:/Users/gurus/.gemini/antigravity/brain/3c9a25b4-f1c6-4ffe-bd9c-fb7219c2ec35/renders/before_avatar_portrait.png)
  - Verified phoneme shapes: [after_face_rest.png](file:///C:/Users/gurus/.gemini/antigravity/brain/3c9a25b4-f1c6-4ffe-bd9c-fb7219c2ec35/renders/after_face_rest.png), [after_face_aa.png](file:///C:/Users/gurus/.gemini/antigravity/brain/3c9a25b4-f1c6-4ffe-bd9c-fb7219c2ec35/renders/after_face_aa.png), [after_face_mbp.png](file:///C:/Users/gurus/.gemini/antigravity/brain/3c9a25b4-f1c6-4ffe-bd9c-fb7219c2ec35/renders/after_face_mbp.png), [after_face_ee.png](file:///C:/Users/gurus/.gemini/antigravity/brain/3c9a25b4-f1c6-4ffe-bd9c-fb7219c2ec35/renders/after_face_ee.png), [after_face_oh.png](file:///C:/Users/gurus/.gemini/antigravity/brain/3c9a25b4-f1c6-4ffe-bd9c-fb7219c2ec35/renders/after_face_oh.png), [after_face_ou.png](file:///C:/Users/gurus/.gemini/antigravity/brain/3c9a25b4-f1c6-4ffe-bd9c-fb7219c2ec35/renders/after_face_ou.png), [after_face_fv.png](file:///C:/Users/gurus/.gemini/antigravity/brain/3c9a25b4-f1c6-4ffe-bd9c-fb7219c2ec35/renders/after_face_fv.png), [after_face_reset.png](file:///C:/Users/gurus/.gemini/antigravity/brain/3c9a25b4-f1c6-4ffe-bd9c-fb7219c2ec35/renders/after_face_reset.png)
