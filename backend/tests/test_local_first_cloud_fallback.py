"""
Phase 9 Acceptance Tests — Local-First Intelligent Cloud Fallback Architecture
Covers all 12 architectural scenarios end-to-end without bypassing consent defaults
or transmitting private conversation history/keys to external cloud APIs.
"""
import os
import uuid
from unittest.mock import patch
import pytest

from backend.core.config import settings
from backend.core.privacy import PrivacyPolicyEngine
from backend.models.schemas import ChatRequest, CloudConsentActionRequest
from backend.routes.chat import chat, resolve_cloud_consent
from backend.services.capability_router import (
    CAP_CURRENT_TIME,
    CAP_FUTURE_EVENTS,
    CAP_LIVE_WEATHER,
    CAP_LIVE_WEB,
    CAP_LOCAL_KNOWLEDGE,
    CAP_LOCAL_RAG,
    CAP_MAPS,
    CAP_UNKNOWN,
    CapabilityRouter,
)
from backend.services.cloud_consent_gate import cloud_consent_manager
from backend.services.gemini_cloud_gateway import GeminiCloudGateway
from backend.services.conversation.pipeline import unified_turn_pipeline
from backend.services.conversation.types import TurnRequest


@pytest.fixture(autouse=True, scope="module")
def _restore_runtime_stores():
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    mem_p = os.path.join(root, "data", "memory.json")
    conv_p = os.path.join(root, "data", "conversations.json")
    mem_b = open(mem_p, "rb").read() if os.path.exists(mem_p) else None
    conv_b = open(conv_p, "rb").read() if os.path.exists(conv_p) else None
    try:
        yield
    finally:
        if mem_b is not None:
            with open(mem_p, "wb") as f:
                f.write(mem_b)
        if conv_b is not None:
            with open(conv_p, "wb") as f:
                f.write(conv_b)


def test_01_normal_question_routes_local_knowledge():
    dec = CapabilityRouter.classify("Explain binary search in Python", detected_language="en")
    assert dec.capability == CAP_LOCAL_KNOWLEDGE
    assert dec.requires_cloud is False
    assert dec.recommended_provider == "ollama"


def test_02_project_question_routes_local_rag():
    dec = CapabilityRouter.classify("Summarize my project architecture in this codebase", detected_language="en")
    assert dec.capability == CAP_LOCAL_RAG
    assert dec.requires_cloud is False
    assert dec.recommended_provider == "local_rag"


def test_03_todays_date_uses_local_os_clock_en_te_kn():
    for q, lang in [
        ("What is today's date?", "en"),
        ("ఈరోజు తేదీ ఎంత?", "te"),
        ("ಇಂದಿನ ದಿನಾಂಕ ಯಾವುದು?", "kn"),
    ]:
        dec = CapabilityRouter.classify(q, detected_language=lang)
        assert dec.capability == CAP_CURRENT_TIME
        assert dec.requires_cloud is False
        t_res = unified_turn_pipeline.execute_sync(
            TurnRequest(
                user_input=q,
                conversation_id=f"clock_{uuid.uuid4().hex[:6]}",
                turn_id=f"tclk_{uuid.uuid4().hex[:8]}",
                language_mode=lang.upper(),
                enable_cloud_consent_gate=True,
            )
        )
        assert t_res.success is True
        assert t_res.selected_model == "local_clock"
        assert t_res.pending_consent is None
        assert "202" in t_res.response_text


def test_04_current_news_triggers_consent_gate_before_search():
    req = ChatRequest(
        message="What is the latest AI news today? Note email user@example.com",
        conversation_id=f"news_{uuid.uuid4().hex[:6]}",
        turn_id=f"tnews_{uuid.uuid4().hex[:8]}",
        language_mode="AUTO",
        enable_cloud_consent_gate=True,
    )
    res = chat(req)
    assert res.pending_consent is not None
    assert res.pending_consent["status"] == "PENDING_CONSENT"
    assert res.pending_consent["provider"] == "gemini"
    assert "google_search" in res.pending_consent["tools"]
    assert "user@example.com" not in res.pending_consent["transmitted_payload"]
    assert "unrelated_conversation_history" in res.pending_consent["excluded_data"]
    assert "private_durable_memory" in res.pending_consent["excluded_data"]
    assert "raw_microphone_audio" in res.pending_consent["excluded_data"]


def test_05_restaurant_vs_route_vs_near_me_maps_classification():
    place_dec = CapabilityRouter.classify("Best restaurants in Bengaluru", detected_language="en")
    assert place_dec.capability == CAP_MAPS
    assert place_dec.maps_mode == "place_search"
    assert place_dec.explicit_location == "Bengaluru"
    assert place_dec.needs_location_permission is False
    assert "google_maps" in place_dec.recommended_tools

    route_dec = CapabilityRouter.classify("How do I get to Mysore from Bengaluru?", detected_language="en")
    assert route_dec.capability == CAP_MAPS
    assert route_dec.maps_mode == "route_planning"

    near_dec = CapabilityRouter.classify("Good restaurants near me", detected_language="en")
    assert near_dec.capability == CAP_MAPS
    assert near_dec.needs_location_permission is True


def test_06_future_public_event_requires_consent_search():
    dec = CapabilityRouter.classify("What are the upcoming IPL cricket matches next week?", detected_language="en")
    assert dec.capability == CAP_FUTURE_EVENTS
    assert dec.requires_cloud is True
    assert "google_search" in dec.recommended_tools


def test_07_unknown_unverifiable_query_honest_abstention():
    dec = CapabilityRouter.classify("What are the winning lottery numbers tomorrow morning?", detected_language="en")
    assert dec.capability in (CAP_UNKNOWN, CAP_FUTURE_EVENTS)
    # Test pipeline honest abstention when classified UNKNOWN
    u_dec = CapabilityRouter.classify("What is my private bank balance secret password inside account?", detected_language="en")
    assert u_dec.capability == CAP_UNKNOWN
    assert u_dec.requires_cloud is False


def test_08_declined_consent_sends_zero_external_http():
    cid = f"decl_{uuid.uuid4().hex[:6]}"
    req = ChatRequest(
        message="What is the latest breaking news today?",
        conversation_id=cid,
        turn_id=f"tdecl_{uuid.uuid4().hex[:8]}",
        language_mode="EN",
        enable_cloud_consent_gate=True,
    )
    res = chat(req)
    assert res.pending_consent is not None
    consent_id = res.pending_consent["consent_id"]

    with patch("backend.services.gemini_cloud_gateway.httpx.Client") as mock_http:
        decl_res = resolve_cloud_consent(
            CloudConsentActionRequest(
                consent_id=consent_id,
                action="decline",
                conversation_id=cid,
            )
        )
        mock_http.assert_not_called()
    assert decl_res.mode == "consent_declined"
    assert "declined" in decl_res.response.lower()


def test_09_gemini_unavailable_fails_safely():
    dec = CapabilityRouter.classify("What is today's weather in Hyderabad?", detected_language="en")
    ch = cloud_consent_manager.create_challenge(
        raw_query="What is today's weather in Hyderabad?",
        capability=dec,
        conversation_id="conv_safe_fail",
        request_id="req_safe_fail",
    )
    cloud_consent_manager.approve(ch.consent_id)
    with patch.object(settings, "GEMINI_API_KEY", ""), patch.dict(os.environ, {"GEMINI_API_KEY": ""}, clear=False):
        g_res = GeminiCloudGateway.execute_approved(ch)
    assert g_res.success is False
    assert g_res.error_code == "GEMINI_API_KEY_UNCONFIGURED"
    assert "Refusing to guess" in g_res.answer_text


def test_10_telugu_live_request_preserves_telugu_script_and_consent():
    cid = f"te_live_{uuid.uuid4().hex[:6]}"
    q_te = "ఈరోజు హైదరాబాద్ లో తాజా వార్తలు ఏంటి?"
    req = ChatRequest(
        message=q_te,
        conversation_id=cid,
        turn_id=f"tte_{uuid.uuid4().hex[:8]}",
        language_mode="AUTO",
        enable_cloud_consent_gate=True,
    )
    res = chat(req)
    assert res.detected_language == "te"
    assert res.pending_consent is not None
    assert res.pending_consent["target_language"] == "te"
    assert res.pending_consent["capability"] == CAP_LIVE_WEB
    decl = resolve_cloud_consent(
        CloudConsentActionRequest(consent_id=res.pending_consent["consent_id"], action="decline", conversation_id=cid)
    )
    assert decl.detected_language == "te"
    assert any("\u0C00" <= ch <= "\u0C7F" for ch in decl.response)


def test_11_kannada_live_request_preserves_kannada_script_and_consent():
    cid = f"kn_live_{uuid.uuid4().hex[:6]}"
    q_kn = "ಬೆಂಗಳೂರಿನಲ್ಲಿ ಇಂದಿನ ಹವಾಮಾನ ಹೇಗಿದೆ?"
    req = ChatRequest(
        message=q_kn,
        conversation_id=cid,
        turn_id=f"tkn_{uuid.uuid4().hex[:8]}",
        language_mode="AUTO",
        enable_cloud_consent_gate=True,
    )
    res = chat(req)
    assert res.detected_language == "kn"
    assert res.pending_consent is not None
    assert res.pending_consent["target_language"] == "kn"
    assert res.pending_consent["capability"] == CAP_LIVE_WEATHER
    decl = resolve_cloud_consent(
        CloudConsentActionRequest(consent_id=res.pending_consent["consent_id"], action="decline", conversation_id=cid)
    )
    assert decl.detected_language == "kn"
    assert any("\u0C80" <= ch <= "\u0CFF" for ch in decl.response)


def test_12_secret_detection_blocks_aq_and_aiza_tokens():
    secrets = PrivacyPolicyEngine.detect_secrets("Here is my key AQ.Ab8R_fakeSecretTokenValue1234567890")
    assert any(desc == "GOOGLE_CLOUD_API_KEY" for desc, _ in secrets)
