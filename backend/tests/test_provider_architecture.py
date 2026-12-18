"""
Saki AI Phase 1 - Comprehensive Test Suite for Provider Architecture & Resilience
Tests all 14 required failure and recovery scenarios deterministically using mocks,
ensuring circuit breakers, fallback routing, context preservation, and transparent telemetry.
"""

import time
import unittest
from unittest.mock import patch, MagicMock
from concurrent.futures import ThreadPoolExecutor

import httpx

from backend.core.config import settings
from backend.services.providers.base import (
    ProviderType,
    ProviderHealth,
    FailureCategory,
    LLMRequest,
    LLMResponse
)
from backend.services.providers.circuit_breaker import CircuitBreaker, CircuitState
from backend.services.providers.ollama_provider import OllamaProvider
from backend.services.providers.gemini_provider import GeminiProvider, mask_secret
from backend.services.providers.manager import LLMProviderManager


class TestProviderArchitecture(unittest.TestCase):

    def setUp(self):
        self._orig_privacy_flags = (
            settings.LOCAL_ONLY_MODE,
            settings.ALLOW_CLOUD_FALLBACK,
            settings.PRIVACY_MODE,
            settings.ENABLE_FALLBACK,
        )
        settings.LOCAL_ONLY_MODE = False
        settings.ALLOW_CLOUD_FALLBACK = True
        settings.PRIVACY_MODE = "MEDIUM"
        settings.ENABLE_FALLBACK = True

        self.manager = LLMProviderManager()
        # Reset provider states for deterministic testing
        self.manager.ollama.circuit_breaker.reset()
        self.manager.gemini.circuit_breaker.reset()
        self.manager.ollama.is_mock = True
        self.manager.gemini.is_mock = True
        self.manager.primary_provider_name = "ollama"
        self.manager.fallback_provider_name = "gemini"
        self.manager.enable_fallback = True

    def tearDown(self):
        (
            settings.LOCAL_ONLY_MODE,
            settings.ALLOW_CLOUD_FALLBACK,
            settings.PRIVACY_MODE,
            settings.ENABLE_FALLBACK,
        ) = self._orig_privacy_flags

    # ----------------------------------------------------------------------
    # Test 1: Ollama Healthy
    # ----------------------------------------------------------------------
    @patch("httpx.Client.post")
    def test_01_ollama_healthy(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "response": "Hello! I am ready to help you.",
            "prompt_eval_count": 10,
            "eval_count": 8
        }
        mock_post.return_value = mock_resp

        req = LLMRequest(prompt="Hello Saki", conversation_id="test_conv_1")
        resp = self.manager.generate(req)

        self.assertTrue(resp.success)
        self.assertEqual(resp.provider, "ollama")
        self.assertEqual(resp.text, "Hello! I am ready to help you.")
        self.assertFalse(resp.fallback_triggered)
        self.assertEqual(resp.error_category, FailureCategory.NONE)

    # ----------------------------------------------------------------------
    # Test 2: Ollama Unavailable (No Fallback)
    # ----------------------------------------------------------------------
    @patch("httpx.Client.post")
    def test_02_ollama_unavailable_no_fallback(self, mock_post):
        mock_post.side_effect = httpx.ConnectError("Connection refused by localhost:11434")
        self.manager.enable_fallback = False

        req = LLMRequest(prompt="Hello Saki", conversation_id="test_conv_2")
        resp = self.manager.generate(req)

        self.assertFalse(resp.success)
        self.assertEqual(resp.provider, "none")
        self.assertEqual(resp.error_category, FailureCategory.CONNECTION_ERROR)
        # Verify transparent disclosure without canned text
        self.assertIn("unable to reach my", resp.text)
        self.assertIn("connection_error", resp.text)
        self.assertNotIn("Hello! I am Saki. I am here with you", resp.text)

    # ----------------------------------------------------------------------
    # Test 3: Gemini Healthy
    # ----------------------------------------------------------------------
    @patch("httpx.Client.post")
    def test_03_gemini_healthy(self, mock_post):
        self.manager.set_primary_provider("gemini")
        self.manager.gemini.api_key = "AIzaSyFakeKeyForTesting123456"

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "candidates": [{
                "content": {
                    "parts": [{"text": "Hello! Gemini cloud intelligence active."}],
                    "role": "model"
                },
                "finishReason": "STOP"
            }],
            "usageMetadata": {
                "promptTokenCount": 12,
                "candidatesTokenCount": 7
            }
        }
        mock_post.return_value = mock_resp

        req = LLMRequest(prompt="Hi Gemini", conversation_id="test_conv_3")
        resp = self.manager.generate(req)

        self.assertTrue(resp.success)
        self.assertEqual(resp.provider, "gemini")
        self.assertEqual(resp.text, "Hello! Gemini cloud intelligence active.")
        self.assertFalse(resp.fallback_triggered)

    # ----------------------------------------------------------------------
    # Test 4: Ollama Unavailable and Gemini Healthy (Seamless Fallback)
    # ----------------------------------------------------------------------
    @patch("httpx.Client.post")
    def test_04_ollama_unavailable_gemini_healthy_fallback(self, mock_post):
        self.manager.primary_provider_name = "ollama"
        self.manager.gemini.api_key = "AIzaSyFakeKeyForTesting123456"

        def mock_dispatch(url, *args, **kwargs):
            if "localhost:11434" in str(url):
                raise httpx.ConnectError("Ollama daemon offline")
            mock_gemini = MagicMock()
            mock_gemini.status_code = 200
            mock_gemini.json.return_value = {
                "candidates": [{
                    "content": {
                        "parts": [{"text": "Grounded answer from cloud backup."}],
                        "role": "model"
                    }
                }],
                "usageMetadata": {"promptTokenCount": 8, "candidatesTokenCount": 6}
            }
            return mock_gemini

        mock_post.side_effect = mock_dispatch

        req = LLMRequest(prompt="What is quantum computing?", conversation_id="test_conv_4")
        resp = self.manager.generate(req)

        self.assertTrue(resp.success)
        self.assertEqual(resp.provider, "gemini")
        self.assertEqual(resp.text, "Grounded answer from cloud backup.")
        self.assertTrue(resp.fallback_triggered)
        self.assertIn("connection_error", resp.fallback_reason)

    # ----------------------------------------------------------------------
    # Test 5: Both Providers Unavailable (Transparent Failure)
    # ----------------------------------------------------------------------
    @patch("httpx.Client.post")
    def test_05_both_providers_unavailable(self, mock_post):
        self.manager.gemini.api_key = "AIzaSyFakeKeyForTesting123456"

        def mock_both_fail(url, *args, **kwargs):
            if "localhost:11434" in str(url):
                raise httpx.ConnectError("Ollama unreachable")
            mock_g = MagicMock()
            mock_g.status_code = 503
            mock_g.text = "Service Unavailable"
            return mock_g

        mock_post.side_effect = mock_both_fail

        req = LLMRequest(prompt="Help me", conversation_id="test_conv_5")
        resp = self.manager.generate(req)

        self.assertFalse(resp.success)
        self.assertEqual(resp.provider, "none")
        self.assertTrue(resp.fallback_triggered)
        # Transparent disclosure verification
        self.assertIn("Primary engine (ollama) reported: [connection_error]", resp.text)
        self.assertIn("Cloud fallback (gemini) reported: [server_error]", resp.text)

    # ----------------------------------------------------------------------
    # Test 6: Gemini Authentication Failure
    # ----------------------------------------------------------------------
    @patch("httpx.Client.post")
    def test_06_gemini_auth_failure(self, mock_post):
        gemini = GeminiProvider(api_key="AIzaSyBadKey123")
        mock_resp = MagicMock()
        mock_resp.status_code = 401
        mock_resp.text = '{"error": {"message": "API key not valid. Please pass a valid API key."}}'
        mock_post.return_value = mock_resp

        req = LLMRequest(prompt="Test auth")
        resp = gemini.generate(req)

        self.assertFalse(resp.success)
        self.assertEqual(resp.error_category, FailureCategory.AUTHENTICATION_ERROR)
        # Ensure raw API key is never exposed
        self.assertNotIn("AIzaSyBadKey123", resp.error_message)

    # ----------------------------------------------------------------------
    # Test 7: Ollama Timeout and Fallback
    # ----------------------------------------------------------------------
    @patch("httpx.Client.post")
    def test_07_ollama_timeout_fallback(self, mock_post):
        self.manager.gemini.api_key = "AIzaSyFakeKeyForTesting123456"

        def mock_timeout(url, *args, **kwargs):
            if "localhost:11434" in str(url):
                raise httpx.ReadTimeout("Ollama inference timed out after 30s")
            mock_gemini = MagicMock()
            mock_gemini.status_code = 200
            mock_gemini.json.return_value = {
                "candidates": [{
                    "content": {"parts": [{"text": "Rescued from Ollama timeout."}]}
                }]
            }
            return mock_gemini

        mock_post.side_effect = mock_timeout

        req = LLMRequest(prompt="Long complex query", conversation_id="test_conv_7")
        resp = self.manager.generate(req)

        self.assertTrue(resp.success)
        self.assertEqual(resp.provider, "gemini")
        self.assertEqual(resp.text, "Rescued from Ollama timeout.")
        self.assertTrue(resp.fallback_triggered)
        self.assertIn("timeout", resp.fallback_reason)

    # ----------------------------------------------------------------------
    # Test 8: Malformed Provider Response
    # ----------------------------------------------------------------------
    @patch("httpx.Client.post")
    def test_08_malformed_provider_response(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.side_effect = ValueError("Invalid JSON token")
        mock_post.return_value = mock_resp

        ollama = OllamaProvider()
        req = LLMRequest(prompt="Test malformed")
        resp = ollama.generate(req)

        self.assertFalse(resp.success)
        self.assertEqual(resp.error_category, FailureCategory.MALFORMED_RESPONSE)

    # ----------------------------------------------------------------------
    # Test 9: Empty Model Response Rejection
    # ----------------------------------------------------------------------
    @patch("httpx.Client.post")
    def test_09_empty_model_response(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"response": "   "}
        mock_post.return_value = mock_resp

        ollama = OllamaProvider(max_retries=0)
        req = LLMRequest(prompt="Test empty")
        resp = ollama.generate(req)

        self.assertFalse(resp.success)
        self.assertEqual(resp.error_category, FailureCategory.EMPTY_RESPONSE)

    # ----------------------------------------------------------------------
    # Test 10: Provider Switch During Conversation
    # ----------------------------------------------------------------------
    @patch("httpx.Client.post")
    def test_10_provider_switch_during_conversation(self, mock_post):
        self.manager.gemini.api_key = "AIzaSyFakeKeyForTesting123456"

        def mock_switch(url, *args, **kwargs):
            mock_res = MagicMock()
            mock_res.status_code = 200
            if "localhost:11434" in str(url):
                mock_res.json.return_value = {"response": "Ollama turn answer"}
            else:
                mock_res.json.return_value = {
                    "candidates": [{"content": {"parts": [{"text": "Gemini turn answer"}]}}]
                }
            return mock_res

        mock_post.side_effect = mock_switch

        # Turn 1: On Ollama
        req1 = LLMRequest(prompt="Turn 1 prompt", conversation_id="conv_switch")
        resp1 = self.manager.generate(req1)
        self.assertEqual(resp1.provider, "ollama")
        self.assertEqual(resp1.text, "Ollama turn answer")

        # Dynamic Switch to Gemini as primary
        switched = self.manager.set_primary_provider("gemini")
        self.assertTrue(switched)
        self.assertEqual(self.manager.primary_provider_name, "gemini")

        # Turn 2: Preserving same conversation ID
        req2 = LLMRequest(prompt="Turn 2 prompt", conversation_id="conv_switch")
        resp2 = self.manager.generate(req2)
        self.assertEqual(resp2.provider, "gemini")
        self.assertEqual(resp2.text, "Gemini turn answer")

    # ----------------------------------------------------------------------
    # Test 11: Conversation Context Preservation
    # ----------------------------------------------------------------------
    @patch("httpx.Client.post")
    def test_11_conversation_context_preservation(self, mock_post):
        captured_payloads = []

        def mock_capture(url, *args, **kwargs):
            if "json" in kwargs:
                captured_payloads.append((str(url), kwargs["json"]))
            if "localhost:11434" in str(url):
                raise httpx.ConnectError("Ollama failed")
            mock_g = MagicMock()
            mock_g.status_code = 200
            mock_g.json.return_value = {
                "candidates": [{"content": {"parts": [{"text": "Context preserved answer"}]}}]
            }
            return mock_g

        mock_post.side_effect = mock_capture
        self.manager.gemini.api_key = "AIzaSyFakeKeyForTesting123456"

        history = [
            {"role": "user", "content": "My name is Guru"},
            {"role": "assistant", "content": "Nice to meet you Guru!"},
            {"role": "user", "content": "What is my name?"}
        ]
        req = LLMRequest(
            prompt="What is my name?",
            conversation_history=history,
            system_instruction="You are Saki AI.",
            conversation_id="ctx_preservation"
        )
        resp = self.manager.generate(req)

        self.assertTrue(resp.success)
        self.assertEqual(resp.provider, "gemini")

        # Inspect the Gemini payload to ensure context was sent
        gemini_calls = [p for url, p in captured_payloads if "generativelanguage" in url]
        self.assertTrue(len(gemini_calls) > 0)
        g_payload = gemini_calls[0]

        # Verify system instruction was preserved
        self.assertEqual(
            g_payload.get("system_instruction", {}).get("parts", [{}])[0].get("text"),
            "You are Saki AI."
        )
        # Verify history turns were preserved in Gemini contents
        contents = g_payload.get("contents", [])
        self.assertGreaterEqual(len(contents), 2)
        all_texts = " ".join([p.get("text", "") for c in contents for p in c.get("parts", [])])
        self.assertIn("Guru", all_texts)

    # ----------------------------------------------------------------------
    # Test 12: Safe Request-Level Idempotency (Duplicate Prevention)
    # ----------------------------------------------------------------------
    def test_12_duplicate_prevention(self):
        # 1. Exact duplicate submission (same request_id / idempotency key)
        req1 = LLMRequest(prompt="Identical rapid prompt", request_id="req_repeat_1", conversation_id="conv_dedup")
        is_dup_1 = self.manager._is_duplicate_request(req1)
        self.assertFalse(is_dup_1, "First submission of req_repeat_1 must not be a duplicate.")

        is_dup_2 = self.manager._is_duplicate_request(req1)
        self.assertTrue(is_dup_2, "Immediate re-submission of identical request_id must be flagged as duplicate.")

        # 2. Legitimate repeated user phrase across distinct turns (distinct request_id)
        req_turn2 = LLMRequest(prompt="Identical rapid prompt", request_id="req_repeat_2", conversation_id="conv_dedup")
        self.assertFalse(
            self.manager._is_duplicate_request(req_turn2), 
            "Legitimate repeated phrase across distinct turns with distinct request_id must NOT be suppressed."
        )

    # ----------------------------------------------------------------------
    # Test 13: Concurrent Requests Safety
    # ----------------------------------------------------------------------
    @patch("httpx.Client.post")
    def test_13_concurrent_requests(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "response": "Concurrent thread response",
            "prompt_eval_count": 5,
            "eval_count": 4
        }
        mock_post.return_value = mock_resp

        def send_turn(idx):
            req = LLMRequest(prompt=f"Parallel prompt #{idx}", conversation_id=f"conv_par_{idx}")
            return self.manager.generate(req)

        with ThreadPoolExecutor(max_workers=5) as executor:
            futures = [executor.submit(send_turn, i) for i in range(10)]
            results = [f.result() for f in futures]

        self.assertEqual(len(results), 10)
        for r in results:
            self.assertTrue(r.success)
            self.assertEqual(r.text, "Concurrent thread response")

    # ----------------------------------------------------------------------
    # Test 14: Backend Restart & Recovery
    # ----------------------------------------------------------------------
    def test_14_backend_restart_and_recovery(self):
        cb = CircuitBreaker(failure_threshold=2, recovery_timeout_sec=0.2, name="TestRecoveryCB")
        
        # Simulate consecutive failures tripping breaker
        cb.record_failure()
        self.assertEqual(cb.state, CircuitState.CLOSED)
        cb.record_failure()
        self.assertEqual(cb.state, CircuitState.OPEN)
        self.assertFalse(cb.allow_request())

        # Wait for recovery timeout to transition to HALF_OPEN
        time.sleep(0.25)
        self.assertTrue(cb.allow_request())
        self.assertEqual(cb.state, CircuitState.HALF_OPEN)

        # Successful probe resets breaker to CLOSED
        cb.record_success()
        self.assertEqual(cb.state, CircuitState.CLOSED)
        self.assertEqual(cb.consecutive_failures, 0)

    # ----------------------------------------------------------------------
    # Test 15: Secret Masking Verification
    # ----------------------------------------------------------------------
    def test_15_secret_masking(self):
        secret = "AQ.Ab8RN6q1b19-WqV93s2B9j2ZCsw"
        masked = mask_secret(secret)
        self.assertNotIn("b19-WqV93s2B", masked)
        self.assertEqual(masked, "AQ.A...ZCsw")
        self.assertEqual(mask_secret(None), "<UNCONFIGURED>")
        self.assertEqual(mask_secret("short"), "****")

    # ----------------------------------------------------------------------
    # Test 16: Token Budget Context Management
    # ----------------------------------------------------------------------
    def test_16_token_budget_context_management(self):
        # Create history with several turns, one of which is very long
        history = [
            {"role": "user", "content": "Short question 1"},
            {"role": "assistant", "content": "Short answer 1"},
            {"role": "user", "content": "A" * 1200},  # ~300 tokens
            {"role": "assistant", "content": "B" * 1200},  # ~300 tokens
            {"role": "user", "content": "Most recent question"}
        ]
        # Set a tight token budget of 400 tokens
        req = LLMRequest(
            prompt="Current prompt",
            conversation_history=history,
            context_window_limit=10,
            max_context_tokens=400
        )
        bounded = req.get_bounded_history()
        # Should include most recent turns and stop before exceeding 400 tokens
        self.assertLess(len(bounded), len(history))
        self.assertEqual(bounded[-1]["content"], "Most recent question")

    # ----------------------------------------------------------------------
    # Test 17: Cloud Privacy & Local-Only Mode
    # ----------------------------------------------------------------------
    @patch("httpx.Client.post")
    def test_17_cloud_privacy_local_only_mode(self, mock_post):
        mock_post.side_effect = httpx.ConnectError("Ollama offline")
        
        with patch.object(self.manager, "is_cloud_fallback_permitted", return_value=False):
            req = LLMRequest(prompt="Private query", conversation_id="priv_conv")
            resp = self.manager.generate(req)

            self.assertFalse(resp.success)
            self.assertEqual(resp.provider, "none")
            self.assertIn("Cloud fallback is disabled by your privacy configuration", resp.text)
            self.assertIn("Zero data was transmitted externally", resp.text)

    # ----------------------------------------------------------------------
    # Test 18: User-Facing Error Sanitization (Zero Socket Leaks)
    # ----------------------------------------------------------------------
    @patch("httpx.Client.post")
    def test_18_user_facing_error_sanitization(self, mock_post):
        mock_post.side_effect = httpx.ConnectError(
            "Connection refused at http://localhost:11434: [WinError 10013] An attempt was made to access a socket..."
        )
        req = LLMRequest(prompt="Query leading to error")
        resp = self.manager.generate(req)

        # Confirm user-facing text NEVER contains socket errnos or endpoints
        self.assertNotIn("10013", resp.text)
        self.assertNotIn("localhost:11434", resp.text)
        self.assertNotIn("WinError", resp.text)
        
        # Safe dictionary representation must also be sanitized
        safe_dict = resp.to_dict()
        self.assertNotIn("10013", str(safe_dict.get("error_message", "")))



if __name__ == "__main__":
    unittest.main()

