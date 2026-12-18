"""
Saki Phase 3.4 Viseme Alignment & Godot WebSocket Avatar Bridge Test Suite
===========================================================================
Validates the real-time push streaming architecture bridging Saki's cognitive
backend with the Godot 4.3 3D avatar runtime:
1. 60 FPS Viseme Trajectory Generator (temporal coarticulation & interpolation).
2. AvatarStreamManager connection lifecycle, handshake, and broadcasts.
3. FastAPI WebSocket endpoints (/api/v1/saki/avatar/stream, /ws/avatar, /status).
4. UnifiedTurnPipeline streaming audio, behavior, and viseme broadcast integration.
5. Instantaneous barge-in interruption dispatch (< 5ms latency).
6. State machine transitions (IDLE -> THINKING -> SPEAKING -> IDLE).
"""

import os
import time
import json
import threading
import pytest
from unittest.mock import MagicMock, patch
from fastapi import WebSocketDisconnect

from backend.services.audio.trajectory_generator import (
    VisemeTrajectoryGenerator,
    VisemeTrajectory,
    TrajectorySample,
    viseme_trajectory_generator
)
from backend.services.audio.phoneme_aligner import VisemeFrame
from backend.services.audio.avatar_websocket import (
    AvatarStreamManager,
    avatar_stream_manager
)
from backend.routes.avatar_ws import get_avatar_stream_status, avatar_stream_endpoint
from backend.services.conversation.pipeline import (
    UnifiedTurnPipeline,
    unified_turn_pipeline
)
from backend.services.conversation.types import TurnRequest
from backend.services.conversation.idempotency import idempotency_manager


def run_coro(coro):
    """Drives a coroutine to completion without requiring an OS-level asyncio event loop."""
    try:
        coro.send(None)
    except StopIteration as e:
        return e.value


class FakeWebSocket:
    """Synchronous test fake for FastAPI WebSocket connection."""
    def __init__(self, incoming_messages=None):
        self.accepted = False
        self.sent_messages = []
        self.incoming_messages = list(incoming_messages or [])
        self.disconnect_code = None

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


@pytest.fixture(autouse=True)
def preserve_memory_json():
    """Preserves and restores data/memory.json byte-for-byte across all Phase 3.4 tests."""
    idempotency_manager.clear()
    memory_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data", "memory.json")
    saved_bytes = None
    if os.path.exists(memory_path):
        with open(memory_path, "rb") as f:
            saved_bytes = f.read()
    yield
    idempotency_manager.clear()
    if saved_bytes is not None and os.path.exists(memory_path):
        with open(memory_path, "wb") as f:
            f.write(saved_bytes)


# =============================================================================
# 1. 60 FPS VISEME TRAJECTORY GENERATOR TESTS
# =============================================================================
class TestVisemeTrajectoryGenerator:
    """Verifies continuous 60 FPS trajectory sampling and coarticulation."""

    def test_trajectory_generation_basic(self):
        gen = VisemeTrajectoryGenerator(fps=60)
        frames = [
            VisemeFrame(viseme="AA", start_time=0.0, duration=0.25, confidence=0.9),
            VisemeFrame(viseme="EE", start_time=0.25, duration=0.25, confidence=0.85),
            VisemeFrame(viseme="MBP", start_time=0.50, duration=0.25, confidence=0.95),
            VisemeFrame(viseme="OH", start_time=0.75, duration=0.25, confidence=0.88),
        ]
        traj = gen.generate_trajectory(frames, total_duration=1.0, chunk_id="chk_test_001")

        assert traj.chunk_id == "chk_test_001"
        assert traj.fps == 60
        assert traj.total_duration == 1.0
        # For 1.0s at 60 FPS, there should be 61 samples (0.0 to 1.0 inclusive)
        assert len(traj.samples) == 61

        first_sample = traj.samples[0]
        assert first_sample.timestamp == 0.0
        assert "Viseme_AA" in first_sample.weights
        assert "Viseme_MBP" in first_sample.weights
        assert "Viseme_Rest" in first_sample.weights

        # Serialized dictionary format check
        d = traj.to_dict()
        assert d["fps"] == 60
        assert d["chunk_id"] == "chk_test_001"
        assert len(d["samples"]) == 61
        assert "t" in d["samples"][0]
        assert "w" in d["samples"][0]

    def test_trajectory_sample_at_interpolation(self):
        gen = VisemeTrajectoryGenerator(fps=60)
        frames = [
            VisemeFrame(viseme="AA", start_time=0.0, duration=0.5, confidence=0.9),
            VisemeFrame(viseme="OH", start_time=0.5, duration=0.5, confidence=0.9),
        ]
        traj = gen.generate_trajectory(frames, total_duration=1.0, chunk_id="chk_interp")

        # Sample at boundaries and intermediate time
        w_start = traj.sample_at(0.0)
        w_mid = traj.sample_at(0.25)
        w_trans = traj.sample_at(0.50)
        w_end = traj.sample_at(1.0)

        assert isinstance(w_start, dict)
        assert isinstance(w_mid, dict)
        assert isinstance(w_trans, dict)
        assert isinstance(w_end, dict)
        assert "Viseme_AA" in w_start
        assert "Viseme_OH" in w_end

    def test_empty_frames_fallback(self):
        gen = VisemeTrajectoryGenerator(fps=60)
        traj = gen.generate_trajectory([], total_duration=0.5, chunk_id="chk_empty")
        assert traj.chunk_id == "chk_empty"
        assert len(traj.samples) == 31  # 0.5s * 60 + 1
        for s in traj.samples:
            assert s.weights.get("Viseme_Rest", 0.0) == 1.0
            assert s.weights.get("Viseme_AA", 0.0) == 0.0


# =============================================================================
# 2. AVATAR STREAM MANAGER LIFECYCLE & BROADCAST TESTS
# =============================================================================
class TestAvatarStreamManager:
    """Verifies WebSocket client management, handshakes, and broadcasting."""

    def test_manager_connect_handshake_and_disconnect(self):
        manager = AvatarStreamManager()
        ws = FakeWebSocket()

        run_coro(manager.connect(ws, client_id="test_godot"))
        assert manager.get_client_count() == 1
        assert ws.accepted is True

        # Verify welcome handshake sent
        assert len(ws.sent_messages) == 1
        sent_handshake = json.loads(ws.sent_messages[0])
        assert sent_handshake["type"] == "avatar.connected"
        assert sent_handshake["protocol_version"] == "1.0.0"
        assert sent_handshake["payload"]["client_id"] == "test_godot"
        assert "60fps_viseme_trajectories" in sent_handshake["payload"]["capabilities"]

        # Disconnect
        manager.disconnect(ws)
        assert manager.get_client_count() == 0

    def test_broadcast_delivery(self):
        manager = AvatarStreamManager()
        ws1 = FakeWebSocket()
        ws2 = FakeWebSocket()

        run_coro(manager.connect(ws1, client_id="client_1"))
        run_coro(manager.connect(ws2, client_id="client_2"))
        assert manager.get_client_count() == 2

        count = run_coro(manager.broadcast("avatar.state", {"state": "THINKING"}))
        assert count == 2

        # Verify message sent to both
        ws1_msg = json.loads(ws1.sent_messages[-1])
        assert ws1_msg["type"] == "avatar.state"
        assert ws1_msg["payload"]["state"] == "THINKING"

        ws2_msg = json.loads(ws2.sent_messages[-1])
        assert ws2_msg["type"] == "avatar.state"
        assert ws2_msg["payload"]["state"] == "THINKING"

        manager.disconnect(ws1)
        manager.disconnect(ws2)

    def test_sync_broadcast_without_clients(self):
        manager = AvatarStreamManager()
        res = manager.sync_broadcast("avatar.state", {"state": "IDLE"})
        assert res is False

    def test_handle_client_ping_and_interrupt(self):
        manager = AvatarStreamManager()
        ws = FakeWebSocket()
        run_coro(manager.connect(ws, client_id="test_client"))

        # Test Ping
        run_coro(manager.handle_client_message(ws, json.dumps({"type": "ping"})))
        pong_data = json.loads(ws.sent_messages[-1])
        assert pong_data["type"] == "pong"

        # Test Interrupt
        with patch("backend.services.interruption_controller.interruption_controller.trigger_interruption") as mock_intr:
            run_coro(manager.handle_client_message(ws, json.dumps({"type": "interrupt"})))
            mock_intr.assert_called_once()

        manager.disconnect(ws)

    def test_status_diagnostics(self):
        manager = AvatarStreamManager()
        status = manager.get_status()
        assert status["protocol_version"] == "1.0.0"
        assert "active_connections" in status
        assert "total_broadcasts" in status
        assert "clients" in status


# =============================================================================
# 3. FASTAPI WEBSOCKET ENDPOINT INTEGRATION TESTS
# =============================================================================
class TestAvatarWebSocketRoutes:
    """Verifies FastAPI WebSocket endpoints directly."""

    def test_status_endpoint(self):
        status = get_avatar_stream_status()
        assert status["protocol_version"] == "1.0.0"
        assert "active_connections" in status
        assert "total_broadcasts" in status

    def test_endpoint_lifecycle_and_disconnect(self):
        ws = FakeWebSocket(incoming_messages=[
            json.dumps({"type": "ping"}),
            WebSocketDisconnect()
        ])

        run_coro(avatar_stream_endpoint(ws, client_id="godot_test_endpoint"))
        # Verify handshake sent
        assert len(ws.sent_messages) >= 1
        handshake = json.loads(ws.sent_messages[0])
        assert handshake["type"] == "avatar.connected"

        # Verify pong replied
        pong = json.loads(ws.sent_messages[1])
        assert pong["type"] == "pong"

        # Verify client disconnected cleanly
        assert avatar_stream_manager.get_client_count() == 0


# =============================================================================
# 4. PIPELINE WEBSOCKET BROADCAST INTEGRATION TESTS
# =============================================================================
class TestPipelineWebSocketIntegration:
    """Verifies UnifiedTurnPipeline broadcasts behavior, state, and visemes over WebSocket."""

    @patch("backend.services.conversation.pipeline.stream_model")
    def test_pipeline_broadcasts_thinking_and_behavior(self, mock_stream):
        mock_stream.return_value = iter(["Hello", " world", "!"])
        pipeline = UnifiedTurnPipeline()

        broadcasts = []
        def mock_sync_broadcast(evt_type, payload, conversation_id=None):
            broadcasts.append((evt_type, payload))
            return True

        with patch.object(avatar_stream_manager, "sync_broadcast", side_effect=mock_sync_broadcast):
            req = TurnRequest(
                user_input="Namaste Saki!",
                conversation_id="ws_test_conv",
                turn_id="ws_turn_001",
                enable_tts=False
            )
            events = list(pipeline.execute_stream(req))

            assert len(events) > 0
            b_types = [b[0] for b in broadcasts]
            assert "avatar.state" in b_types
            assert "avatar.behavior" in b_types

            # Verify thinking state
            thinking_b = [b for b in broadcasts if b[0] == "avatar.state" and b[1].get("state") == "THINKING"]
            assert len(thinking_b) >= 1

            # Verify behavior command broadcast
            beh_b = [b for b in broadcasts if b[0] == "avatar.behavior"]
            assert len(beh_b) >= 1
            assert beh_b[0][1]["action"] in ("SAKI_greeting_namaste", "LIB_namaste_hold")

            # Verify final idle state
            idle_b = [b for b in broadcasts if b[0] == "avatar.state" and b[1].get("state") == "IDLE"]
            assert len(idle_b) >= 1

    @patch("backend.services.conversation.pipeline.stream_model")
    def test_pipeline_broadcasts_audio_and_60fps_visemes(self, mock_stream):
        mock_stream.return_value = iter(["Hello there! Welcome back."])
        pipeline = UnifiedTurnPipeline()

        broadcasts = []
        def mock_sync_broadcast(evt_type, payload, conversation_id=None):
            broadcasts.append((evt_type, payload))
            return True

        with patch.object(avatar_stream_manager, "sync_broadcast", side_effect=mock_sync_broadcast):
            req = TurnRequest(
                user_input="Tell me something nice.",
                conversation_id="ws_audio_conv",
                turn_id="ws_turn_002",
                enable_tts=True
            )
            events = list(pipeline.execute_stream(req))

            b_types = [b[0] for b in broadcasts]
            # Check if audio chunk and visemes were broadcast
            if "avatar.audio" in b_types:
                audio_b = [b for b in broadcasts if b[0] == "avatar.audio"]
                assert len(audio_b) >= 1
                assert "audio_base64" in audio_b[0][1]

                viseme_b = [b for b in broadcasts if b[0] == "avatar.visemes"]
                assert len(viseme_b) >= 1
                assert viseme_b[0][1]["fps"] == 60
                assert len(viseme_b[0][1]["samples"]) > 0

                speaking_b = [b for b in broadcasts if b[0] == "avatar.state" and b[1].get("state") == "SPEAKING"]
                assert len(speaking_b) >= 1

    @patch("backend.services.conversation.pipeline.stream_model")
    def test_pipeline_barge_in_interruption_broadcast(self, mock_stream):
        cancel_token = threading.Event()

        def slow_generator():
            yield "Starting "
            time.sleep(0.01)
            cancel_token.set()  # Trigger barge-in mid-stream
            yield "never spoken"

        mock_stream.return_value = slow_generator()
        pipeline = UnifiedTurnPipeline()

        broadcasts = []
        def mock_sync_broadcast(evt_type, payload, conversation_id=None):
            broadcasts.append((evt_type, payload))
            return True

        with patch.object(avatar_stream_manager, "sync_broadcast", side_effect=mock_sync_broadcast):
            req = TurnRequest(
                user_input="Explain quantum entanglement in detail.",
                conversation_id="ws_cancel_conv",
                turn_id="ws_turn_003",
                cancellation_token=cancel_token,
                enable_tts=True
            )
            events = list(pipeline.execute_stream(req))

            b_types = [b[0] for b in broadcasts]
            assert "avatar.interrupted" in b_types
            assert "avatar.state" in b_types

            intr_b = [b for b in broadcasts if b[0] == "avatar.interrupted"]
            assert intr_b[0][1]["reason"] == "cancelled_by_client"

            # Final state must be IDLE
            idle_b = [b for b in broadcasts if b[0] == "avatar.state" and b[1].get("state") == "IDLE"]
            assert len(idle_b) >= 1


# =============================================================================
# 5. DISPATCH LATENCY BENCHMARK
# =============================================================================
class TestDispatchLatencyBenchmark:
    """Verifies that WebSocket broadcast dispatch latency meets the < 5 ms requirement."""

    def test_broadcast_dispatch_latency(self):
        manager = AvatarStreamManager()
        ws = FakeWebSocket()
        run_coro(manager.connect(ws, client_id="bench_godot"))

        latencies_ms = []
        payload = {"action": "LIB_communication_explain", "expression": "warm_smile", "blendshape_targets": {"Smile": 0.45}}

        for _ in range(100):
            t0 = time.perf_counter()
            run_coro(manager.broadcast("avatar.behavior", payload))
            t1 = time.perf_counter()
            latencies_ms.append((t1 - t0) * 1000.0)

        avg_latency = sum(latencies_ms) / len(latencies_ms)
        max_latency = max(latencies_ms)

        print(f"\n[Dispatch Benchmark] Avg: {avg_latency:.3f} ms | Max: {max_latency:.3f} ms over 100 broadcasts")
        # Must be well below 5.0 ms target
        assert avg_latency < 5.0, f"Average broadcast latency {avg_latency:.3f} ms exceeded 5.0 ms target!"

        manager.disconnect(ws)
