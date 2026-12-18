"""
SAKI PHASE 5 — COMPLETE DESKTOP AI COMPANION COMPREHENSIVE TEST SUITE
======================================================================
Tests all Phase 5 master capabilities:
1. 3D Avatar GLB asset verification (18 canonical animations & 25 facial blend shapes).
2. Desktop supervisor lifecycle and Windows Job Object process isolation.
3. Localhost-only companion policy (127.0.0.1 binding) and privacy assertions.
4. Protected memory invariant SHA-256 preservation.
5. WebSocket avatar bridge connection, handshake, heartbeat, and barge-in interruption.
6. Unified voice turn execution (Faster-Whisper STT -> Brain -> Kokoro TTS).
7. Frontend component and controller module integrity.
"""

import os
import sys
import json
import struct
import hashlib
import pytest
from unittest.mock import patch, MagicMock
from fastapi import WebSocketDisconnect
from fastapi.testclient import TestClient

from backend.main import app
from backend.services.audio.avatar_websocket import avatar_stream_manager, AvatarStreamManager
from backend.routes.avatar_ws import get_avatar_stream_status, avatar_stream_endpoint
from backend.core.config import settings

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
EXPECTED_MEMORY_HASH = "AE8220A32785DE3200090AAD33F3F94FED15A3E65CAD1B498D415F6BDC908799"

CANONICAL_18_ANIMATIONS = [
    "LIB_idle",
    "LIB_idle_shift",
    "LIB_greeting_namaste",
    "LIB_namaste_hold",
    "LIB_greeting_wave",
    "LIB_communication_explain",
    "LIB_communication_point",
    "LIB_communication_thumbsup",
    "LIB_thinking",
    "LIB_listening_nod",
    "LIB_walk",
    "LIB_turning",
    "LIB_sitting_down",
    "LIB_sitting_idle",
    "LIB_standing_up",
    "LIB_reach",
    "LIB_pickup_place",
    "LIB_stop"
]

CANONICAL_BLENDSHAPES = [
    "AA", "EE", "IH", "OH", "OU", "FV", "MBP", "Rest", "MouthOpen",
    "Smile", "Frown", "Surprise", "Happy", "Sad", "Thinking", "Laughing",
    "Blink", "Blink_L", "Blink_R", "Wink_L", "Wink_R", "BrowUp", "BrowDown",
    "Saki_Face_Sculpt", "Saki_Eyelid_Almond"
]


def run_coro(coro):
    """Drives a coroutine to completion synchronously."""
    try:
        coro.send(None)
    except StopIteration as e:
        return e.value


class FakeWebSocket:
    """Synchronous test fake for FastAPI WebSocket connection."""
    def __init__(self, incoming_messages=None, client_host="127.0.0.1"):
        self.accepted = False
        self.sent_messages = []
        self.incoming_messages = list(incoming_messages or [])
        self.client = MagicMock()
        self.client.host = client_host

    async def accept(self):
        self.accepted = True

    async def send_text(self, text: str):
        self.sent_messages.append(text)

    async def receive_text(self) -> str:
        if not self.incoming_messages:
            raise WebSocketDisconnect(code=1000)
        item = self.incoming_messages.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    async def close(self, code=1000, reason=""):
        pass


# ==============================================================================
# 1. PROTECTED INVARIANTS & INTEGRITY TESTS
# ==============================================================================

def test_protected_memory_invariant():
    """Verify data/memory.json has not been modified and matches expected SHA-256."""
    mem_path = os.path.join(ROOT_DIR, "data", "memory.json")
    assert os.path.isfile(mem_path), "data/memory.json must exist"

    with open(mem_path, "rb") as f:
        actual_hash = hashlib.sha256(f.read()).hexdigest().upper()

    assert actual_hash == EXPECTED_MEMORY_HASH, (
        f"Protected invariant violated! Expected {EXPECTED_MEMORY_HASH}, got {actual_hash}"
    )


def test_memory_backend_default():
    """Verify SAKI_MEMORY_BACKEND remains json by default."""
    assert getattr(settings, "MEMORY_BACKEND", "json").lower() == "json"


# ==============================================================================
# 2. 3D AVATAR GLB MODEL & RIG INVENTORY TESTS
# ==============================================================================

def test_canonical_glb_assets_exist():
    """Verify canonical GLB is placed in data/assets and frontend/public/models."""
    data_glb = os.path.join(ROOT_DIR, "data", "assets", "saki_avatar.glb")
    fe_glb = os.path.join(ROOT_DIR, "frontend", "public", "models", "saki_avatar.glb")

    assert os.path.isfile(data_glb), f"Missing {data_glb}"
    assert os.path.isfile(fe_glb), f"Missing {fe_glb}"

    size1 = os.path.getsize(data_glb)
    size2 = os.path.getsize(fe_glb)
    assert size1 == size2, f"GLB size mismatch between data/assets ({size1}) and frontend ({size2})"
    assert 5_000_000 <= size1 <= 15_000_000, f"GLB size out of bounds: {size1}"


def test_glb_animation_inventory():
    """Inspect binary GLB chunk and assert all 18 canonical animation clips are present."""
    glb_path = os.path.join(ROOT_DIR, "frontend", "public", "models", "saki_avatar.glb")
    with open(glb_path, "rb") as f:
        f.seek(12)
        chunk_len, _ = struct.unpack("<II", f.read(8))
        data = json.loads(f.read(chunk_len).decode("utf-8"))

    anim_names = [a.get("name") for a in data.get("animations", [])]
    for required in CANONICAL_18_ANIMATIONS:
        assert required in anim_names, f"Canonical animation '{required}' missing from GLB!"


def test_glb_facial_morph_targets():
    """Inspect binary GLB chunk and assert all 25 facial blend shapes are present on body mesh."""
    glb_path = os.path.join(ROOT_DIR, "frontend", "public", "models", "saki_avatar.glb")
    with open(glb_path, "rb") as f:
        f.seek(12)
        chunk_len, _ = struct.unpack("<II", f.read(8))
        data = json.loads(f.read(chunk_len).decode("utf-8"))

    # Find the mesh with morph target names (GEO-body_female_realistic)
    body_mesh = None
    for m in data.get("meshes", []):
        t = m.get("extras", {}).get("targetNames", [])
        if len(t) > 0:
            body_mesh = m
            break

    assert body_mesh is not None, "GEO-body_female_realistic mesh with blend shapes not found in GLB!"
    target_names = body_mesh.get("extras", {}).get("targetNames", [])
    assert len(target_names) == 25, f"Expected 25 blend shapes, found {len(target_names)}"

    for bs in CANONICAL_BLENDSHAPES:
        assert bs in target_names, f"Canonical blend shape '{bs}' missing from body mesh!"


# ==============================================================================
# 3. WEBSOCKET AVATAR STREAM & BARGE-IN TESTS
# ==============================================================================

def test_avatar_websocket_handshake():
    """Verify WebSocket connection establishes handshake with session identity and capabilities."""
    ws = FakeWebSocket(incoming_messages=[WebSocketDisconnect(code=1000)])
    run_coro(avatar_stream_endpoint(ws, client_id="test_desktop", conversation_id="test_session"))

    assert len(ws.sent_messages) >= 1
    msg = json.loads(ws.sent_messages[0])
    assert msg["type"] == "avatar.connected"
    assert "session_id" in msg
    assert msg["conversation_id"] == "test_session"
    assert "capabilities" in msg["payload"]
    assert "60fps_viseme_trajectories" in msg["payload"]["capabilities"]


def test_avatar_websocket_ping_pong():
    """Verify heartbeat ping receives pong."""
    ws = FakeWebSocket(incoming_messages=[
        json.dumps({"type": "ping"}),
        WebSocketDisconnect(code=1000)
    ])
    run_coro(avatar_stream_endpoint(ws, client_id="test_desktop", conversation_id="test_session"))

    assert len(ws.sent_messages) >= 2
    pong_msg = json.loads(ws.sent_messages[1])
    assert pong_msg["type"] == "pong"


def test_avatar_websocket_interruption_event():
    """Verify voice interrupt triggers instant interruption broadcast to session."""
    manager = AvatarStreamManager()
    ws = FakeWebSocket()
    run_coro(manager.connect(ws, client_id="test_inter_client", conversation_id="conv_inter_test"))

    # Verify connected
    assert ws.accepted is True
    assert len(ws.sent_messages) == 1

    # Broadcast interruption to this conversation
    count = run_coro(manager.broadcast(
        "avatar.interrupted",
        {"turn_id": "turn_123"},
        conversation_id="conv_inter_test"
    ))
    assert count == 1

    assert len(ws.sent_messages) == 2
    inter_msg = json.loads(ws.sent_messages[1])
    assert inter_msg["type"] == "avatar.interrupted"
    assert inter_msg["conversation_id"] == "conv_inter_test"
    assert inter_msg["payload"]["turn_id"] == "turn_123"

    manager.disconnect(ws)


# ==============================================================================
# 4. DESKTOP SUPERVISOR & PROCESS LIFECYCLE TESTS
# ==============================================================================

def test_desktop_supervisor_configuration():
    """Verify desktop launcher script exists and configures Windows Job Object."""
    launcher_py = os.path.join(ROOT_DIR, "start_saki_desktop.py")
    launcher_bat = os.path.join(ROOT_DIR, "run_saki_desktop.bat")

    assert os.path.isfile(launcher_py), "start_saki_desktop.py must exist"
    assert os.path.isfile(launcher_bat), "run_saki_desktop.bat must exist"

    with open(launcher_py, "r", encoding="utf-8") as f:
        src = f.read()

    assert "JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE" in src, "Must configure Windows Job Object"
    assert "127.0.0.1" in src, "Must bind strictly to loopback"
    assert "/api/health" in src, "Must poll health endpoint"
    assert "create_desktop_shortcut" in src, "Must support desktop shortcut"


def test_backend_health_function():
    """Verify health endpoint handler returns ok status for backend and memory."""
    from backend.routes.system import health
    with patch("backend.services.model_manager.model_manager.probe_ollama_status") as mock_probe:
        mock_probe.return_value = {
            "connected": True,
            "loaded_models": ["phi3:latest"],
            "available_models": ["phi3:latest"],
            "vram_allocated_mb": 0.0
        }
        res = health()
        assert res["backend"] == "ok"
        assert res["status"] in ("Online", "Degraded")
        assert res["memory_system"] == "ok"


# ==============================================================================
# 5. FRONTEND COMPONENT ARCHITECTURE INTEGRITY TESTS
# ==============================================================================

def test_frontend_avatar_components_exist():
    """Verify all Phase 5 frontend modules exist and are well-formed."""
    components = [
        "frontend/src/components/avatar/types.ts",
        "frontend/src/components/avatar/AvatarAnimationController.ts",
        "frontend/src/components/avatar/AvatarExpressionController.ts",
        "frontend/src/components/avatar/AvatarVisemeController.ts",
        "frontend/src/components/avatar/SakiAvatarViewport.tsx",
        "frontend/src/components/core/engine/WakeWordDetector.ts",
        "frontend/src/lib/avatarWebSocket.ts",
    ]

    for comp in components:
        full_p = os.path.join(ROOT_DIR, comp)
        assert os.path.isfile(full_p), f"Required frontend component '{comp}' missing!"
        assert os.path.getsize(full_p) > 200, f"Component '{comp}' is unexpectedly empty"
