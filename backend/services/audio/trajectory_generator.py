"""
Saki 60 FPS Viseme Trajectory Generator (Phase 3.4)
===================================================
Bridges phoneme alignment outputs with Saki's canonical lip-sync engine.
Samples continuous temporal coarticulation curves at 60 frames per second,
applying cubic Hermite smoothing (smoothstep), bilabial closure suppression,
and soft normalization to produce jitter-free blend shape animation trajectories
for Godot 4.3 and real-time avatar clients.
"""

import math
from typing import List, Dict, Optional, Any
from dataclasses import dataclass, field

from saki_lipsync_engine import LipSyncEngine, LipSyncInput, CANONICAL_VISEMES
from backend.services.audio.phoneme_aligner import VisemeFrame


@dataclass
class TrajectorySample:
    """Instantaneous 60 FPS blend shape target sample."""
    timestamp: float
    weights: Dict[str, float]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "t": round(self.timestamp, 4),
            "w": {k: round(v, 4) for k, v in self.weights.items()}
        }


@dataclass
class VisemeTrajectory:
    """Full 60 FPS viseme animation trajectory for an audio chunk."""
    chunk_id: str
    fps: int = 60
    total_duration: float = 0.0
    sample_count: int = 0
    samples: List[TrajectorySample] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "chunk_id": self.chunk_id,
            "fps": self.fps,
            "total_duration": round(self.total_duration, 3),
            "sample_count": len(self.samples),
            "samples": [s.to_dict() for s in self.samples]
        }

    def sample_at(self, t: float) -> Dict[str, float]:
        """Interpolates blend shape weights at an arbitrary time t."""
        if not self.samples:
            return {f"Viseme_{v}": 0.0 for v in CANONICAL_VISEMES}
        if t <= self.samples[0].timestamp:
            return self.samples[0].weights
        if t >= self.samples[-1].timestamp:
            return self.samples[-1].weights

        # Binary search for interval
        idx = int(t * self.fps)
        idx = max(0, min(len(self.samples) - 2, idx))
        s0 = self.samples[idx]
        s1 = self.samples[idx + 1]

        dt = s1.timestamp - s0.timestamp
        factor = (t - s0.timestamp) / dt if dt > 1e-5 else 0.0
        factor = max(0.0, min(1.0, factor))

        interpolated: Dict[str, float] = {}
        for k in s0.weights.keys():
            w0 = s0.weights[k]
            w1 = s1.weights.get(k, 0.0)
            interpolated[k] = round(w0 + (w1 - w0) * factor, 4)
        return interpolated


class VisemeTrajectoryGenerator:
    """
    Computes 60 FPS trajectories from phoneme alignment frames
    using the authoritative LipSyncEngine coarticulation model.
    """

    def __init__(self, fps: int = 60):
        self.fps = fps
        self.engine = LipSyncEngine(
            attack_time=0.040,
            release_time=0.060,
            min_hold_time=0.040,
            blend_overlap=0.030,
            silence_decay=0.060
        )

    def generate_trajectory(
        self,
        frames: Optional[List[VisemeFrame]] = None,
        total_duration: float = 0.0,
        chunk_id: str = "",
        viseme_frames: Optional[List[VisemeFrame]] = None,
        duration_seconds: Optional[float] = None
    ) -> VisemeTrajectory:
        """
        Converts timed VisemeFrames into a continuous 60 FPS trajectory.
        Supports both positional and flexible keyword arguments.
        """
        if frames is None and viseme_frames is not None:
            frames = viseme_frames
        if frames is None:
            frames = []
        if duration_seconds is not None:
            total_duration = duration_seconds
        if total_duration <= 0.0:
            total_duration = 0.1

        dt = 1.0 / float(self.fps)
        total_samples = int(math.ceil(total_duration * self.fps)) + 1

        if not frames:
            rest_weights = {f"Viseme_{v}": 0.0 for v in CANONICAL_VISEMES}
            rest_weights["Viseme_Rest"] = 1.0
            return VisemeTrajectory(
                chunk_id=chunk_id,
                fps=self.fps,
                total_duration=round(total_duration, 3),
                sample_count=total_samples,
                samples=[TrajectorySample(round(i * dt, 4), dict(rest_weights)) for i in range(total_samples)]
            )

        # 1. Convert VisemeFrames to LipSyncInput tokens
        lipsync_inputs: List[LipSyncInput] = []
        for f in frames:
            if f.viseme == "Rest":
                continue
            lipsync_inputs.append(LipSyncInput(
                phoneme=f.viseme,
                start_time=f.start_time,
                end_time=f.start_time + f.duration,
                confidence=f.confidence
            ))

        # 2. Sample across time at 60 FPS
        dt = 1.0 / float(self.fps)
        total_samples = int(math.ceil(total_duration * self.fps)) + 1
        samples: List[TrajectorySample] = []

        for i in range(total_samples):
            t = i * dt
            raw_weights = self.engine.evaluate(t, lipsync_inputs)

            # Map to canonical Godot blend shape names (Viseme_<NAME>)
            godot_weights: Dict[str, float] = {}
            for v_name in CANONICAL_VISEMES:
                godot_weights[f"Viseme_{v_name}"] = raw_weights.get(v_name, 0.0)

            # Compute resting weight (mouth closed when speech weights are small)
            total_speech_weight = sum(godot_weights.values())
            godot_weights["Viseme_Rest"] = max(0.0, round(1.0 - total_speech_weight, 4))

            samples.append(TrajectorySample(timestamp=round(t, 4), weights=godot_weights))

        return VisemeTrajectory(
            chunk_id=chunk_id,
            fps=self.fps,
            total_duration=round(total_duration, 3),
            sample_count=len(samples),
            samples=samples
        )


# Global singleton trajectory generator
viseme_trajectory_generator = VisemeTrajectoryGenerator()
