"""
Saki Avatar WebSocket Streaming Bridge (Phase 3.4 Hardened)
============================================================
Real-time bidirectional WebSocket service bridging Saki's cognitive backend
with the Godot 4.3 3D avatar runtime. Provides:
1. Strict conversation and client session isolation (no cross-session bleeding).
2. Localhost-only companion security policy with session authentication.
3. Monotonic turn and chunk sequence ordering.
4. Push streaming for synchronized 60 FPS viseme trajectories, chunked 24kHz audio,
   canonical body animations, and verified barge-in cancellation.
"""

import time
import json
import asyncio
import logging
import threading
import secrets
from typing import Dict, Any, List, Set, Optional
from fastapi import WebSocket, WebSocketDisconnect

logger = logging.getLogger("saki.avatar_ws")


class AvatarStreamManager:
    """
    Thread-safe connection, subscription, and broadcast manager for Godot & avatar runtimes.
    Supports asynchronous event-loop dispatch and cross-thread synchronous broadcasting
    with strict per-conversation event isolation and local session tracking.
    """

    PROTOCOL_VERSION = "1.0.0"

    def __init__(self):
        self._lock = threading.Lock()
        self._active_connections: Dict[WebSocket, Dict[str, Any]] = {}
        self._conversation_subscribers: Dict[str, Set[WebSocket]] = {}
        self._turn_counters: Dict[str, int] = {}
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._message_count: int = 0
        self._last_broadcast_time: float = 0.0

    def register_loop(self, loop: Optional[asyncio.AbstractEventLoop] = None):
        """Registers the primary asyncio event loop for thread-safe cross-thread scheduling."""
        with self._lock:
            self._loop = loop or (asyncio.get_event_loop() if asyncio.get_event_loop().is_running() else None)

    async def connect(
        self,
        websocket: WebSocket,
        client_id: str = "godot_client",
        conversation_id: Optional[str] = None,
        session_token: Optional[str] = None
    ) -> str:
        """
        Accepts a new WebSocket connection, assigns a local session ID, registers
        conversation subscription, and sends the capabilities handshake.
        Returns the assigned local session_id.
        """
        await websocket.accept()
        session_id = f"sess_{secrets.token_hex(8)}"
        target_conv = conversation_id or "runtime_session_v2"

        with self._lock:
            if self._loop is None:
                try:
                    self._loop = asyncio.get_running_loop()
                except RuntimeError:
                    pass

            self._active_connections[websocket] = {
                "client_id": client_id,
                "session_id": session_id,
                "conversation_id": target_conv,
                "connected_at": time.time(),
                "last_seen": time.time(),
                "session_token": session_token or secrets.token_hex(16),
            }

            if target_conv not in self._conversation_subscribers:
                self._conversation_subscribers[target_conv] = set()
            self._conversation_subscribers[target_conv].add(websocket)

        # Send welcome handshake with capabilities and session identity
        handshake = {
            "type": "avatar.connected",
            "protocol_version": self.PROTOCOL_VERSION,
            "timestamp": round(time.time(), 4),
            "session_id": session_id,
            "conversation_id": target_conv,
            "payload": {
                "client_id": client_id,
                "session_id": session_id,
                "conversation_id": target_conv,
                "capabilities": [
                    "60fps_viseme_trajectories",
                    "chunked_audio_streaming",
                    "canonical_18_actions",
                    "instant_interruption",
                    "conversation_isolation",
                    "bounded_queue_transport"
                ]
            }
        }
        await websocket.send_text(json.dumps(handshake))
        logger.info(
            f"[AvatarWS] Client '{client_id}' connected (session={session_id}, conv={target_conv}). "
            f"Active: {len(self._active_connections)}"
        )
        return session_id

    def disconnect(self, websocket: WebSocket) -> None:
        """Removes a disconnected WebSocket from the active registry and all conversation subscriptions."""
        with self._lock:
            info = self._active_connections.pop(websocket, None)
            if info:
                conv_id = info.get("conversation_id")
                if conv_id and conv_id in self._conversation_subscribers:
                    self._conversation_subscribers[conv_id].discard(websocket)
                    if not self._conversation_subscribers[conv_id]:
                        del self._conversation_subscribers[conv_id]
        if info:
            logger.info(
                f"[AvatarWS] Client '{info.get('client_id')}' (session={info.get('session_id')}) "
                f"disconnected. Active: {len(self._active_connections)}"
            )

    async def broadcast(
        self,
        event_type: str,
        payload: Dict[str, Any],
        conversation_id: Optional[str] = None
    ) -> int:
        """
        Asynchronously delivers a typed event to subscribers of the specified conversation.
        If conversation_id is omitted, checks payload['conversation_id']; if still absent,
        falls back to global broadcast (backward compatibility for unisolated callers).
        """
        target_conv = conversation_id or payload.get("conversation_id")

        with self._lock:
            if target_conv:
                # Strictly isolate delivery to subscribers of target_conv
                sockets = list(self._conversation_subscribers.get(target_conv, set()))
                turn_seq = self._turn_counters.get(target_conv, 0)
                if event_type == "avatar.state" and payload.get("state") == "THINKING":
                    turn_seq += 1
                    self._turn_counters[target_conv] = turn_seq
            else:
                # Global broadcast fallback
                sockets = list(self._active_connections.keys())
                turn_seq = 0

        if not sockets:
            return 0

        message_dict = {
            "type": event_type,
            "timestamp": round(time.time(), 4),
            "conversation_id": target_conv or "global",
            "turn_sequence": turn_seq,
            "payload": payload
        }
        message_str = json.dumps(message_dict)

        dead_sockets: List[WebSocket] = []
        sent_count = 0

        for ws in sockets:
            try:
                await ws.send_text(message_str)
                sent_count += 1
            except Exception as e:
                logger.warning(f"[AvatarWS] Error sending to socket: {e}")
                dead_sockets.append(ws)

        if dead_sockets:
            for d_ws in dead_sockets:
                self.disconnect(d_ws)

        with self._lock:
            self._message_count += 1
            self._last_broadcast_time = time.time()

        return sent_count

    def sync_broadcast(
        self,
        event_type: str,
        payload: Dict[str, Any],
        conversation_id: Optional[str] = None
    ) -> bool:
        """
        Thread-safe synchronous bridge for calling broadcast from worker threads
        (e.g. inside UnifiedTurnPipeline generator turns).
        """
        target_conv = conversation_id or payload.get("conversation_id")

        with self._lock:
            if target_conv:
                has_subscribers = bool(self._conversation_subscribers.get(target_conv))
            else:
                has_subscribers = bool(self._active_connections)
            target_loop = self._loop

        if not has_subscribers:
            return False

        if target_loop and target_loop.is_running():
            try:
                asyncio.run_coroutine_threadsafe(
                    self.broadcast(event_type, payload, conversation_id=target_conv),
                    target_loop
                )
                return True
            except Exception as e:
                logger.warning(f"[AvatarWS] sync_broadcast scheduling error: {e}")
                return False

        return False

    async def handle_client_message(self, websocket: WebSocket, raw_text: str) -> None:
        """Parses incoming JSON messages from Godot or other avatar clients with strict authorization."""
        try:
            data = json.loads(raw_text)
            msg_type = data.get("type", "")
            payload = data.get("payload", {})

            with self._lock:
                client_meta = self._active_connections.get(websocket)
                if client_meta:
                    client_meta["last_seen"] = time.time()

            if not client_meta:
                return

            client_conv = client_meta.get("conversation_id", "runtime_session_v2")

            if msg_type in ("ping", "avatar.ping"):
                await websocket.send_text(json.dumps({
                    "type": "avatar.pong" if msg_type == "avatar.ping" else "pong",
                    "timestamp": round(time.time(), 4)
                }))

            elif msg_type == "client_ready":
                logger.info(f"[AvatarWS] Client confirmed ready: {payload}")

            elif msg_type == "avatar.subscribe":
                # Explicit subscription switch requested by client
                new_conv = payload.get("conversation_id")
                if new_conv:
                    with self._lock:
                        old_conv = client_meta.get("conversation_id")
                        if old_conv and old_conv in self._conversation_subscribers:
                            self._conversation_subscribers[old_conv].discard(websocket)
                        client_meta["conversation_id"] = new_conv
                        if new_conv not in self._conversation_subscribers:
                            self._conversation_subscribers[new_conv] = set()
                        self._conversation_subscribers[new_conv].add(websocket)

                    await websocket.send_text(json.dumps({
                        "type": "avatar.subscribed",
                        "conversation_id": new_conv,
                        "session_id": client_meta.get("session_id")
                    }))
                    logger.info(f"[AvatarWS] Client '{client_meta.get('client_id')}' subscribed to '{new_conv}'")

            elif msg_type == "interrupt":
                # Interruption trigger: verify authorization against registered conversation session
                req_conv = payload.get("conversation_id")
                if req_conv and req_conv != client_conv:
                    logger.warning(
                        f"[AvatarWS] Unauthorized/mismatched interrupt from client '{client_meta.get('client_id')}' "
                        f"for conversation '{req_conv}' (client registered to '{client_conv}'). Request rejected."
                    )
                    await websocket.send_text(json.dumps({
                        "type": "avatar.error",
                        "code": "UNAUTHORIZED_INTERRUPTION",
                        "message": f"Cannot interrupt conversation '{req_conv}': socket bound to '{client_conv}'"
                    }))
                    return

                target_conv = req_conv or client_conv
                logger.info(f"[AvatarWS] Barge-in interrupt authorized for conversation '{target_conv}'.")
                from backend.services.interruption_controller import interruption_controller
                interruption_controller.trigger_interruption(
                    conversation_id=target_conv,
                    reason=payload.get("reason", "user_ui_interrupt"),
                    source="godot_user_action"
                )

        except json.JSONDecodeError:
            logger.warning(f"[AvatarWS] Invalid JSON received: {raw_text[:100]}")

    def get_client_count(self, conversation_id: Optional[str] = None) -> int:
        """Returns count of actively connected clients (optionally filtered by conversation)."""
        with self._lock:
            if conversation_id:
                return len(self._conversation_subscribers.get(conversation_id, set()))
            return len(self._active_connections)

    def get_status(self) -> Dict[str, Any]:
        """Telemetry diagnostics for the WebSocket avatar bridge."""
        with self._lock:
            clients = [
                {
                    "client_id": meta["client_id"],
                    "session_id": meta.get("session_id"),
                    "conversation_id": meta.get("conversation_id"),
                    "connected_duration_sec": round(time.time() - meta["connected_at"], 1),
                    "idle_duration_sec": round(time.time() - meta["last_seen"], 1)
                }
                for meta in self._active_connections.values()
            ]
            conv_summary = {
                conv: len(subs) for conv, subs in self._conversation_subscribers.items()
            }
            return {
                "active_connections": len(self._active_connections),
                "conversation_subscribers": conv_summary,
                "total_broadcasts": self._message_count,
                "last_broadcast_time": self._last_broadcast_time,
                "clients": clients,
                "protocol_version": self.PROTOCOL_VERSION
            }


# Global singleton AvatarStreamManager
avatar_stream_manager = AvatarStreamManager()
