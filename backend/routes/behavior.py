"""
FastAPI Router for Saki 3D Behavior & Animation Runtime Bridge
Allows Godot runtime to fetch active behavior commands and developers to test actions.
"""

from fastapi import APIRouter, Body, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
from typing import Dict, Any, Optional
import os
from backend.models.behavior_schemas import SakiBehaviorCommandSchema, BehaviorQueueStatusSchema
from backend.services.behavior_planner import behavior_planner
from backend.services.animation_state_manager import animation_state_manager
from backend.services.context_behavior_engine import context_behavior_engine
from backend.services.proactive_behavior import proactive_behavior_manager
from backend.services.audio.avatar_websocket import avatar_stream_manager

router = APIRouter(prefix="/api/v1/saki/behavior", tags=["behavior"])


class ProactiveConfigPatch(BaseModel):
    enabled: Optional[bool] = None
    min_idle_seconds: Optional[float] = None
    global_cooldown_seconds: Optional[float] = None
    per_action_cooldown_seconds: Optional[float] = None
    respect_mic_active: Optional[bool] = None


class PhaseTransitionRequest(BaseModel):
    phase: str
    conversation_id: str = "default-session"
    interaction_mode: str = "voice"
    mic_state: str = "granted"
    intent: Optional[str] = None
    emotion: Optional[str] = "friendly"
    query: str = ""
    turn_id: Optional[str] = None
    reason: str = "client_phase_sync"


class MicPermissionRequest(BaseModel):
    conversation_id: str = "default-session"
    mic_state: str


class EnvironmentInteractionRequest(BaseModel):
    interaction: str
    conversation_id: str = "default-session"
    query: str = ""


@router.get("/current", response_model=BehaviorQueueStatusSchema)
def get_current_behavior():
    """Returns current active behavior command and queue status for Godot."""
    return behavior_planner.get_current_status()


@router.get("/speech")
def get_current_speech_status():
    """Returns real-time speech playback and viseme blendshape state for Godot lipsync."""
    from backend.services.audio import active_speech_tracker
    return active_speech_tracker.get_status()


@router.post("/trigger", response_model=SakiBehaviorCommandSchema)
def trigger_behavior_action(
    gesture: str = Body(..., embed=True),
    expression: str = Body("friendly_smile", embed=True)
):
    """Developer trigger to test specific semantic action."""
    return behavior_planner.trigger_action(gesture, expression)


@router.get("/context")
def get_context_behavior_state(conversation_id: str = "default-session") -> Dict[str, Any]:
    """Returns tracked Phase 5C conversational context, active animation, and observability metrics."""
    ctx = context_behavior_engine.get_context(conversation_id)
    return {
        "context": ctx.to_dict(),
        "animation_observability": animation_state_manager.get_observability_snapshot(),
        "proactive": proactive_behavior_manager.get_status(conversation_id),
    }


@router.post("/phase")
def transition_avatar_phase(req: PhaseTransitionRequest) -> Dict[str, Any]:
    """Coordinates LISTENING / THINKING / SPEAKING / IDLE / INTERRUPTED phase from client or harness."""
    p = req.phase.upper().strip()
    if p == "LISTENING":
        cmd = context_behavior_engine.on_user_listening(
            conversation_id=req.conversation_id,
            interaction_mode=req.interaction_mode,
            mic_state=req.mic_state,
            request_id=req.turn_id,
        )
    elif p == "THINKING":
        cmd = context_behavior_engine.on_thinking_started(
            conversation_id=req.conversation_id,
            turn_id=req.turn_id,
            query=req.query,
            intent=req.intent or "think",
            emotion=req.emotion or "thoughtful",
            interaction_mode=req.interaction_mode,
        )
    elif p == "SPEAKING":
        cmd = context_behavior_engine.on_speech_started(
            conversation_id=req.conversation_id,
            turn_id=req.turn_id,
            query=req.query,
            intent=req.intent or "explain",
            emotion=req.emotion or "friendly",
        )
    elif p == "INTERRUPTED":
        cmd = context_behavior_engine.on_interrupted(
            conversation_id=req.conversation_id,
            turn_id=req.turn_id,
            reason=req.reason,
        )
    elif p == "IDLE":
        cmd = context_behavior_engine.on_turn_completed(
            conversation_id=req.conversation_id,
            turn_id=req.turn_id,
        )
    else:
        raise HTTPException(status_code=400, detail=f"Unsupported avatar phase: {req.phase}")

    return {
        "ok": True,
        "context": context_behavior_engine.get_context(req.conversation_id).to_dict(),
        "command": cmd.to_dict() if cmd else None,
    }


@router.post("/mic-permission")
def update_mic_permission(req: MicPermissionRequest) -> Dict[str, Any]:
    ctx = context_behavior_engine.set_mic_permission(req.mic_state, req.conversation_id)
    return {"ok": True, "mic_permission_state": ctx.mic_permission_state.value}


@router.post("/interact")
def trigger_environment_interaction(req: EnvironmentInteractionRequest) -> Dict[str, Any]:
    """Triggers grounded 3D room interactions (sit_chair, stand_up, reach_table)."""
    cmd = context_behavior_engine.trigger_environment_interaction(
        interaction=req.interaction,
        conversation_id=req.conversation_id,
        query=req.query,
    )
    ctx = context_behavior_engine.get_context(req.conversation_id)
    return {
        "ok": True,
        "context": ctx.to_dict(),
        "command": cmd.to_dict() if cmd else None,
    }


@router.get("/proactive/status")
def get_proactive_status(conversation_id: str = "default-session") -> Dict[str, Any]:
    return proactive_behavior_manager.get_status(conversation_id)


@router.post("/proactive/config")
def update_proactive_config(patch: ProactiveConfigPatch) -> Dict[str, Any]:
    cfg = proactive_behavior_manager.update_config(
        enabled=patch.enabled,
        min_idle_seconds=patch.min_idle_seconds,
        global_cooldown_seconds=patch.global_cooldown_seconds,
        per_action_cooldown_seconds=patch.per_action_cooldown_seconds,
        respect_mic_active=patch.respect_mic_active,
    )
    return {"ok": True, "config": cfg.to_dict()}


@router.post("/proactive/evaluate")
def evaluate_proactive_tick(conversation_id: str = "default-session", force: bool = False) -> Dict[str, Any]:
    res = proactive_behavior_manager.evaluate_and_trigger(conversation_id=conversation_id, force=force)
    if res.get("triggered") and res.get("payload"):
        avatar_stream_manager.sync_broadcast("avatar.proactive", res["payload"], conversation_id=conversation_id)
    return res


@router.get("/candidate-model")
def get_isolated_candidate_model():
    """Serves the isolated Phase 8 candidate GLB (with 25 SAKI_* clips) without altering production GLB."""
    glb_path = os.path.abspath(
        os.path.join(
            os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
            "frontend",
            "public",
            "models",
            "saki_avatar_candidate.glb",
        )
    )
    if not os.path.isfile(glb_path):
        raise HTTPException(status_code=404, detail="Isolated candidate GLB not found")
    return FileResponse(glb_path, media_type="model/gltf-binary", filename="saki_avatar_candidate.glb")


@router.get("/phase5c-model")
def get_isolated_phase5c_model():
    """Serves the isolated Phase 5C candidate GLB, falling back to the active candidate GLB if pruned."""
    root_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    candidates = [
        os.path.join(root_dir, "working", "phase5", "phase5c", "assets", "saki_avatar_phase5c.glb"),
        os.path.join(root_dir, "frontend", "public", "models", "saki_avatar_candidate.glb"),
        os.path.join(root_dir, "frontend", "public", "models", "saki_avatar.glb"),
    ]
    for glb_path in candidates:
        if os.path.isfile(glb_path):
            return FileResponse(glb_path, media_type="model/gltf-binary", filename=os.path.basename(glb_path))
    raise HTTPException(status_code=404, detail="Isolated Phase 5C candidate GLB not built")

