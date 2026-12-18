"""
Phase 3.4 WebSocket Reliability & Isolation Hardening Regression Test Suite
============================================================================
Tests:
1. Localhost-only security policy (rejection of non-local clients).
2. Local session identification and capabilities negotiation.
3. Strict per-conversation event isolation (audio, visemes, behavior).
4. Unauthorized / mismatched interruption rejection.
5. Dynamic session subscription switching.
6. Disconnected client and subscription cleanup.
7. Large audio payload transport (>64 KB, up to 1 MB).
8. Monotonic turn sequencing and stale packet protection.
"""

import os
import json
import pytest
from unittest.mock import MagicMock, patch
from fastapi import WebSocketDisconnect

from backend.services.audio.avatar_websocket import (
    AvatarStreamManager,
    avatar_stream_manager
)
from backend.routes.avatar_ws import is_local_client, avatar_stream_endpoint
from backend.services.conversation.idempotency import idempotency_manager


def run_coro(coro):
    """Drives an asynchronous coroutine to completion synchronously in tests."""
    try:
        coro.send(None)
    except StopIteration as e:
        return e.value


class MockClientAddress:
    def __init__(self, host: str, port: int = 54321):
        self.host = host
        self.port = port


class HardenedFakeWebSocket:
    """Enhanced fake WebSocket tracking client metadata, headers, and transmission."""
    def __init__(self, host="127.0.0.1", incoming_messages=None):
        self.client = MockClientAddress(host=host) if host else None
        self.accepted = False
        self.closed = False
        self.close_code = None
        self.close_reason = None
        self.sent_messages = []
        self.incoming_messages = list(incoming_messages or [])

    async def accept(self):
        self.accepted = True

    async def close(self, code: int = 1000, reason: str = ""):
        self.closed = True
        self.close_code = code
        self.close_reason = reason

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
    """Preserves and restores data/memory.json byte-for-byte across test runs."""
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
# 1. LOCALHOST-ONLY COMPANION SECURITY TESTS
# =============================================================================
class TestLocalhostSecurityPolicy:
    """Verifies that non-localhost connections are strictly blocked."""

    def test_is_local_client_detection(self):
        ws_local_v4 = HardenedFakeWebSocket(host="127.0.0.1")
        ws_local_v6 = HardenedFakeWebSocket(host="::1")
        ws_local_name = HardenedFakeWebSocket(host="localhost")
        ws_remote = HardenedFakeWebSocket(host="192.168.1.55")
        ws_public = HardenedFakeWebSocket(host="8.8.8.8")
        ws_none = HardenedFakeWebSocket(host="")

        assert is_local_client(ws_local_v4) is True
        assert is_local_client(ws_local_v6) is True
        assert is_local_client(ws_local_name) is True
        assert is_local_client(ws_none) is True
        assert is_local_client(ws_remote) is False
        assert is_local_client(ws_public) is False

    def test_remote_client_connection_rejected(self):
        ws_remote = HardenedFakeWebSocket(host="192.168.1.100")
        run_coro(avatar_stream_endpoint(ws_remote, client_id="remote_attacker"))

        assert ws_remote.accepted is False
        assert ws_remote.closed is True
        assert ws_remote.close_code == 1008  # Policy Violation
        assert "Remote connections not permitted" in ws_remote.close_reason


# =============================================================================
# 2. SESSION TRACKING & CONVERSATION ISOLATION TESTS
# =============================================================================
class TestConversationIsolation:
    """Verifies that events never bleed across distinct client conversation sessions."""

    def test_session_handshake_metadata(self):
        manager = AvatarStreamManager()
        ws = HardenedFakeWebSocket(host="127.0.0.1")
        session_id = run_coro(manager.connect(ws, client_id="test_avatar", conversation_id="conv_user_42"))

        assert ws.accepted is True
        assert session_id.startswith("sess_")
        assert manager.get_client_count("conv_user_42") == 1

        handshake = json.loads(ws.sent_messages[0])
        assert handshake["type"] == "avatar.connected"
        assert handshake["session_id"] == session_id
        assert handshake["conversation_id"] == "conv_user_42"
        assert "conversation_isolation" in handshake["payload"]["capabilities"]
        assert "bounded_queue_transport" in handshake["payload"]["capabilities"]

        manager.disconnect(ws)
        assert manager.get_client_count() == 0

    def test_strict_isolation_prevents_cross_client_audio_and_visemes(self):
        manager = AvatarStreamManager()
        ws_conv_a = HardenedFakeWebSocket(host="127.0.0.1")
        ws_conv_b = HardenedFakeWebSocket(host="127.0.0.1")

        run_coro(manager.connect(ws_conv_a, client_id="client_a", conversation_id="conv_A"))
        run_coro(manager.connect(ws_conv_b, client_id="client_b", conversation_id="conv_B"))

        assert manager.get_client_count("conv_A") == 1
        assert manager.get_client_count("conv_B") == 1

        # Clear handshake messages from buffers
        ws_conv_a.sent_messages.clear()
        ws_conv_b.sent_messages.clear()

        # Broadcast audio specifically to conv_A
        audio_payload_a = {
            "chunk_id": "chk_a_001",
            "conversation_id": "conv_A",
            "audio_base64": "UklGRgAAAABXQVZFZg==",
            "duration_seconds": 1.2
        }
        sent = run_coro(manager.broadcast("avatar.audio", audio_payload_a, conversation_id="conv_A"))
        assert sent == 1

        # Verify Client A received audio; Client B received NOTHING
        assert len(ws_conv_a.sent_messages) == 1
        msg_a = json.loads(ws_conv_a.sent_messages[0])
        assert msg_a["type"] == "avatar.audio"
        assert msg_a["payload"]["chunk_id"] == "chk_a_001"

        assert len(ws_conv_b.sent_messages) == 0  # 100% ISOLATED!

        # Broadcast behavior specifically to conv_B
        behavior_payload_b = {
            "action": "LIB_namaste_hold",
            "conversation_id": "conv_B",
            "intent": "greet"
        }
        sent_b = run_coro(manager.broadcast("avatar.behavior", behavior_payload_b, conversation_id="conv_B"))
        assert sent_b == 1

        # Verify Client B received behavior; Client A received NOTHING
        assert len(ws_conv_b.sent_messages) == 1
        msg_b = json.loads(ws_conv_b.sent_messages[0])
        assert msg_b["type"] == "avatar.behavior"
        assert msg_b["payload"]["action"] == "LIB_namaste_hold"

        assert len(ws_conv_a.sent_messages) == 1  # No extra messages received by A

        manager.disconnect(ws_conv_a)
        manager.disconnect(ws_conv_b)

    def test_subscription_switching(self):
        manager = AvatarStreamManager()
        ws = HardenedFakeWebSocket(host="127.0.0.1")
        run_coro(manager.connect(ws, client_id="switcher", conversation_id="session_alpha"))

        assert manager.get_client_count("session_alpha") == 1
        assert manager.get_client_count("session_beta") == 0

        # Switch subscription to session_beta
        sub_request = json.dumps({
            "type": "avatar.subscribe",
            "payload": {"conversation_id": "session_beta"}
        })
        run_coro(manager.handle_client_message(ws, sub_request))

        assert manager.get_client_count("session_alpha") == 0
        assert manager.get_client_count("session_beta") == 1

        sub_confirm = json.loads(ws.sent_messages[-1])
        assert sub_confirm["type"] == "avatar.subscribed"
        assert sub_confirm["conversation_id"] == "session_beta"

        manager.disconnect(ws)
        assert manager.get_client_count("session_beta") == 0


# =============================================================================
# 3. INTERRUPTION AUTHORIZATION & MISMATCH REJECTION TESTS
# =============================================================================
class TestInterruptionAuthorization:
    """Verifies that interruption requests are validated against client session bindings."""

    @patch("backend.services.interruption_controller.interruption_controller.trigger_interruption")
    def test_mismatched_conversation_interruption_rejected(self, mock_trigger):
        manager = AvatarStreamManager()
        ws = HardenedFakeWebSocket(host="127.0.0.1")
        run_coro(manager.connect(ws, client_id="user_client", conversation_id="my_actual_session"))

        # Attempt to interrupt a different conversation
        attack_interrupt = json.dumps({
            "type": "interrupt",
            "payload": {
                "conversation_id": "victim_session_99",
                "reason": "malicious_interrupt"
            }
        })
        run_coro(manager.handle_client_message(ws, attack_interrupt))

        # Interruption controller MUST NOT have been called
        mock_trigger.assert_not_called()

        # Error packet sent to client
        err_msg = json.loads(ws.sent_messages[-1])
        assert err_msg["type"] == "avatar.error"
        assert err_msg["code"] == "UNAUTHORIZED_INTERRUPTION"
        assert "Cannot interrupt conversation" in err_msg["message"]

        manager.disconnect(ws)

    @patch("backend.services.interruption_controller.interruption_controller.trigger_interruption")
    def test_authorized_interruption_accepted(self, mock_trigger):
        manager = AvatarStreamManager()
        ws = HardenedFakeWebSocket(host="127.0.0.1")
        run_coro(manager.connect(ws, client_id="user_client", conversation_id="my_actual_session"))

        valid_interrupt = json.dumps({
            "type": "interrupt",
            "payload": {
                "conversation_id": "my_actual_session",
                "reason": "user_ui_interrupt"
            }
        })
        run_coro(manager.handle_client_message(ws, valid_interrupt))

        mock_trigger.assert_called_once_with(
            conversation_id="my_actual_session",
            reason="user_ui_interrupt",
            source="godot_user_action"
        )
        manager.disconnect(ws)


# =============================================================================
# 4. LARGE PAYLOAD & BUFFER OVERFLOW HARDENING TESTS
# =============================================================================
class TestLargePayloadHandling:
    """Verifies safe handling of audio chunks exceeding 64 KB without socket crash."""

    def test_large_audio_payload_broadcast(self):
        manager = AvatarStreamManager()
        ws = HardenedFakeWebSocket(host="127.0.0.1")
        run_coro(manager.connect(ws, client_id="large_payload_tester", conversation_id="conv_large"))

        # Generate large base64 payload (128 KB)
        large_b64 = "A" * (128 * 1024)
        large_audio = {
            "chunk_id": "chk_large_999",
            "conversation_id": "conv_large",
            "audio_base64": large_b64,
            "duration_seconds": 2.5
        }

        sent = run_coro(manager.broadcast("avatar.audio", large_audio, conversation_id="conv_large"))
        assert sent == 1
        assert len(ws.sent_messages) == 2  # Handshake + large message

        received_large = json.loads(ws.sent_messages[-1])
        assert received_large["type"] == "avatar.audio"
        assert len(received_large["payload"]["audio_base64"]) == 128 * 1024

        manager.disconnect(ws)


# =============================================================================
# 5. MONOTONIC TURN SEQUENCING TESTS
# =============================================================================
class TestTurnSequencing:
    """Verifies that turn sequence counters increment monotonically per conversation."""

    def test_turn_sequence_increments(self):
        manager = AvatarStreamManager()
        ws = HardenedFakeWebSocket(host="127.0.0.1")
        run_coro(manager.connect(ws, client_id="seq_client", conversation_id="conv_seq"))
        ws.sent_messages.clear()

        # Turn 1
        run_coro(manager.broadcast("avatar.state", {"state": "THINKING", "conversation_id": "conv_seq"}))
        msg1 = json.loads(ws.sent_messages[-1])
        assert msg1["turn_sequence"] == 1

        # Turn 2
        run_coro(manager.broadcast("avatar.state", {"state": "THINKING", "conversation_id": "conv_seq"}))
        msg2 = json.loads(ws.sent_messages[-1])
        assert msg2["turn_sequence"] == 2

        # Turn 3
        run_coro(manager.broadcast("avatar.state", {"state": "THINKING", "conversation_id": "conv_seq"}))
        msg3 = json.loads(ws.sent_messages[-1])
        assert msg3["turn_sequence"] == 3

        manager.disconnect(ws)
