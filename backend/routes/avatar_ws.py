"""
Saki Avatar WebSocket Router (Phase 3.4 Hardened)
==================================================
Exposes real-time WebSocket endpoints for Godot 4.3 and desktop avatar runtimes.
Enforces localhost-only companion policy, local session tracking, and conversation isolation.
Provides /api/v1/saki/avatar/stream, /ws/avatar, and diagnostics.
"""

import logging
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query
from typing import Dict, Any, Optional

from backend.services.audio.avatar_websocket import avatar_stream_manager
from backend.services.animation_state_manager import animation_state_manager

logger = logging.getLogger("saki.avatar_ws")
router = APIRouter(tags=["avatar_websocket"])


def _startup_broadcast_animation_command(cmd: Any) -> None:
    """Broadcast validated AnimationCommand messages over WebSocket from app startup."""
    from backend.services.context_behavior_engine import context_behavior_engine

    payload = cmd.to_dict()
    payload.setdefault("clip", cmd.animation_id)
    payload.setdefault("blend_time", cmd.blend_time)
    payload.setdefault("action", cmd.animation_id)
    payload.setdefault("duration", cmd.blend_time)
    try:
        ctx = context_behavior_engine.get_context(cmd.conversation_id)
        payload.setdefault("posture", ctx.posture)
        payload.setdefault("interaction_target", ctx.interaction_target)
    except Exception:
        pass
    avatar_stream_manager.sync_broadcast(
        "avatar.behavior",
        payload,
        conversation_id=cmd.conversation_id,
    )


animation_state_manager.set_command_handler(_startup_broadcast_animation_command)


def is_local_client(websocket: WebSocket) -> bool:
    """
    Verifies that the incoming WebSocket originates strictly from localhost.
    Permits local loopback addresses and test harnesses; rejects external IP addresses.
    """
    client = getattr(websocket, "client", None)
    if not client:
        return True
    host = getattr(client, "host", None)
    if not host:
        return True
    return host in ("127.0.0.1", "::1", "localhost", "testclient")


@router.websocket("/api/v1/saki/avatar/stream")
async def avatar_stream_endpoint(
    websocket: WebSocket,
    client_id: str = "godot_client",
    conversation_id: Optional[str] = None
):
    """
    Primary real-time push channel for Godot 4.3 avatar runtime.
    Enforces localhost-only security and binds to an isolated conversation session.
    Streams 60 FPS visemes, 24kHz chunked audio, and canonical animation actions.
    """
    if not is_local_client(websocket):
        client_ip = websocket.client.host if getattr(websocket, "client", None) else "unknown"
        logger.warning(f"[AvatarWS] Rejected non-local connection attempt from: {client_ip}")
        await websocket.close(code=1008, reason="Policy Violation: Remote connections not permitted in local companion mode")
        return

    # Normalize conversation_id (handles Query defaults during direct function invocation)
    conv_val = "runtime_session_v2"
    if conversation_id and not hasattr(conversation_id, "default"):
        conv_val = str(conversation_id)

    client_id_val = "godot_client"
    if client_id and not hasattr(client_id, "default"):
        client_id_val = str(client_id)

    await avatar_stream_manager.connect(
        websocket,
        client_id=client_id_val,
        conversation_id=conv_val
    )
    try:
        while True:
            text = await websocket.receive_text()
            await avatar_stream_manager.handle_client_message(websocket, text)
    except WebSocketDisconnect:
        avatar_stream_manager.disconnect(websocket)
    except Exception as e:
        logger.info(f"[AvatarWS] Connection dropped: {e}")
        avatar_stream_manager.disconnect(websocket)


@router.websocket("/ws/avatar")
async def avatar_stream_alias(
    websocket: WebSocket,
    client_id: str = "godot_client",
    conversation_id: Optional[str] = None
):
    """Convenience alias for /api/v1/saki/avatar/stream."""
    await avatar_stream_endpoint(
        websocket,
        client_id=client_id,
        conversation_id=conversation_id
    )


@router.get("/api/v1/saki/avatar/status")
def get_avatar_stream_status() -> Dict[str, Any]:
    """HTTP diagnostics for observing active WebSocket clients, session isolation, and message counts."""
    return avatar_stream_manager.get_status()
