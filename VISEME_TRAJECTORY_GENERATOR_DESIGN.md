# SAKI 60 FPS VISEME TRAJECTORY GENERATOR DESIGN SPECIFICATION

**Document Version:** 1.0.0  
**Module:** `backend/services/audio/trajectory_generator.py`  
**Engine:** `saki_lipsync_engine.py`  
**Target:** Godot 4.3 3D Mesh Blend Shapes  
**Status:** IMPLEMENTED & VERIFIED  

---

## 1. Architectural Motivation

In real-time 3D conversational companions, lip synchronization cannot be treated as discrete on/off switches or simple procedural audio amplitude oscillations. Human speech articulation exhibits **coarticulation**:
1. Speech articulators (lips, tongue, jaw) anticipate upcoming phonemes (**anticipatory coarticulation**).
2. Articulators take time to transition away from preceding phonemes (**carryover coarticulation**).
3. Bilabial plosives (`M`, `B`, `P`) require complete acoustic closure where open vowel blend shapes must be actively suppressed.
4. Discrete phoneme alignment boundaries produce jarring facial jitter if evaluated frame-by-frame without continuous temporal interpolation.

The **Viseme Trajectory Generator** bridges phoneme alignment frames with Saki's canonical lip-sync engine, sampling continuous Hermite-smoothed curves at **60 frames per second** (16.67 ms step interval) to produce fluid, organic facial motion.

---

## 2. Canonical 10-Viseme Target Mapping

Saki's 3D avatar rig defines 10 canonical visemes plus Rest, directly mapped to ARPA/IPA acoustic phonemes:

| Canonical Viseme | Godot Blend Shape Name | IPA / Phonetic Equivalents | Visual Articulation Signature |
| :--- | :--- | :--- | :--- |
| **AA** | `Viseme_AA` | /ɑ/, /ʌ/, /a/ (father, but) | Open jaw, lowered tongue, neutral lip shape |
| **EE** | `Viseme_EE` | /i/, /ɪ/, /eɪ/ (see, say) | Wide lateral lip stretch, narrow jaw opening |
| **IH** | `Viseme_IH` | /ɪ/, /ɛ/ (sit, bed) | Moderate open jaw, slight lateral spread |
| **OH** | `Viseme_OH` | /ɔ/, /oʊ/ (thought, boat) | Rounded lip protrusion, oval mouth cavity |
| **OU** | `Viseme_OU` | /u/, /ʊ/ (too, put) | Tight pursed lips, forward protrusion |
| **FV** | `Viseme_FV` | /f/, /v/ (fine, vine) | Labiodental: lower lip drawn back against upper teeth |
| **MBP** | `Viseme_MBP` | /m/, /b/, /p/ (mom, bat, pop) | Bilabial closure: complete lip seal, zero open aperture |
| **L** | `Viseme_L` | /l/, /d/, /t/, /n/ (lip, dot) | Tongue tip elevation against alveolar ridge |
| **WQ** | `Viseme_WQ` | /w/, /r/ (win, red) | Pursed round lips, slight jaw drop |
| **TH** | `Viseme_TH` | /θ/, /ð/ (think, this) | Linguadental: tongue visible between incisors |
| **Rest** | `Viseme_Rest` | Silence / Pause | Relaxed anatomical resting mouth posture |

---

## 3. Coarticulation & Smoothing Dynamics

### 3.1 Temporal Enveloping
For each active viseme token, the generator applies asymmetric attack, hold, and release curves:
- **Attack Phase ($\tau_{attack} = 40\text{ ms}$):** Cubic Hermite smoothstep onset:
  $$S(x) = 3x^2 - 2x^3, \quad x \in [0, 1]$$
- **Hold Phase ($\tau_{min\_hold} = 40\text{ ms}$):** Maintained maximum articulation posture.
- **Release Phase ($\tau_{release} = 60\text{ ms}$):** Smooth deceleration back towards neutral rest.
- **Blend Overlap ($\tau_{overlap} = 30\text{ ms}$):** Anticipatory blending between contiguous tokens.

### 3.2 Bilabial Closure Priority
Whenever a bilabial token (`MBP`) is active with weight $W_{MBP} > 0.15$:
$$W_{v} = W_{v} \cdot (1.0 - 0.90 \cdot W_{MBP}) \quad \forall v \in \{\text{AA, OH, OU, EE}\}$$
This physically suppresses open mouth geometries, preventing unrealistic lip separation while producing authentic consonant pronunciation.

### 3.3 Dynamic Normalization & Rest Weight
To prevent facial mesh distortion from overlapping blend shape weights, total non-rest weights are softly normalized if their sum exceeds 1.0:
$$W_{norm}(v) = \frac{W(v)}{\max\left(1.0, \sum_k W(k)\right)}$$
The baseline resting posture is calculated inversely from total speech activity:
$$W_{\text{Rest}} = \max\left(0.0, 1.0 - \sum_{v \in \text{Speech}} W_{norm}(v)\right)$$

---

## 4. Trajectory Serialization & Client Interpolation

The trajectory is emitted as a `VisemeTrajectory` containing an array of timestamped `TrajectorySample` objects:
```json
{
  "chunk_id": "chk_c1b2a3",
  "fps": 60,
  "total_duration": 1.50,
  "sample_count": 91,
  "samples": [
    { "t": 0.0000, "w": { "Viseme_AA": 0.0, "Viseme_Rest": 1.0 } },
    { "t": 0.0167, "w": { "Viseme_AA": 0.145, "Viseme_Rest": 0.855 } }
  ]
}
```

### Arbitrary Time Query: `sample_at(t)`
To allow clients running at arbitrary display refresh rates (e.g. 144 Hz or unlocked Godot frame rates) to sample the trajectory jitter-free:
$$idx = \lfloor t \cdot fps \rfloor, \quad \alpha = \frac{t - t_0}{t_1 - t_0}$$
$$W_{interp}(t) = W(t_0) + \alpha \cdot \left(W(t_1) - W(t_0)\right)$$
This yields smooth interpolation between 60 FPS trajectory keyframes.
