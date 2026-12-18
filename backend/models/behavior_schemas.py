"""
Saki Semantic Behavior & Body Language Schema
Defines the structured behavior vocabulary for LLM-driven animation,
facial expressions, gaze, and posture in the Godot 3D runtime.
"""

from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field


class SakiBehaviorCommandSchema(BaseModel):
    """
    Structured Behavior Command emitted by Saki's Cognitive Backend / LLM
    and consumed by the Godot 3D Animation Runtime.
    """
    intent: str = Field(
        default="explain",
        description="Semantic conversational intent: explain, listen, acknowledge, think, greet, react, idle"
    )
    emotion: str = Field(
        default="friendly",
        description="Emotional tone: neutral, friendly, empathetic, playful, focused, thoughtful, celebrating"
    )
    expression: str = Field(
        default="friendly_smile",
        description="Facial expression: neutral, friendly_smile, warm_smile, thinking_brow, surprised, concerned"
    )
    gaze: str = Field(
        default="user",
        description="Gaze target: user, thinking_away, downward_reflective, glance_left, glance_right"
    )
    head_action: str = Field(
        default="gentle_nod",
        description="Head motion: none, gentle_nod, double_nod, curious_tilt, slow_shake"
    )
    gesture: str = Field(
        default="open_palm_explain",
        description="Primary gesture: none, open_palm_explain, two_hand_explain, point_forward, namaste, wave, thinking_chin, thumbs_up"
    )
    posture: str = Field(
        default="neutral_standing",
        description="Base posture: neutral_standing, weight_shift_left, weight_shift_right, attentive_lean"
    )
    gesture_intensity: float = Field(
        default=0.60,
        ge=0.0,
        le=1.0,
        description="Normalized gesture amplitude / blend weight 0.0 to 1.0"
    )
    duration: float = Field(
        default=2.5,
        ge=0.5,
        le=10.0,
        description="Target duration in seconds"
    )
    priority: str = Field(
        default="normal",
        description="Priority level: low, normal, high, interrupt"
    )
    resolved_clip: Optional[str] = Field(
        default="LIB_communication_explain",
        description="Authoritative resolved Godot animation clip"
    )
    blendshape_targets: Optional[Dict[str, float]] = Field(
        default_factory=lambda: {"Smile": 0.32},
        description="Resolved facial shape key weights"
    )


class BehaviorQueueStatusSchema(BaseModel):
    """Status of the runtime behavior queue."""
    current_action: SakiBehaviorCommandSchema
    state: str = Field(default="IDLE", description="IDLE, LISTENING, THINKING, SPEAKING, TRANSITIONING")
    queue_length: int = 0
    history: List[str] = Field(default_factory=list)
    speech_status: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Active speech synthesis and viseme frame playback status for real-time lipsync"
    )

