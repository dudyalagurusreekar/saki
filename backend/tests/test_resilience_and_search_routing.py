"""
Targeted unit tests covering:
1. Ollama 404 -> installed local model fallback & fast Qwen3 streaming payload.
2. Gemini HTTP 429 & DNS ConnectError sanitization + circuit breaker tracking across manager/stream_model.
3. Local food/city classification ("best place to eat biryani in tumakuru" -> ACTION_WEB_SEARCH + Tumakuru).
4. WebIntelligenceController "hybrid" search fallback & offline synthetic stub rejection.
5. UnifiedTurnPipeline web search execution + skipping persistence/caching on inference outages.
"""

import json
import unittest
from unittest.mock import MagicMock, patch

import httpx

from backend.core.config import settings
from backend.services import ai_service
from backend.services.action_engine import (
    ACTION_WEB_SEARCH,
    decide_action,
    parse_query_understanding,
)
from backend.services.conversation.idempotency import idempotency_manager
from backend.services.conversation.pipeline import unified_turn_pipeline
from backend.services.conversation.types import TurnRequest
from backend.services.evidence_engine import EvidenceItem, EvidencePackage
from backend.services.providers.base import LLMRequest
from backend.services.providers.circuit_breaker import CircuitBreaker
from backend.services.providers.gemini_provider import GeminiProvider
from backend.services.providers.manager import LLMProviderManager
from backend.services.providers.ollama_provider import OllamaProvider
from backend.services.web_controller import WebExecutionResult, WebIntelligenceController


class _DummyStreamResp:
    def __init__(self, status_code: int, lines=None, body: bytes = b"{}"):
        self.status_code = status_code
        self._lines = lines or []
        self._body = body

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def iter_lines(self):
        for line in self._lines:
            yield line

    def read(self):
        return self._body


class TestResilienceAndSearchRouting(unittest.TestCase):
    def test_ollama_404_falls_back_to_installed_model_and_disables_qwen3_think(self):
        provider = OllamaProvider(base_url="http://localhost:11434")
        provider.default_model = "missing:tag"
        posted_payloads = []

        class _MockClient:
            def __init__(self, *args, **kwargs):
                pass

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def get(self, url):
                res = MagicMock()
                res.status_code = 200
                res.json.return_value = {"models": [{"name": "qwen3:8b"}, {"name": "phi3:latest"}]}
                return res

            def post(self, url, json=None):
                posted_payloads.append(dict(json))
                res = MagicMock()
                if json["model"] == "missing:tag":
                    res.status_code = 404
                    res.text = "model not found"
                else:
                    res.status_code = 200
                    res.json.return_value = {
                        "response": "Hello from fallback qwen3!",
                        "prompt_eval_count": 5,
                        "eval_count": 5,
                    }
                return res

        def _mock_stream(method, url, **kwargs):
            payload = dict(kwargs.get("json") or {})
            posted_payloads.append(payload)
            if payload["model"] == "missing:tag":
                return _DummyStreamResp(404)
            return _DummyStreamResp(
                200,
                lines=[
                    json.dumps({"response": "Hi "}),
                    json.dumps({"response": "there!"}),
                ],
            )

        with patch("backend.services.providers.ollama_provider.httpx.Client", _MockClient), patch(
            "backend.services.providers.ollama_provider.httpx.stream", _mock_stream
        ):
            gen_res = provider.generate(LLMRequest(prompt="hi", model="missing:tag"))
            self.assertTrue(gen_res.success)
            self.assertEqual(gen_res.model, "qwen3:8b")
            self.assertEqual(posted_payloads[-1].get("think"), False)

            streamed = list(provider.stream(LLMRequest(prompt="hi", model="missing:tag", stream=True)))
            self.assertEqual("".join(streamed), "Hi there!")
            self.assertEqual(posted_payloads[-1].get("model"), "qwen3:8b")
            self.assertEqual(posted_payloads[-1].get("think"), False)

    def test_gemini_and_manager_stream_sanitize_429_and_dns_failures(self):
        fake_key = "AIzaTestFakeSecretKey987654321"
        gem = GeminiProvider(api_key=fake_key, model_name="gemini-2.5-flash")

        # 1) HTTP 429 JSON must never leak raw JSON or URLs
        raw_429 = b'{"error": {"code": 429, "message": "Quota exceeded. See https://aistudio.google.com/docs"}}'
        with patch(
            "backend.services.providers.gemini_provider.httpx.stream",
            return_value=_DummyStreamResp(429, body=raw_429),
        ):
            with self.assertRaises(RuntimeError) as ctx_429:
                list(gem.stream(LLMRequest(prompt="hi", stream=True)))
            msg_429 = str(ctx_429.exception)
            self.assertNotIn("aistudio.google.com", msg_429)
            self.assertNotIn("{", msg_429)
            self.assertNotIn(fake_key, msg_429)
            self.assertEqual(gem.circuit_breaker.consecutive_failures, 1)

        # 2) DNS ConnectError [Errno 11001] getaddrinfo failed must be sanitized
        with patch(
            "backend.services.providers.gemini_provider.httpx.stream",
            side_effect=httpx.ConnectError("[Errno 11001] getaddrinfo failed"),
        ):
            with self.assertRaises(RuntimeError) as ctx_dns:
                list(gem.stream(LLMRequest(prompt="hi", stream=True)))
            msg_dns = str(ctx_dns.exception)
            self.assertNotIn("getaddrinfo", msg_dns.lower())
            self.assertNotIn("11001", msg_dns)
            self.assertEqual(gem.circuit_breaker.consecutive_failures, 2)

        # 3) Manager + stream_model end-to-end sanitization & no CB double-counting
        ollama = OllamaProvider(base_url="http://localhost:11434")
        ollama.default_model = "qwen3:8b"
        gem_fresh = GeminiProvider(api_key=fake_key, model_name="gemini-2.5-flash")
        mgr = LLMProviderManager()
        mgr.ollama = ollama
        mgr.gemini = gem_fresh
        mgr.providers = {"ollama": ollama, "gemini": gem_fresh}
        mgr.primary_provider_name = "ollama"
        mgr.fallback_provider_name = "gemini"
        mgr.enable_fallback = True

        with patch.object(ollama, "stream", side_effect=httpx.ConnectError("[Errno 11001] getaddrinfo failed")), patch.object(
            gem_fresh,
            "stream",
            side_effect=RuntimeError('HTTP 429: {"error": "quota"} https://aistudio.google.com/apikey'),
        ), patch.object(ai_service, "provider_manager", mgr), patch.object(
            settings, "PRIVACY_MODE", "MEDIUM"
        ), patch.object(
            settings, "LOCAL_ONLY_MODE", False
        ), patch.object(
            settings, "ALLOW_CLOUD_FALLBACK", True
        ):
            out = "".join(ai_service.stream_model("hello"))
            self.assertTrue(ai_service.is_inference_error_message(out))
            self.assertNotIn("getaddrinfo", out.lower())
            self.assertNotIn("aistudio.google.com", out.lower())
            self.assertNotIn("{", out)
            self.assertNotIn(fake_key, out)
            self.assertEqual(ollama.circuit_breaker.consecutive_failures, 1)
            self.assertEqual(gem_fresh.circuit_breaker.consecutive_failures, 1)

    def test_action_engine_routes_biryani_tumakuru_to_web_search(self):
        q = "can u sugggest best place to eat biryani in tumakuru"
        decision = decide_action(q)
        qu = parse_query_understanding(q)

        self.assertEqual(decision.action, ACTION_WEB_SEARCH)
        self.assertTrue(decision.requires_world_access)
        self.assertEqual(qu.topic, "food")
        self.assertEqual(qu.location, "Tumakuru")
        self.assertIn("biryani", (qu.search_query_optimized or "").lower())
        self.assertIn("tumakuru", (qu.search_query_optimized or "").lower())

    def test_web_controller_hybrid_fallback_and_synthetic_stub_rejection(self):
        q = "best place to eat biryani in tumakuru"
        decision = decide_action(q)
        gemini_fail = [{"provider": "GeminiSearchProvider", "provider_status": "FAILURE", "snippet": "quota exceeded"}]
        ddg_stub = [
            {
                "title": "DuckDuckGo Search: biryani",
                "url": "https://duckduckgo.com/?q=biryani",
                "snippet": "Verified public information details regarding biryani.",
                "domain": "duckduckgo.com",
                "provider": "DuckDuckGo",
            }
        ]
        ddg_real = [
            {
                "title": "Top Biryani Restaurants in Tumakuru",
                "url": "https://example.org/tumakuru-biryani",
                "snippet": "Popular biryani restaurants in Tumakuru include Pavithra Hotel and local dum biryani eateries near BH Road.",
                "domain": "example.org",
                "provider": "DuckDuckGo",
                "provider_status": "SUCCESS",
            }
        ]

        with patch.object(settings, "SEARCH_PROVIDER", "hybrid"), patch.object(
            settings, "PRIVACY_MODE", "LOW"
        ), patch.object(settings, "LOCAL_ONLY_MODE", False):
            # Case A: offline synthetic DDG stub must fail closed
            with patch("backend.services.gemini_search.GeminiSearchProvider.search", return_value=gemini_fail), patch(
                "backend.services.world_access_manager.DuckDuckGoSearchProvider.search", return_value=ddg_stub
            ):
                res_stub = WebIntelligenceController.execute(q, decision)
                self.assertEqual(res_stub.provider_status, "FAILURE")
                self.assertEqual(res_stub.evidence_items, [])

            # Case B: real DDG results succeed via hybrid fallback
            with patch("backend.services.gemini_search.GeminiSearchProvider.search", return_value=gemini_fail), patch(
                "backend.services.world_access_manager.DuckDuckGoSearchProvider.search", return_value=ddg_real
            ):
                res_ok = WebIntelligenceController.execute(q, decision)
                self.assertEqual(res_ok.provider_status, "SUCCESS")
                self.assertTrue(len(res_ok.evidence_items) >= 1)
                self.assertTrue(res_ok.evidence_passed_to_model)

    def test_pipeline_runs_web_search_and_does_not_persist_outage_errors(self):
        fake_mem = {
            "user": {"name": "Guru", "preferences": []},
            "memories": [],
            "conversation_history": [],
            "conversations": {},
        }
        ev_item = EvidenceItem(
            source_id="src-1",
            title="Best Biryani in Tumakuru",
            url="https://example.org/biryani",
            domain="example.org",
            snippet="Popular biryani places in Tumakuru include Pavithra Biryani House on BH Road.",
            provider="DuckDuckGo",
        )
        ev_pkg = EvidencePackage(
            query="best place to eat biryani in tumakuru",
            evidence_items=[ev_item],
            evidence_status="SUFFICIENT",
            average_confidence=0.85,
            source_count=1,
            domain_diversity=1,
        )
        web_res = WebExecutionResult(
            web_required=True,
            provider="DuckDuckGo",
            provider_status="SUCCESS",
            evidence_count=1,
            evidence_passed_to_model=True,
            evidence_package=ev_pkg,
            evidence_items=[ev_item],
            grounded_prompt_block="<external_web_content>\nPavithra Biryani House on BH Road.\n</external_web_content>",
        )

        # Case 1: Web search executes inside execute_sync and populates TurnResult.evidence_package
        turn_ok = TurnRequest(
            user_input="can u sugggest best place to eat biryani in tumakuru",
            conversation_id="test-web-pipe-1",
            turn_id="turn_web_ok_1",
        )
        idempotency_manager.release_turn(turn_ok.conversation_id, turn_ok.turn_id)

        with patch("backend.services.conversation.pipeline.load_memory", return_value=fake_mem), patch(
            "backend.services.web_controller.WebIntelligenceController.execute", return_value=web_res
        ) as mock_web, patch(
            "backend.services.conversation.pipeline.stream_model",
            return_value=iter(["You can try Pavithra Biryani House on BH Road in Tumakuru."]),
        ) as mock_stream, patch(
            "backend.services.llm_memory_extractor.extract_and_validate_memories_with_llm", return_value=[]
        ), patch(
            "backend.services.conversation.pipeline.canary_memory_manager.update_turn_memory"
        ), patch(
            "backend.services.conversation.pipeline.append_message_to_conversation"
        ):
            res_ok = unified_turn_pipeline.execute_sync(turn_ok)
            mock_web.assert_called_once()
            self.assertTrue(res_ok.success)
            self.assertIsNotNone(res_ok.evidence_package)
            prompt_sent = mock_stream.call_args.kwargs.get("prompt", "")
            self.assertIn("Pavithra Biryani House", prompt_sent)

        idempotency_manager.release_turn(turn_ok.conversation_id, turn_ok.turn_id)

        # Case 2: Inference outage must NOT persist to memory/history
        turn_err = TurnRequest(
            user_input="hello saki",
            conversation_id="test-err-pipe-2",
            turn_id="turn_err_2",
            enable_tts=False,
            voice_mode=False,
        )
        idempotency_manager.release_turn(turn_err.conversation_id, turn_err.turn_id)

        with patch("backend.services.conversation.pipeline.load_memory", return_value=fake_mem), patch(
            "backend.services.conversation.pipeline.stream_model",
            return_value=iter(["Inference engine stream error: Local AI engine is offline."]),
        ), patch(
            "backend.services.conversation.pipeline.canary_memory_manager.update_turn_memory"
        ) as mock_mem_update, patch(
            "backend.services.conversation.pipeline.append_message_to_conversation"
        ) as mock_append:
            res_err = unified_turn_pipeline.execute_sync(turn_err)
            self.assertTrue(res_err.success)
            self.assertIn("Inference engine stream error:", res_err.response_text)
            self.assertIsNone(res_err.evaluation)
            mock_mem_update.assert_not_called()
            mock_append.assert_not_called()
        idempotency_manager.release_turn(turn_err.conversation_id, turn_err.turn_id)


class TestDesktopLauncherHardening(unittest.TestCase):
    def test_frontend_prod_build_detection_rejects_dev_dot_next_without_build_id(self):
        import os
        import tempfile
        import start_saki_desktop as sd

        sup = sd.DesktopProcessSupervisor()
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, ".next"), exist_ok=True)
            os.makedirs(os.path.join(tmp, "src"), exist_ok=True)
            with patch.object(sd, "FRONTEND_DIR", tmp):
                # Simulated `next dev` `.next` folder without BUILD_ID must NOT pass as prod build
                self.assertFalse(sup._has_fresh_prod_build())

                build_id = os.path.join(tmp, ".next", "BUILD_ID")
                prerender = os.path.join(tmp, ".next", "prerender-manifest.json")
                with open(build_id, "w", encoding="utf-8") as f:
                    f.write("test-build-id")
                with open(prerender, "w", encoding="utf-8") as f:
                    f.write("{}")
                self.assertTrue(sup._has_fresh_prod_build())

                # Modified src file newer than BUILD_ID must trigger rebuild detection
                src_file = os.path.join(tmp, "src", "page.tsx")
                with open(src_file, "w", encoding="utf-8") as f:
                    f.write("export default function Page() { return null; }")
                future_t = os.path.getmtime(build_id) + 10.0
                os.utime(src_file, (future_t, future_t))
                self.assertFalse(sup._has_fresh_prod_build())

    def test_desktop_browser_pid_filter_ignores_crashpad_subprocesses(self):
        import start_saki_desktop as sd

        sup = sd.DesktopProcessSupervisor()
        cache_dir = sd.DESKTOP_CACHE_DIR
        main_proc = MagicMock()
        main_proc.info = {
            "pid": 1001,
            "name": "msedge.exe",
            "cmdline": ["msedge.exe", "--app=http://127.0.0.1:3000", f"--user-data-dir={cache_dir}"],
        }
        crashpad_proc = MagicMock()
        crashpad_proc.info = {
            "pid": 1002,
            "name": "msedge.exe",
            "cmdline": ["msedge.exe", "--type=crashpad-handler", f"--user-data-dir={cache_dir}"],
        }
        other_edge = MagicMock()
        other_edge.info = {
            "pid": 1003,
            "name": "msedge.exe",
            "cmdline": ["msedge.exe", "--user-data-dir=C:\\OtherProfile"],
        }

        with patch("start_saki_desktop.psutil.process_iter", return_value=[main_proc, crashpad_proc, other_edge]):
            self.assertEqual(sup._find_desktop_browser_pids(), [1001])

    def test_ensure_ollama_running_launches_detached_when_unreachable(self):
        import start_saki_desktop as sd

        sup = sd.DesktopProcessSupervisor()
        ok_resp = MagicMock()
        ok_resp.status = 200
        ok_resp.__enter__ = MagicMock(return_value=ok_resp)
        ok_resp.__exit__ = MagicMock(return_value=False)

        with patch("start_saki_desktop.urllib.request.urlopen", side_effect=[OSError("offline"), ok_resp]), patch(
            "start_saki_desktop.os.path.isfile", return_value=True
        ), patch("start_saki_desktop.subprocess.Popen") as mock_popen, patch("start_saki_desktop.time.sleep"):
            sup.ensure_ollama_running()
            mock_popen.assert_called_once()
            self.assertEqual(mock_popen.call_args.args[0][1], "serve")


class TestProviderTelemetryAndCircuitGuard(unittest.TestCase):
    def test_generate_respects_fallback_circuit_breaker_and_records_trace(self):
        mgr = LLMProviderManager()
        mgr.ollama.circuit_breaker.reset()
        mgr.gemini.circuit_breaker.reset()
        mgr.fallback_provider_name = "gemini"
        mgr.enable_fallback = True
        mgr.gemini.api_key = "AIzaSyFakeKeyForTesting123456"

        # Trip Gemini fallback circuit breaker so generate() must NOT call fallback.generate
        for _ in range(mgr.gemini.circuit_breaker.failure_threshold):
            mgr.gemini.circuit_breaker.record_failure()

        with patch.object(settings, "LOCAL_ONLY_MODE", False), patch.object(
            settings, "ALLOW_CLOUD_FALLBACK", True
        ), patch.object(settings, "PRIVACY_MODE", "MEDIUM"):
            with patch.object(mgr.ollama, "generate") as mock_ollama, patch.object(
                mgr.gemini, "generate"
            ) as mock_gemini:
                from backend.services.providers.base import FailureCategory, LLMResponse

                mock_ollama.return_value = LLMResponse(
                    text="",
                    provider="ollama",
                    model="qwen3:8b",
                    request_id="req_trace_1",
                    latency_ms=12.0,
                    success=False,
                    error_category=FailureCategory.CONNECTION_ERROR,
                    error_message="offline",
                )
                req = LLMRequest(
                    prompt="Hello",
                    request_id="req_trace_1",
                    selection_reason="unit_test_route",
                )
                resp = mgr.generate(req)

                self.assertFalse(resp.success)
                self.assertEqual(resp.provider, "none")
                mock_gemini.assert_not_called()
                self.assertIsNotNone(resp.telemetry)
                self.assertEqual(resp.telemetry["request_id"], "req_trace_1")
                self.assertEqual(resp.telemetry["selection_reason"], "unit_test_route")
                self.assertEqual(resp.telemetry["gemini_status"], "circuit_open")
                self.assertEqual(resp.telemetry["final_provider"], "none")
                status = mgr.get_status()
                self.assertGreaterEqual(len(status["recent_traces"]), 1)
                self.assertEqual(status["recent_traces"][-1]["request_id"], "req_trace_1")

    def test_generate_records_gemini_fallback_success_trace(self):
        mgr = LLMProviderManager()
        mgr.ollama.circuit_breaker.reset()
        mgr.gemini.circuit_breaker.reset()
        mgr.fallback_provider_name = "gemini"
        mgr.enable_fallback = True
        mgr.gemini.api_key = "AIzaSyFakeKeyForTesting123456"

        with patch.object(settings, "LOCAL_ONLY_MODE", False), patch.object(
            settings, "ALLOW_CLOUD_FALLBACK", True
        ), patch.object(settings, "PRIVACY_MODE", "MEDIUM"):
            with patch.object(mgr.ollama, "generate") as mock_ollama, patch.object(
                mgr.gemini, "generate"
            ) as mock_gemini:
                from backend.services.providers.base import FailureCategory, LLMResponse

                mock_ollama.return_value = LLMResponse(
                    text="",
                    provider="ollama",
                    model="qwen3:8b",
                    request_id="req_trace_2",
                    latency_ms=15.0,
                    success=False,
                    error_category=FailureCategory.TIMEOUT,
                    error_message="timeout",
                )
                mock_gemini.return_value = LLMResponse(
                    text="Fallback answer from Gemini",
                    provider="gemini",
                    model="gemini-2.5-flash",
                    request_id="req_trace_2",
                    latency_ms=85.0,
                    success=True,
                )
                req = LLMRequest(
                    prompt="Explain gravity briefly",
                    request_id="req_trace_2",
                    selection_reason="local_timeout_fallback",
                )
                resp = mgr.generate(req)
                self.assertTrue(resp.success)
                self.assertTrue(resp.fallback_triggered)
                self.assertEqual(resp.provider, "gemini")
                self.assertEqual(resp.telemetry["fallback_trigger"], "primary_ollama_timeout")
                self.assertTrue(resp.telemetry["gemini_invoked"])
                self.assertEqual(resp.telemetry["gemini_status"], "success")
                self.assertEqual(resp.telemetry["final_provider"], "gemini")


class TestVoiceCancellationAndTurnIdSync(unittest.TestCase):
    def test_new_voice_turn_cancels_prior_turn_without_blocking(self):
        import threading
        import time
        from backend.services.voice_orchestrator import voice_orchestrator
        from backend.services.conversation.pipeline import unified_turn_pipeline

        turn1_started = threading.Event()
        turn1_release = threading.Event()
        turn1_cancelled_observed = {"val": False}

        def _fake_stt(audio_input, conversation_id="voice-session", request_id="", language="auto"):
            res = MagicMock()
            res.latency_ms = 5.0
            res.language = "en"
            res.transcript = "first slow utterance" if request_id == "turn_1" else "second interrupting utterance"
            return res

        def _fake_execute_turn(unified_req):
            tid = unified_req.turn_id
            if tid == "turn_1":
                turn1_started.set()
                # Wait briefly up to 1.0s — if Turn 2 works non-blockingly, Turn 2 cancels Turn 1 token immediately!
                for _ in range(40):
                    with unified_turn_pipeline._active_turns_lock:
                        tok = (unified_turn_pipeline._active_turn_tokens.get(unified_req.conversation_id) or {}).get("turn_1")
                    if tok and tok.is_set():
                        turn1_cancelled_observed["val"] = True
                        break
                    time.sleep(0.01)
                turn1_release.wait(timeout=0.5)
            out = MagicMock()
            out.response = f"reply for {tid}"
            out.routing = {"selected_model": "qwen3:8b"}
            out.intent = "casual_chat"
            out.mode = "casual"
            out.awareness = {}
            out.behavior_command = {"animation_id": "SAKI_explain_hands", "state": "SPEAKING"}
            out.audio_base64 = None
            out.tts_telemetry = {"provider": "kokoro", "duration_seconds": 0.0, "latency_ms": 1.0}
            out.detected_language = "en"
            return out

        res1_holder = {}

        def _run_turn1():
            res1_holder["res"] = voice_orchestrator.execute_voice_turn(
                b"RIFF" + b"\x00" * 100,
                conversation_id="bargein_test_conv",
                request_id="turn_1",
            )

        with patch("backend.services.voice_orchestrator.stt_service.transcribe_speech", side_effect=_fake_stt), patch(
            "backend.services.brain_engine.brain_engine.execute_turn", side_effect=_fake_execute_turn
        ):
            t1 = threading.Thread(target=_run_turn1)
            t1.start()
            self.assertTrue(turn1_started.wait(timeout=2.0))

            t0 = time.perf_counter()
            res2 = voice_orchestrator.execute_voice_turn(
                b"RIFF" + b"\x00" * 100,
                conversation_id="bargein_test_conv",
                request_id="turn_2",
            )
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            turn1_release.set()
            t1.join(timeout=2.0)

        self.assertTrue(turn1_cancelled_observed["val"], "Turn 2 must signal Turn 1 cancellation token immediately")
        self.assertTrue(res1_holder["res"].interrupted, "Superseded Turn 1 must finish marked interrupted")
        self.assertFalse(res2.interrupted, "Superseding Turn 2 must succeed without interruption")
        self.assertEqual(res2.request_id, "turn_2")
        self.assertLess(elapsed_ms, 500.0, "Turn 2 must not block behind cancelled Turn 1")

    def test_interruption_controller_cancels_active_pipeline_turn_and_stops_audio(self):
        from backend.services.interruption_controller import interruption_controller
        from backend.services.conversation.pipeline import unified_turn_pipeline

        tok = unified_turn_pipeline.create_or_register_turn_token("intr_conv", "turn_active_1")
        self.assertFalse(tok.is_set())
        rec = interruption_controller.trigger_interruption(
            conversation_id="intr_conv",
            reason="user_barge_in",
            source="unit_test",
        )
        self.assertTrue(rec.success)
        self.assertTrue(tok.is_set())
        unified_turn_pipeline._unregister_turn_token("intr_conv", "turn_active_1")


class TestEmotionRoutingAndStructuredSearchFallback(unittest.TestCase):
    def test_emotion_words_switch_models_dynamically(self):
        from backend.core.config import settings
        from backend.services.orchestrator import SakiModelOrchestrator

        sad_decision = SakiModelOrchestrator.classify_request(
            query="I am feeling really sad and stressed today",
            previous_model=settings.MODEL_PHI3,
        )
        self.assertEqual(sad_decision.selected_model, settings.MODEL_HERMES)
        self.assertEqual(sad_decision.conversation_mode, "support")
        self.assertIn(sad_decision.detected_emotion, ("sad", "anxious", "upset"))
        self.assertTrue(sad_decision.should_switch_model)

        happy_decision = SakiModelOrchestrator.classify_request(
            query="Yay, it finally works! I am feeling so happy!",
            previous_model=settings.MODEL_HERMES,
        )
        self.assertEqual(happy_decision.selected_model, settings.MODEL_PHI3)
        self.assertEqual(happy_decision.conversation_mode, "casual")
        self.assertIn(happy_decision.detected_emotion, ("celebrating", "happy"))
        self.assertTrue(happy_decision.should_switch_model)

        code_frust = SakiModelOrchestrator.classify_request(
            query="I'm frustrated with this Python error. Fix it.",
            previous_model=settings.MODEL_PHI3,
        )
        self.assertEqual(code_frust.selected_model, settings.MODEL_CODER)
        self.assertEqual(code_frust.conversation_mode, "builder")

    def test_biryani_tumkur_search_grounding_and_structured_fallback(self):
        qu = parse_query_understanding("best place to eat biryani in Tumkur")
        self.assertEqual(qu.location, "Tumakuru")
        self.assertIn("biryani", qu.search_query_optimized.lower())
        self.assertIn("tumakuru", qu.search_query_optimized.lower())

        dec = decide_action("best place to eat biryani in Tumkur")
        self.assertEqual(dec.action, ACTION_WEB_SEARCH)

        # Case 1: Web search returned verified places while LLM backup returned 429 -> format grounded answer
        idempotency_manager._completed_cache.clear()
        ev_pkg = EvidencePackage(
            query="best place to eat biryani in Tumkur",
            evidence_status="SUFFICIENT",
            evidence_items=[
                EvidenceItem(
                    title="Top Biryani Spots in Tumakuru",
                    domain="example.com",
                    url="https://example.com/tumakuru-biryani",
                    content="Popular local spots in Tumakuru include Hotel Pavithra and Donne Biryani House.",
                )
            ],
        )
        turn_ok = TurnRequest(
            user_input="best place to eat biryani in Tumkur",
            conversation_id="tumkur_search_fallback_1",
            turn_id="tumkur_turn_1",
        )
        with patch(
            "backend.services.web_controller.WebIntelligenceController.execute",
            return_value=WebExecutionResult(
                web_required=True,
                provider="DuckDuckGo",
                provider_status="SUCCESS",
                provider_call_count=1,
                result_count=1,
                evidence_count=1,
                evidence_passed_to_model=True,
                evidence_package=ev_pkg,
                evidence_items=ev_pkg.evidence_items,
                grounded_prompt_block="<external_web_content>Hotel Pavithra</external_web_content>",
            ),
        ), patch(
            "backend.services.conversation.pipeline.stream_model",
            return_value=iter(["Inference engine stream error: Cloud backup quota or rate limit exceeded (HTTP 429)."]),
        ), patch(
            "backend.services.conversation.pipeline.canary_memory_manager.update_turn_memory"
        ), patch(
            "backend.services.conversation.pipeline.append_message_to_conversation"
        ):
            res = unified_turn_pipeline.execute_sync(turn_ok)
            self.assertIn("Top Biryani Spots in Tumakuru", res.response_text)
            self.assertIn("https://example.com/tumakuru-biryani", res.response_text)
            self.assertNotIn("Inference engine stream error:", res.response_text)
        idempotency_manager.release_turn(turn_ok.conversation_id, turn_ok.turn_id)

        # Case 2: Both web search & LLM providers fail -> clean Structured Fallback Report
        turn_fail = TurnRequest(
            user_input="best place to eat biryani in Tumkur",
            conversation_id="tumkur_search_fallback_2",
            turn_id="tumkur_turn_2",
        )
        with patch(
            "backend.services.web_controller.WebIntelligenceController.execute",
            return_value=WebExecutionResult(
                web_required=True,
                provider="DuckDuckGo",
                provider_status="FAILURE",
                provider_call_count=1,
                result_count=0,
                evidence_count=0,
            ),
        ), patch(
            "backend.services.conversation.pipeline.stream_model",
            return_value=iter(["Inference engine stream error: Cloud backup quota or rate limit exceeded (HTTP 429)."]),
        ), patch(
            "backend.services.conversation.pipeline.canary_memory_manager.update_turn_memory"
        ) as mock_mem, patch(
            "backend.services.conversation.pipeline.append_message_to_conversation"
        ) as mock_append:
            res_fail = unified_turn_pipeline.execute_sync(turn_fail)
            self.assertIn("Inference engine stream error:", res_fail.response_text)
            self.assertIn("### Structured Fallback Report", res_fail.response_text)
            self.assertIn("Accuracy Guard", res_fail.response_text)
            mock_mem.assert_not_called()
            mock_append.assert_not_called()
        idempotency_manager.release_turn(turn_fail.conversation_id, turn_fail.turn_id)

    def test_windows_hidden_subprocess_kwargs_suppresses_console_windows(self):
        import os
        import start_saki_desktop as sd

        kw = sd._win_hidden_kwargs()
        if os.name == "nt":
            self.assertEqual(kw.get("creationflags"), 0x08000000)
            self.assertIn("startupinfo", kw)
            self.assertEqual(kw["startupinfo"].wShowWindow, 0)

    def test_browser_launcher_reuses_healthy_services_and_suppresses_consoles(self):
        import os
        import start_saki

        kw = start_saki._win_hidden_kwargs()
        if os.name == "nt":
            self.assertEqual(kw.get("creationflags"), 0x08000000)
            self.assertEqual(kw["startupinfo"].wShowWindow, 0)

        with patch("start_saki.check_ollama_service"), patch(
            "start_saki._is_http_ready", return_value=True
        ), patch("start_saki._refresh_desktop_shortcut") as mock_shortcut, patch(
            "start_saki.webbrowser.open"
        ) as mock_open:
            start_saki.launch_all()
            mock_shortcut.assert_called_once()
            mock_open.assert_called_once_with("http://localhost:3000")

    def test_gemini_search_cascades_across_models_on_rate_limit(self):
        from types import SimpleNamespace
        from backend.core.config import settings
        from backend.services.gemini_search import GeminiSearchProvider

        called_urls = []

        class _FakeClient:
            def __init__(self, *args, **kwargs):
                pass

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def post(self, url, json=None):
                called_urls.append(url)
                if "gemini-2.5-flash:" in url:
                    return SimpleNamespace(status_code=429, json=lambda: {})
                return SimpleNamespace(
                    status_code=200,
                    json=lambda: {
                        "candidates": [
                            {
                                "content": {"parts": [{"text": "Hotel Athithi in Tumakuru is known for donne biryani."}]},
                                "groundingMetadata": {
                                    "webSearchQueries": ["best biryani tumakuru"],
                                    "groundingChunks": [
                                        {"web": {"uri": "https://example.org/tumakuru-biryani", "title": "Tumakuru Biryani Guide"}}
                                    ],
                                    "groundingSupports": [],
                                },
                            }
                        ]
                    },
                )

        with patch.object(settings, "ENABLE_GEMINI_SEARCH", True), patch.object(
            settings, "GEMINI_API_KEY", "test-key"
        ), patch.object(settings, "GEMINI_SEARCH_MODEL", "gemini-2.5-flash"), patch(
            "backend.services.gemini_search.httpx.Client", _FakeClient
        ):
            items = GeminiSearchProvider.search("best biryani in Tumakuru", max_results=3)

        self.assertGreaterEqual(len(called_urls), 2)
        self.assertIn("gemini-2.5-flash:", called_urls[0])
        self.assertIn("gemini-2.0-flash:", called_urls[1])
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["provider_status"], "SUCCESS")
        self.assertIn("Tumakuru", items[0]["snippet"])

    def test_web_controller_hybrid_falls_back_to_nominatim_for_local_places(self):
        from backend.core.config import settings
        from backend.services.web_controller import WebIntelligenceController

        osm_mock_results = [
            {
                "title": "Nati Mane Biryani (Tumakuru)",
                "snippet": "Verified local place: Nati Mane Biryani, Tumakuru, Karnataka.",
                "url": "https://www.openstreetmap.org/node/123456",
                "domain": "openstreetmap.org",
                "provider": "OpenStreetMap Nominatim",
                "provider_status": "SUCCESS",
            }
        ]

        with patch.object(settings, "SEARCH_PROVIDER", "hybrid"), patch(
            "backend.services.web_controller.GeminiSearchProvider.search",
            return_value=[{"provider": "gemini", "provider_status": "FAILURE", "error_detail": "HTTP_429"}],
        ), patch(
            "backend.services.world_access_manager.DuckDuckGoSearchProvider.search",
            return_value=[],
        ), patch(
            "backend.services.world_access_manager.NominatimSearchProvider.search",
            return_value=osm_mock_results,
        ) as mock_osm:
            items, calls = WebIntelligenceController._run_configured_search(
                "best place to eat biryani in tumkur",
                max_results=4,
                location="Tumakuru",
                topic="food",
            )

        self.assertEqual(calls, 3)
        mock_osm.assert_called_once_with("biryani Tumakuru", max_results=4)
        self.assertEqual(items, osm_mock_results)

    def test_launchers_use_direct_node_without_cmd_wrapper(self):
        import start_saki
        import start_saki_desktop as sd

        with patch("start_saki.shutil.which", return_value="C:/Program Files/nodejs/node.exe"), patch(
            "start_saki.os.path.isfile", return_value=True
        ):
            cmd = start_saki._next_command("start")
            self.assertEqual(cmd[0], "C:/Program Files/nodejs/node.exe")
            self.assertTrue(cmd[1].replace("\\", "/").endswith("frontend/node_modules/next/dist/bin/next"))
            self.assertEqual(cmd[2], "start")
            self.assertFalse(any("npm.cmd" in part.lower() for part in cmd))

        with patch("start_saki_desktop.shutil.which", return_value="C:/Program Files/nodejs/node.exe"), patch(
            "start_saki_desktop.os.path.isfile", return_value=True
        ):
            cmd_d = sd._next_command("start")
            self.assertEqual(cmd_d[0], "C:/Program Files/nodejs/node.exe")
            self.assertTrue(cmd_d[1].replace("\\", "/").endswith("frontend/node_modules/next/dist/bin/next"))
            self.assertEqual(cmd_d[2], "start")


if __name__ == "__main__":
    unittest.main()
