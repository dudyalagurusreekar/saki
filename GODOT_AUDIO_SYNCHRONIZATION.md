# SAKI GODOT 4.3 AUDIO & VISEME SYNCHRONIZATION DESIGN

**Author:** Saki Core AI & Avatar Runtime Team  
**Date:** November 15, 2026  
**Target Runtime:** Godot Engine 4.3 (Windows x86_64)  
**Avatar Baseline:** Protected Saki Character Mesh & Rig (`Untitled.blend`, `saki_model.glb`)  
**Endpoints:** `GET /api/v1/saki/behavior/current`, `GET /api/v1/saki/behavior/speech`  

---

## 1. Runtime Architecture & Integration Mode

In Phase 3.3, Saki's Godot 4.3 avatar runtime (`saki_runtime_prototype`) connects to the FastAPI cognitive backend using lightweight HTTP polling at **0.35-second intervals** (`_poll_backend`), preserving the stable baseline without introducing unapproved WebSocket dependencies (reserved for Phase 3.4).

To enable synchronized speech animation, the backend exposes **thread-safe, instantaneous speech telemetry**:

```mermaid
flowchart LR
    subgraph Backend["FastAPI Backend (Port 8000)"]
        TTS["StreamingAudioSynthesizer"] -->|start_speech()| Tracker["ActiveSpeechTracker"]
        Tracker -->|Instantaneous State| Route1["GET /api/v1/saki/behavior/current"]
        Tracker -->|Dedicated State| Route2["GET /api/v1/saki/behavior/speech"]
    end

    subgraph Godot["Godot 4.3 Runtime Engine"]
        Poller["_poll_backend() Loop (0.35s / delta)"] -->|HTTP GET| Route1
        Poller -->|Parse speech_status| LipSync["Saki Lip-Sync Interpolator"]
        LipSync -->|Apply Blend Shapes| Mesh["Saki Mesh: Viseme_AA..Viseme_TH"]
        LipSync -->|Play Audio Chunk| Audio["AudioStreamPlayer (24kHz WAV)"]
    end
```

---

## 2. API Telemetry Contracts for Godot

### 2.1. Unified Behavior Status (`GET /api/v1/saki/behavior/current`)
The existing runtime behavior endpoint is enriched with `speech_status`, allowing Godot to monitor both whole-body semantic gestures and facial lip-sync simultaneously:

```json
{
  "current_action": {
    "intent": "chat",
    "emotion": "friendly",
    "expression": "friendly_smile",
    "gaze": "user",
    "head_action": "gentle_nod",
    "gesture": "open_palm_explain",
    "posture": "neutral_standing",
    "gesture_intensity": 0.6,
    "duration": 4.0,
    "priority": "normal",
    "resolved_clip": "LIB_communication_explain",
    "blendshape_targets": { "Smile": 0.32 }
  },
  "state": "SPEAKING",
  "queue_length": 1,
  "history": ["LIB_namaste_hold", "LIB_communication_explain"],
  "speech_status": {
    "is_speaking": true,
    "active_viseme": "AA",
    "blendshape_targets": {
      "Viseme_AA": 0.85,
      "viseme_aa": 0.85,
      "AA": 0.85
    },
    "chunk_id": "chk_8d7e6f5a",
    "turn_id": "turn_001",
    "remaining_duration_sec": 1.42
  }
}
```

### 2.2. Dedicated Real-Time Speech Endpoint (`GET /api/v1/saki/behavior/speech`)
Provides an ultra-lightweight endpoint optimized for higher polling frequency:
- Computes the active viseme dynamically at the exact millisecond the request arrives:
  $$\text{Offset} = t_{now} - t_{speech\_start}$$
- Iterates over the current chunk's `VisemeFrame` schedule and returns the matching blend shape targets.
- If $t_{now} > t_{speech\_end}$ or playback is idle, returns `active_viseme: "Rest"` with all mouth blend shapes zeroed.

---

## 3. Avatar Mesh Blend Shape Bindings

Saki's 3D avatar mesh contains 10 canonical mouth shape keys controlled by the lip-sync controller:

| Canonical Viseme | Godot Mesh Shape Key | Natural Resting Weight | Peak Speech Weight |
| :--- | :--- | :---: | :---: |
| **AA** | `Viseme_AA` | 0.00 | 0.85 |
| **EE** | `Viseme_EE` | 0.00 | 0.85 |
| **IH** | `Viseme_IH` | 0.00 | 0.80 |
| **OH** | `Viseme_OH` | 0.00 | 0.85 |
| **OU** | `Viseme_OU` | 0.00 | 0.85 |
| **FV** | `Viseme_FV` | 0.00 | 0.75 |
| **MBP**| `Viseme_MBP`| 0.00 | 0.90 |
| **L**  | `Viseme_L`  | 0.00 | 0.80 |
| **WQ** | `Viseme_WQ` | 0.00 | 0.80 |
| **TH** | `Viseme_TH` | 0.00 | 0.80 |
| **Rest**| `Viseme_Rest`| 1.00 | 0.00 |

---

## 4. Godot GDScript Integration Example

To consume the Phase 3.3 speech status in `saki_v2_conversational_runtime.gd`, the existing `_on_behavior_polled` callback is connected to the blend shape interpolator:

```gdscript
# saki_v2_conversational_runtime.gd snippet
var target_viseme_weights: Dictionary = {}
var current_viseme_weights: Dictionary = {}
const VISEME_SMOOTH_FACTOR: float = 18.0

func _process(delta: float) -> void:
    # Smooth blend shape interpolation toward target weights
    for v_name in target_viseme_weights.keys():
        var cur = current_viseme_weights.get(v_name, 0.0)
        var tgt = target_viseme_weights[v_name]
        var smoothed = lerp(cur, tgt, clamp(delta * VISEME_SMOOTH_FACTOR, 0.0, 1.0))
        current_viseme_weights[v_name] = smoothed
        _apply_mesh_blend_shape(v_name, smoothed)

func _handle_polled_speech_status(speech_dict: Dictionary) -> void:
    if not speech_dict.get("is_speaking", false):
        # Reset all speech visemes to 0.0 (mouth closed)
        for v in ["Viseme_AA", "Viseme_EE", "Viseme_IH", "Viseme_OH", "Viseme_OU", 
                  "Viseme_FV", "Viseme_MBP", "Viseme_L", "Viseme_WQ", "Viseme_TH"]:
            target_viseme_weights[v] = 0.0
        target_viseme_weights["Viseme_Rest"] = 1.0
        return

    # Update active targets from backend
    var targets = speech_dict.get("blendshape_targets", {})
    for v in ["Viseme_AA", "Viseme_EE", "Viseme_IH", "Viseme_OH", "Viseme_OU", 
              "Viseme_FV", "Viseme_MBP", "Viseme_L", "Viseme_WQ", "Viseme_TH"]:
        target_viseme_weights[v] = targets.get(v, 0.0)

func _apply_mesh_blend_shape(shape_name: String, weight: float) -> void:
    if character_mesh and character_mesh.find_blend_shape_by_name(shape_name) != -1:
        character_mesh.set_blend_shape_value(
            character_mesh.find_blend_shape_by_name(shape_name), 
            weight
        )
```

---

## 5. Audio Playback Sequencing & Interruption Handling

1. **Sequential Queueing:** As `audio_chunk` payloads arrive over SSE, Godot or web audio clients decode the Base64 WAV data and enqueue the buffers in an `AudioStreamPlayer` playlist.
2. **Buffer Margin:** Because chunk synthesis takes less time than audio duration (RTF ~0.58), the audio queue continuously leads synthesis, eliminating jitter and buffer starvation.
3. **Instant Interruption:** When `state_change` with `interrupted: true` or `turn.interrupted` is received:
   - `AudioStreamPlayer.stop()` is invoked immediately.
   - The queue is emptied.
   - `target_viseme_weights` are reset to `0.0`, returning the avatar to closed-mouth neutral posture within a single frame.
