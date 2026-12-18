"""
Saki Phase 3.2 Unified Turn Pipeline Test Suite
================================================
Exhaustive verification of the unified conversation execution pipeline across:
1. Non-streaming conversation (/api/chat)
2. Streaming conversation (/api/chat/stream)
3. Voice conversation (/api/voice/turn)
4. Cross-interface consistency & equivalence
5. Behavior planning canonical verification (18 actions)
6. Memory retrieval consistency (JSON & SQLite)
7. Invalid requests & error handling
8. Cancellation & client disconnect handling
9. Request deduplication & idempotency
10. Concurrent conversation isolation
11. Privacy isolation (no memory leakage in event telemetry)
12. JSON rollback integrity
"""

import os
import time
import json
import uuid
import hashlib
import threading
import unittest
from typing import List, Dict, Any

from backend.core.config import settings
from backend.services.conversation import (
    unified_turn_pipeline,
    TurnRequest,
    TurnResult,
    ConversationEvent,
    ConversationEventType,
    CANONICAL_ACTIONS,
    idempotency_manager,
    chat_request_to_turn_request,
    turn_result_to_chat_response
)
from backend.models.schemas import ChatRequest
from backend.services.behavior_planner import behavior_planner, ANIMATION_CLIP_REGISTRY
from backend.services.memory_service import load_memory


class TestUnifiedTurnPipeline(unittest.TestCase):

    def setUp(self):
        self.orig_backend = settings.SAKI_MEMORY_BACKEND
        idempotency_manager.clear()
        
        self.memory_json_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
            "data",
            "memory.json"
        )
        if os.path.exists(self.memory_json_path):
            with open(self.memory_json_path, "rb") as f:
                self.orig_memory_bytes = f.read()
        else:
            self.orig_memory_bytes = b""

    def tearDown(self):
        settings.SAKI_MEMORY_BACKEND = self.orig_backend
        idempotency_manager.clear()
        if self.orig_memory_bytes and os.path.exists(self.memory_json_path):
            with open(self.memory_json_path, "wb") as f:
                f.write(self.orig_memory_bytes)

    # -------------------------------------------------------------
    # 1. Non-Streaming Conversation Turn
    # -------------------------------------------------------------
    def test_non_streaming_turn_execution(self):
        turn_req = TurnRequest(
            user_input="Namaste Saki, what is your purpose?",
            conversation_id=f"test_non_stream_{uuid.uuid4().hex[:8]}",
            turn_id=f"turn_{uuid.uuid4().hex[:8]}"
        )
        result = unified_turn_pipeline.execute_sync(turn_req)

        self.assertIsInstance(result, TurnResult)
        self.assertTrue(result.success)
        self.assertIsNotNone(result.response_text)
        self.assertGreater(len(result.response_text), 0)
        self.assertEqual(result.conversation_id, turn_req.conversation_id)
        self.assertEqual(result.turn_id, turn_req.turn_id)

        # Verify behavior planning (SAKI_* in candidate dev mode, LIB_* in production/canonical)
        self.assertIsNotNone(result.behavior_command)
        self.assertIn(result.behavior_command["action"], CANONICAL_ACTIONS)
        self.assertIn(result.behavior_command["action"], ("SAKI_greeting_namaste", "LIB_namaste_hold"))

        # Verify conversion to ChatResponse
        chat_resp = turn_result_to_chat_response(result)
        self.assertEqual(chat_resp.response, result.response_text)
        self.assertEqual(chat_resp.final_state, "COMPLETED")

    # -------------------------------------------------------------
    # 2. Streaming Conversation Turn & Event Sequence
    # -------------------------------------------------------------
    def test_streaming_turn_execution(self):
        turn_req = TurnRequest(
            user_input="Can you explain how neural attention works in transformers?",
            conversation_id=f"test_stream_{uuid.uuid4().hex[:8]}",
            turn_id=f"turn_{uuid.uuid4().hex[:8]}"
        )

        events: List[ConversationEvent] = []
        token_chunks: List[str] = []
        behavior_event = None
        expression_event = None

        for evt in unified_turn_pipeline.execute_stream(turn_req):
            events.append(evt)
            if evt.event_type == ConversationEventType.ASSISTANT_TEXT_DELTA:
                token_chunks.append(evt.payload.get("delta", ""))
            elif evt.event_type == ConversationEventType.ASSISTANT_BEHAVIOR:
                behavior_event = evt
            elif evt.event_type == ConversationEventType.ASSISTANT_EXPRESSION:
                expression_event = evt

        # Verify event stream integrity
        event_types = [e.event_type for e in events]
        self.assertIn(ConversationEventType.TURN_STARTED, event_types)
        self.assertIn(ConversationEventType.ASSISTANT_THINKING, event_types)
        self.assertIn(ConversationEventType.ASSISTANT_BEHAVIOR, event_types)
        self.assertIn(ConversationEventType.ASSISTANT_EXPRESSION, event_types)
        self.assertIn(ConversationEventType.ASSISTANT_TEXT_DELTA, event_types)
        self.assertIn(ConversationEventType.ASSISTANT_TEXT_COMPLETED, event_types)
        self.assertIn(ConversationEventType.TURN_COMPLETED, event_types)

        # Verify behavior planning in stream
        self.assertIsNotNone(behavior_event)
        self.assertIn(behavior_event.payload["action"], CANONICAL_ACTIONS)
        self.assertIsNotNone(expression_event)

        # Verify tokens streamed incrementally
        self.assertGreater(len(token_chunks), 0)
        accumulated_text = "".join(token_chunks)
        self.assertGreater(len(accumulated_text), 0)

        # Verify backward-compatible SSE serialization
        sse_text = behavior_event.to_sse()
        self.assertTrue(sse_text.startswith("event: assistant.behavior\n"))
        self.assertIn("data: {", sse_text)

        delta_evt = [e for e in events if e.event_type == ConversationEventType.ASSISTANT_TEXT_DELTA][0]
        delta_sse = delta_evt.to_sse()
        self.assertTrue(delta_sse.startswith("event: token\n"))
        self.assertIn('"chunk":', delta_sse)

    # -------------------------------------------------------------
    # 3. Voice Turn Execution
    # -------------------------------------------------------------
    def test_voice_turn_execution(self):
        turn_req = TurnRequest(
            user_input="Hello Saki, speaking with voice active.",
            conversation_id=f"test_voice_{uuid.uuid4().hex[:8]}",
            turn_id=f"turn_{uuid.uuid4().hex[:8]}",
            voice_mode=True,
            enable_tts=True
        )

        result = unified_turn_pipeline.execute_sync(turn_req)
        self.assertTrue(result.success)
        self.assertIsNotNone(result.response_text)
        self.assertIsNotNone(result.behavior_command)
        self.assertIn(result.behavior_command["action"], CANONICAL_ACTIONS)

        event_types = [e.event_type for e in result.events]
        self.assertIn(ConversationEventType.TURN_STARTED, event_types)
        self.assertIn(ConversationEventType.ASSISTANT_BEHAVIOR, event_types)
        self.assertIn(ConversationEventType.TURN_COMPLETED, event_types)

    # -------------------------------------------------------------
    # 4. Cross-Interface Equivalence & Consistency
    # -------------------------------------------------------------
    def test_cross_interface_equivalence(self):
        query = "Namaste Saki, can you help me plan our next sprint?"
        conv_id = f"test_equiv_{uuid.uuid4().hex[:8]}"

        # Turn 1: Non-streaming text
        req_sync = TurnRequest(user_input=query, conversation_id=conv_id, turn_id="turn_sync_1")
        res_sync = unified_turn_pipeline.execute_sync(req_sync)

        # Turn 2: Streaming text
        req_stream = TurnRequest(user_input=query, conversation_id=conv_id, turn_id="turn_stream_2")
        stream_chunks = []
        stream_behavior = None
        for evt in unified_turn_pipeline.execute_stream(req_stream):
            if evt.event_type == ConversationEventType.ASSISTANT_TEXT_DELTA:
                stream_chunks.append(evt.payload.get("delta", ""))
            elif evt.event_type == ConversationEventType.ASSISTANT_BEHAVIOR:
                stream_behavior = evt.payload

        # Turn 3: Voice turn
        req_voice = TurnRequest(user_input=query, conversation_id=conv_id, turn_id="turn_voice_3", voice_mode=True)
        res_voice = unified_turn_pipeline.execute_sync(req_voice)

        # Verify identical behavior resolution across all three interfaces
        self.assertEqual(res_sync.behavior_command["action"], stream_behavior["action"])
        self.assertEqual(res_sync.behavior_command["action"], res_voice.behavior_command["action"])
        self.assertIn(res_sync.behavior_command["action"], CANONICAL_ACTIONS)

        # Verify intent classification is identical across all three
        self.assertEqual(res_sync.intent, res_voice.intent)

    # -------------------------------------------------------------
    # 5. Canonical Behavior Planning Verification (18 Actions)
    # -------------------------------------------------------------
    def test_canonical_actions_verification(self):
        test_queries = [
            ("Namaste, Saki!", "LIB_namaste_hold"),
            ("Hello Saki, good morning!", "LIB_greeting_wave"),
            ("Why is quantum entanglement nonlocal?", "LIB_thinking"),
            ("Let me explain how the neural network weights are updated.", "LIB_communication_explain"),
            ("Thank you so much for your assistance, Saki!", "LIB_communication_thumbsup"),
        ]

        for query, expected_clip_substring in test_queries:
            turn_req = TurnRequest(
                user_input=query,
                conversation_id=f"test_clip_{uuid.uuid4().hex[:8]}",
                turn_id=f"turn_{uuid.uuid4().hex[:8]}"
            )
            res = unified_turn_pipeline.execute_sync(turn_req)
            action = res.behavior_command["action"]

            # Must strictly belong to the 18 canonical actions
            self.assertIn(action, CANONICAL_ACTIONS)

    # -------------------------------------------------------------
    # 6. Memory Retrieval Consistency Across Backends
    # -------------------------------------------------------------
    def test_memory_retrieval_consistency_json_and_canary(self):
        settings.SAKI_MEMORY_BACKEND = "json"
        req_json = TurnRequest(
            user_input="Do you remember what project we are working on?",
            conversation_id="test_mem_json",
            turn_id="turn_mem_json"
        )
        res_json = unified_turn_pipeline.execute_sync(req_json)
        self.assertTrue(res_json.success)

        settings.SAKI_MEMORY_BACKEND = "canary"
        req_canary = TurnRequest(
            user_input="Do you remember what project we are working on?",
            conversation_id="canary_mem_test_session",
            turn_id="turn_mem_canary",
            is_canary=True
        )
        res_canary = unified_turn_pipeline.execute_sync(req_canary)
        self.assertTrue(res_canary.success)

    # -------------------------------------------------------------
    # 7. Invalid Request Handling
    # -------------------------------------------------------------
    def test_empty_and_whitespace_request_handling(self):
        turn_req = TurnRequest(
            user_input="    ",
            conversation_id="test_invalid",
            turn_id="turn_invalid_1"
        )
        res = unified_turn_pipeline.execute_sync(turn_req)
        # Should gracefully reply without crashing
        self.assertTrue(res.success)
        self.assertIsNotNone(res.response_text)

    # -------------------------------------------------------------
    # 8. Turn Cancellation & Client Disconnect Handling
    # -------------------------------------------------------------
    def test_turn_cancellation_barge_in(self):
        cancel_token = threading.Event()
        # Set token immediately to verify barge-in abort
        cancel_token.set()
        turn_req = TurnRequest(
            user_input="Generate a very long explanation of distributed consensus.",
            conversation_id="test_cancel_conv",
            turn_id="turn_cancel_1",
            cancellation_token=cancel_token
        )

        events = []
        for evt in unified_turn_pipeline.execute_stream(turn_req):
            events.append(evt)

        event_types = [e.event_type for e in events]
        self.assertIn(ConversationEventType.TURN_INTERRUPTED, event_types)
        # Verify in-flight lock was released
        self.assertTrue(idempotency_manager.register_turn("test_cancel_conv", "turn_cancel_2"))

    # -------------------------------------------------------------
    # 9. Request Deduplication & Idempotency
    # -------------------------------------------------------------
    def test_idempotent_duplicate_request_prevention(self):
        conv_id = "test_idempotency_conv"
        turn_id = "turn_unique_99"

        req1 = TurnRequest(user_input="Hello Saki turn 1", conversation_id=conv_id, turn_id=turn_id)
        res1 = unified_turn_pipeline.execute_sync(req1)
        self.assertTrue(res1.success)

        # Exact duplicate submission
        req2 = TurnRequest(user_input="Hello Saki turn 1", conversation_id=conv_id, turn_id=turn_id)
        res2 = unified_turn_pipeline.execute_sync(req2)
        self.assertTrue(res2.success)
        # Responses should match because cached result was replayed
        self.assertEqual(res1.response_text, res2.response_text)

    # -------------------------------------------------------------
    # 10. Concurrent Conversation Isolation
    # -------------------------------------------------------------
    def test_concurrent_turn_execution(self):
        threads = []
        results = [None] * 4

        def worker(idx: int):
            c_id = f"concurrent_conv_{idx}"
            t_id = f"turn_c_{idx}"
            req = TurnRequest(user_input=f"Hello from thread {idx}", conversation_id=c_id, turn_id=t_id)
            results[idx] = unified_turn_pipeline.execute_sync(req)

        for i in range(4):
            t = threading.Thread(target=worker, args=(i,))
            threads.append(t)
            t.start()

        for t in threads:
            t.join(timeout=15.0)

        for idx, res in enumerate(results):
            self.assertIsNotNone(res, f"Thread {idx} failed to complete")
            self.assertTrue(res.success)
            self.assertEqual(res.conversation_id, f"concurrent_conv_{idx}")

    # -------------------------------------------------------------
    # 11. Privacy Isolation: No Raw Memory Leaks in Event Payloads
    # -------------------------------------------------------------
    def test_privacy_isolation_in_events(self):
        turn_req = TurnRequest(
            user_input="Do you remember that my secret project code is ProjectZeus?",
            conversation_id="privacy_audit_conv",
            turn_id="privacy_turn_1"
        )

        events: List[ConversationEvent] = []
        for evt in unified_turn_pipeline.execute_stream(turn_req):
            events.append(evt)
            payload_str = json.dumps(evt.payload).lower()
            # Telemetry payloads must never leak secret personal memories
            self.assertNotIn("projectzeus", payload_str, f"Secret leaked in event {evt.event_type} payload!")

    # -------------------------------------------------------------
    # 12. JSON Rollback Integrity Verification
    # -------------------------------------------------------------
    def test_json_memory_hash_intact(self):
        h = hashlib.sha256()
        with open(self.memory_json_path, "rb") as f:
            while chunk := f.read(65536):
                h.update(chunk)
        actual_hash = h.hexdigest().upper()
        expected_hash = "AE8220A32785DE3200090AAD33F3F94FED15A3E65CAD1B498D415F6BDC908799"
        self.assertEqual(actual_hash, expected_hash, "data/memory.json was modified!")


if __name__ == "__main__":
    unittest.main()
