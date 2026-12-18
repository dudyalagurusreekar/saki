"""
Saki Real-Time Lip-Sync Engine (Phase 13)
=========================================
Modular, high-performance speech-driven lip-sync system for Saki.
Translates phonetic timing streams into smooth, coarticulated viseme
trajectories mapped directly to Saki's canonical 10-viseme library.

Canonical Visemes:
  AA, EE, IH, OH, OU, FV, MBP, L, WQ, TH, Rest

Control Target in SAKI_RIG:
  CTRL_viseme_<NAME>.location.z (0.000m -> 0.020m)
  Drivers evaluate: min(max(v_vis * 50.0, 0.0), 1.0)
"""

import math
from dataclasses import dataclass
from typing import List, Dict, Tuple, Optional

# Canonical Saki Visemes
CANONICAL_VISEMES = [
    "AA", "EE", "IH", "OH", "OU",
    "FV", "MBP", "L", "WQ", "TH"
]

# Standard ARPAbet / IPA / Speech Phoneme Mapping Table
PHONEME_TO_VISEME_MAP: Dict[str, str] = {
    # Identity mapping for canonical visemes
    "AA": "AA",
    "EE": "EE",
    "IH": "IH",
    "OH": "OH",
    "OU": "OU",
    "FV": "FV",
    "MBP": "MBP",
    "L": "L",
    "WQ": "WQ",
    "TH": "TH",
    
    # Vowels - Open / Throat / Jaw Drop
    "AA": "AA",
    "AE": "AA",
    "AH": "AA",
    "AO": "AA",
    "AW": "AA",
    "AY": "AA",
    "HH": "AA",  # Aspiration / Open glottis
    
    # Vowels - Front Spread / High Tongue
    "EH": "EE",
    "EY": "EE",
    "IY": "EE",
    
    # Vowels - Short Front / Lax
    "IH": "IH",
    "AX": "IH",
    "Y":  "IH",  # Palatal glide
    
    # Vowels - Back Mid Rounded
    "OW": "OH",
    "OY": "OH",
    
    # Vowels - Back High Rounded / Pucker
    "UH": "OU",
    "UW": "OU",
    
    # Consonants - Labiodental
    "F":  "FV",
    "V":  "FV",
    
    # Consonants - Bilabial Closures (Lips sealed)
    "M":  "MBP",
    "B":  "MBP",
    "P":  "MBP",
    
    # Consonants - Alveolar Lateral (Tongue tip to alveolar ridge)
    "L":  "L",
    "EL": "L",
    
    # Consonants - Labiovelar / Rounded Retroflex
    "W":  "WQ",
    "R":  "WQ",
    "ER": "WQ",
    
    # Consonants - Dental / Sibilant / Alveolar Stop / Velar Stop
    "TH": "TH",
    "DH": "TH",
    "S":  "TH",
    "Z":  "TH",
    "SH": "TH",
    "ZH": "TH",
    "CH": "TH",
    "JH": "TH",
    "T":  "TH",
    "D":  "TH",
    "N":  "TH",
    "NG": "TH",
    "K":  "TH",
    "G":  "TH",
    
    # Silence / Pauses
    "SIL":   "Rest",
    "SP":    "Rest",
    "PAUSE": "Rest",
    "REST":  "Rest",
    "":      "Rest",
    " ":     "Rest"
}

# Priority Hierarchy (Highest to Lowest)
# Bilabials & labiodentals physically override wide open vowels
VISEME_PRIORITY = [
    "MBP", "FV", "TH", "L", "WQ",
    "AA", "EE", "IH", "OH", "OU"
]


@dataclass
class LipSyncInput:
    """Standard modular phonetic input abstraction token."""
    phoneme: str
    start_time: float
    end_time: float
    confidence: float = 1.0

    def clean_phoneme(self) -> str:
        """Strip stress markers (e.g., 'AH0' -> 'AH', 'IY1' -> 'IY') and whitespace."""
        p = self.phoneme.strip().upper()
        # Strip digits
        return "".join(c for c in p if not c.isdigit())


class LipSyncEngine:
    """
    Coarticulation, temporal smoothing, priority blending, and rig integration engine.
    """
    def __init__(
        self,
        attack_time: float = 0.050,
        release_time: float = 0.070,
        min_hold_time: float = 0.045,
        blend_overlap: float = 0.035,
        silence_decay: float = 0.080
    ):
        self.attack_time = attack_time
        self.release_time = release_time
        self.min_hold_time = min_hold_time
        self.blend_overlap = blend_overlap
        self.silence_decay = silence_decay

    @staticmethod
    def smoothstep(edge0: float, edge1: float, x: float) -> float:
        """Standard cubic Hermite interpolation between 0.0 and 1.0."""
        if edge1 <= edge0:
            return 1.0 if x >= edge1 else 0.0
        t = max(0.0, min(1.0, (x - edge0) / (edge1 - edge0)))
        return t * t * (3.0 - 2.0 * t)

    def map_phoneme_to_viseme(self, phoneme: str) -> str:
        """Deterministic mapping of any phoneme to canonical Saki viseme."""
        clean = "".join(c for c in phoneme.strip().upper() if not c.isdigit())
        return PHONEME_TO_VISEME_MAP.get(clean, "Rest")

    def compute_envelope(self, t: float, start: float, end: float, confidence: float) -> float:
        """
        Compute smooth temporal envelope with attack, sustain, and release phases.
        Scaled by confidence level.
        """
        # Minimum hold time enforcement
        actual_end = max(end, start + self.min_hold_time)
        
        # Attack phase
        t_att_start = start - self.attack_time
        t_att_end = start
        
        # Release phase
        t_rel_start = actual_end
        t_rel_end = actual_end + self.release_time
        
        if t < t_att_start or t > t_rel_end:
            return 0.0
        
        # Base amplitude from confidence
        if confidence >= 0.8:
            amp = 1.0
        elif confidence >= 0.4:
            amp = confidence
        else:
            # Low confidence: very conservative activation
            amp = confidence * 0.5
            
        if t < t_att_end:
            # Attack ramping up
            progress = self.smoothstep(t_att_start, t_att_end, t)
            return amp * progress
        elif t <= t_rel_start:
            # Full sustain
            return amp
        else:
            # Release ramping down
            progress = 1.0 - self.smoothstep(t_rel_start, t_rel_end, t)
            return amp * progress

    def evaluate(self, t: float, inputs: List[LipSyncInput]) -> Dict[str, float]:
        """
        Evaluate instantaneous weights for all 10 canonical visemes at time t.
        Applies coarticulation, priority suppression, and sum normalization.
        """
        raw_weights: Dict[str, float] = {v: 0.0 for v in CANONICAL_VISEMES}
        
        # 1. Accumulate raw envelopes for active inputs
        has_active_speech = False
        for inp in inputs:
            viseme = self.map_phoneme_to_viseme(inp.phoneme)
            if viseme == "Rest":
                continue
            
            env = self.compute_envelope(t, inp.start_time, inp.end_time, inp.confidence)
            if env > 1e-4:
                has_active_speech = True
                # Use smooth peak accumulation (not simple unbounded sum)
                raw_weights[viseme] = max(raw_weights[viseme], env)
        
        if not has_active_speech:
            # Pure Rest state
            return {v: 0.0 for v in CANONICAL_VISEMES}
        
        # 2. Priority Conflict Resolution & Anatomical Suppression
        # If bilabial closure (MBP) is active, it forcibly seals lips, suppressing open vowels
        w_mbp = raw_weights.get("MBP", 0.0)
        if w_mbp > 0.0:
            suppress_factor = max(0.0, 1.0 - 1.25 * w_mbp)
            for v_open in ["AA", "OH", "EE", "IH", "OU"]:
                raw_weights[v_open] *= suppress_factor
        
        # If labiodental (FV) is active, restrain wide jaw opening
        w_fv = raw_weights.get("FV", 0.0)
        if w_fv > 0.0:
            suppress_fv = max(0.0, 1.0 - 0.85 * w_fv)
            raw_weights["AA"] *= suppress_fv
            raw_weights["OH"] *= suppress_fv
            
        # 3. Soft Normalization to prevent mesh over-extension
        total_weight = sum(raw_weights.values())
        final_weights: Dict[str, float] = {}
        if total_weight > 1.05:
            scale = 1.05 / total_weight
            for v, w in raw_weights.items():
                final_weights[v] = round(max(0.0, min(1.0, w * scale)), 5)
        else:
            for v, w in raw_weights.items():
                final_weights[v] = round(max(0.0, min(1.0, w)), 5)
                
        return final_weights

    def apply_to_rig(self, rig, weights: Dict[str, float]):
        """
        Apply viseme weights to SAKI_RIG pose bones (CTRL_viseme_<NAME>).
        Weight [0.0..1.0] maps to LOC_Z [0.000m..0.020m].
        """
        for v_name, weight in weights.items():
            b_name = f"CTRL_viseme_{v_name}"
            pb = rig.pose.bones.get(b_name)
            if pb:
                pb.location.z = weight * 0.020

    def bake_action(
        self,
        inputs: List[LipSyncInput],
        action_name: str,
        fps: int = 30,
        start_padding: float = 0.1,
        end_padding: float = 0.2,
        rig=None
    ):
        """
        Generate a permanent Blender Action containing F-curves for all 10 CTRL_viseme_* bones.
        Compatible with Blender 5.2+ slotted actions architecture.
        """
        import bpy
        from mathutils import Vector
        
        if rig is None:
            rig = bpy.data.objects.get("SAKI_RIG")
        assert rig is not None, "SAKI_RIG required for baking action!"
        
        if not rig.animation_data:
            rig.animation_data_create()
            
        # Determine time bounds
        if not inputs:
            t_min = 0.0
            t_max = 1.0
        else:
            t_min = max(0.0, min(i.start_time for i in inputs) - start_padding)
            t_max = max(i.end_time for i in inputs) + end_padding
            
        frame_start = 1
        total_seconds = t_max - t_min
        frame_count = int(math.ceil(total_seconds * fps)) + 2
        frame_end = frame_start + frame_count
        
        # Remove old action if exists
        existing = bpy.data.actions.get(action_name)
        if existing:
            bpy.data.actions.remove(existing)
            
        act = bpy.data.actions.new(name=action_name)
        act.use_fake_user = True
        act["category"] = "LIPSYNC"
        act["fps"] = fps
        act["frame_range"] = (frame_start, frame_end)
        
        # Assign to rig so keyframe_insert populates the action slots
        rig.animation_data.action = act
        
        # Pre-reset viseme bones
        for v_name in CANONICAL_VISEMES:
            pb = rig.pose.bones.get(f"CTRL_viseme_{v_name}")
            if pb:
                pb.location.z = 0.0
                
        # Keyframe across frames
        for frame_idx in range(frame_start, frame_end + 1):
            cur_t = t_min + (frame_idx - frame_start) / fps
            weights = self.evaluate(cur_t, inputs)
            
            for v_name in CANONICAL_VISEMES:
                b_name = f"CTRL_viseme_{v_name}"
                pb = rig.pose.bones.get(b_name)
                if pb:
                    w_val = weights.get(v_name, 0.0)
                    pb.location.z = w_val * 0.020
                    pb.keyframe_insert(data_path="location", index=2, frame=frame_idx)
                    
        return act


# =============================================================================
# Diagnostic Synthetic Test Phrase Timelines
# =============================================================================

def get_phrase_hello(start_t: float = 0.1) -> List[LipSyncInput]:
    """
    'hello' -> HH (AA) [0.10], EH (EE) [0.12], L (L) [0.10], OW (OH) [0.18]
    """
    t = start_t
    tokens = [
        ("HH", 0.08),  # Open breath
        ("EH", 0.12),  # EE
        ("L",  0.10),  # L
        ("OW", 0.20),  # OH
    ]
    inputs = []
    for ph, dur in tokens:
        inputs.append(LipSyncInput(phoneme=ph, start_time=t, end_time=t + dur, confidence=1.0))
        t += dur * 0.90  # Natural conversational overlap
    return inputs


def get_phrase_good_morning(start_t: float = 0.1) -> List[LipSyncInput]:
    """
    'good morning' -> G (TH), UH (OU), D (TH), M (MBP), AO (OH), R (WQ), N (TH), IH (IH), NG (TH)
    """
    t = start_t
    tokens = [
        ("G",  0.06),
        ("UH", 0.10),
        ("D",  0.06),
        ("SIL", 0.06),  # Word separation
        ("M",  0.10),
        ("AO", 0.14),
        ("R",  0.08),
        ("N",  0.06),
        ("IH", 0.08),
        ("NG", 0.08),
    ]
    inputs = []
    for ph, dur in tokens:
        inputs.append(LipSyncInput(phoneme=ph, start_time=t, end_time=t + dur, confidence=1.0))
        t += dur * 0.92
    return inputs


def get_phrase_how_are_you(start_t: float = 0.1) -> List[LipSyncInput]:
    """
    'how are you' -> HH (AA), AW (AA/OU), AA (AA), R (WQ), Y (IH), UW (OU)
    """
    t = start_t
    tokens = [
        ("HH", 0.06),
        ("AW", 0.16),
        ("AA", 0.12),
        ("R",  0.08),
        ("Y",  0.06),
        ("UW", 0.18),
    ]
    inputs = []
    for ph, dur in tokens:
        inputs.append(LipSyncInput(phoneme=ph, start_time=t, end_time=t + dur, confidence=1.0))
        t += dur * 0.90
    return inputs


def get_phrase_thank_you(start_t: float = 0.1) -> List[LipSyncInput]:
    """
    'thank you' -> TH (TH), AE (AA), NG (TH), K (TH), Y (IH), UW (OU)
    """
    t = start_t
    tokens = [
        ("TH", 0.10),
        ("AE", 0.14),
        ("NG", 0.08),
        ("K",  0.06),
        ("Y",  0.06),
        ("UW", 0.18),
    ]
    inputs = []
    for ph, dur in tokens:
        inputs.append(LipSyncInput(phoneme=ph, start_time=t, end_time=t + dur, confidence=1.0))
        t += dur * 0.90
    return inputs


def get_phrase_i_am_saki(start_t: float = 0.1) -> List[LipSyncInput]:
    """
    'I am Saki' -> AY (AA/IH), AE (AA), M (MBP), S (TH), AA (AA), K (TH), IY (EE)
    """
    t = start_t
    tokens = [
        ("AY", 0.16),
        ("AE", 0.12),
        ("M",  0.10),
        ("SIL", 0.05),
        ("S",  0.10),
        ("AA", 0.16),
        ("K",  0.06),
        ("IY", 0.16),
    ]
    inputs = []
    for ph, dur in tokens:
        inputs.append(LipSyncInput(phoneme=ph, start_time=t, end_time=t + dur, confidence=1.0))
        t += dur * 0.92
    return inputs


def get_phrase_what_are_you_doing(start_t: float = 0.1) -> List[LipSyncInput]:
    """
    'what are you doing' -> W (WQ), AH (AA), T (TH), AA (AA), R (WQ), Y (IH), UW (OU), D (TH), UW (OU), IH (IH), NG (TH)
    """
    t = start_t
    tokens = [
        ("W",  0.08),
        ("AH", 0.10),
        ("T",  0.06),
        ("AA", 0.10),
        ("R",  0.08),
        ("Y",  0.06),
        ("UW", 0.12),
        ("D",  0.06),
        ("UW", 0.12),
        ("IH", 0.08),
        ("NG", 0.08),
    ]
    inputs = []
    for ph, dur in tokens:
        inputs.append(LipSyncInput(phoneme=ph, start_time=t, end_time=t + dur, confidence=1.0))
        t += dur * 0.90
    return inputs


def get_phrase_nice_to_meet_you(start_t: float = 0.1) -> List[LipSyncInput]:
    """
    'nice to meet you' -> N (TH), AY (AA), S (TH), T (TH), UW (OU), M (MBP), IY (EE), T (TH), Y (IH), UW (OU)
    """
    t = start_t
    tokens = [
        ("N",  0.07),
        ("AY", 0.14),
        ("S",  0.09),
        ("T",  0.06),
        ("UW", 0.10),
        ("M",  0.10),
        ("IY", 0.14),
        ("T",  0.06),
        ("Y",  0.06),
        ("UW", 0.16),
    ]
    inputs = []
    for ph, dur in tokens:
        inputs.append(LipSyncInput(phoneme=ph, start_time=t, end_time=t + dur, confidence=1.0))
        t += dur * 0.90
    return inputs


def get_silence_test_stream() -> List[LipSyncInput]:
    """
    Speech -> Silence (0.40s) -> Speech test sequence.
    """
    t = 0.10
    inputs = [
        # Word 1: 'AA'
        LipSyncInput("AA", 0.10, 0.25, confidence=1.0),
        # Word 2: 'EE'
        LipSyncInput("EE", 0.30, 0.45, confidence=1.0),
        # Extended Silence from 0.50 to 0.90
        LipSyncInput("SIL", 0.50, 0.90, confidence=1.0),
        # Word 3: 'OH' after pause
        LipSyncInput("OH", 0.95, 1.15, confidence=1.0),
    ]
    return inputs
