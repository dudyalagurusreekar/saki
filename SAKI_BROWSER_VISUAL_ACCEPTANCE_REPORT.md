# SAKI — Browser Visual & Functional Acceptance Report

## Test Environment & Execution
- **Runner**: [verify_chair_sitting_browser.py](file:///c:/Users/gurus/work/saki/working/verify_chair_sitting_browser.py) (`task-29638`, exit code `0`)
- **Browser**: Headless Microsoft Edge (`--use-gl=angle --use-angle=swiftshader`, viewport `1280x720`) against live isolated Next.js frontend (`127.0.0.1:3201`) and FastAPI backend (`127.0.0.1:8201`).
- **Metrics artifact**: [chair_verification_metrics.json](file:///C:/Users/gurus/.gemini/antigravity/brain/3c9a25b4-f1c6-4ffe-bd9c-fb7219c2ec35/renders/chair_verification_metrics.json)
- **Backend animation unit tests**: Executed `backend.tests.test_animation_state_machine`, `backend.tests.test_animation_state_manager`, `backend.tests.test_phase8c_saki_animations`, `backend.tests.test_phase5c_context_proactive`, `backend.tests.test_behavior_planner`, `backend.tests.test_gesture_coordinator` — `Ran 102 tests in 10.156s` — `OK` (`task-29555`).

## Verified Functional Results
1. **Natural Approach & Sit Sequence (`ArmChair_01` in `classic_parlor`)**:
   - Observed state transitions: `STANDING (SAKI_idle_breathing) -> APPROACHING_CHAIR (SAKI_walk) -> ALIGNING_WITH_CHAIR (SAKI_walk_stop) -> SITTING_DOWN (SAKI_sit_down) -> SEATED_IDLE (SAKI_sit_idle)`.
   - Minimum walk distance to chair center: `0.4215 m` (clear of chair collision envelope).
2. **Zero Lower-Body Drift in `SEATED_IDLE` (`1.5 s` observation)**:
   - Measured `0.0 m` drift across all 9 tracked lower-body bones: `DEF_hips`, `DEF_thigh_L`, `DEF_thigh_R`, `DEF_shin_L`, `DEF_shin_R`, `DEF_foot_L`, `DEF_foot_R`, `DEF_toes_L`, `DEF_toes_R`.
3. **Stand-Up Sequence**:
   - Observed state transitions: `SEATED_IDLE (SAKI_sit_idle) -> PREPARING_TO_STAND (SAKI_stand_up) -> STANDING_UP (SAKI_stand_up) -> LEAVING_CHAIR (SAKI_walk) -> STANDING (SAKI_idle_breathing)` ending at `pos = [0, 0, 0]`.
4. **Interruption & Reversal Stress Tests (`reversals_ok = true`)**:
   - Mid-approach Stand Up cancellation returned safely to `STANDING`.
   - Mid-`SITTING_DOWN` (`progress = 0.32`) reversal returned cleanly to `STANDING`.
   - Repeated Sit after Stand settled cleanly in `SEATED_IDLE`.
5. **Multi-Chair Generalization (`WoodenChair_01` in `study`)**:
   - Switched preset via UI (`Classic Parlor -> Cozy Study`), verified `WoodenChair_01` calibration (`seatHeightY = 0.4916 m`, `hasArmrests = false`), approached, and settled in `SEATED_IDLE`.
6. **Seated Speaking Note & Console Summary**:
   - Live UI chat test timed out waiting for `SEATED_SPEAKING` (`15s` window; backend logs showed Ollama unreachable + Gemini HTTP 404 in that isolated check, causing 1 `502` console error), so Step 4 captured `sit_repair_seated_speaking.png` via `viseme_trajectory_fallback` while verifying stable seated posture and active lip morphing. Full live Ollama + local TTS `SEATED_SPEAKING` browser audio verification will run under Phase 5.
   - `Page errors = 0`.

## Visually Inspected Renders (`task-29638`)
- `ArmChair_01` Front (`sit_repair_seated_front.png`), Side (`sit_repair_seated_side.png`), 3/4 (`sit_repair_seated_three_quarter.png`), Rear (`sit_repair_seated_rear.png`), Speaking (`sit_repair_seated_speaking.png`):
  - Pelvis rests cleanly on seat cushion with supportive backrest posture, modest knee gap (`~3.7 cm`), grounded sandals, zero groin/skin exposure, sealed kurti lap drape, arms centered inside carved wooden armrests, and dorsal-up/palm-down relaxed hands draped softly over knees.
- `WoodenChair_01` 3/4 (`sit_repair_woodchair_three_quarter.png`) & Side (`sit_repair_woodchair_side.png`):
  - Side hip kurti drape is completely sealed (previous side-slit skin sliver eliminated), zero mesh interpenetration with chair backrest or flat seat plank.
