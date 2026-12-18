"""
Focused regression suite for Telugu, Kannada, and English input preservation,
language routing, repeated-response prevention, and frontend/backend telemetry.
"""
import json
import os
import uuid
import pytest

from brain.language_detector import detect_language
from backend.core.saki_persona import build_saki_system_prompt
from backend.services.multilingual_service import multilingual_service
from backend.services.conversation.idempotency import idempotency_manager
from backend.services.conversation.pipeline import unified_turn_pipeline
from backend.services.conversation.types import TurnRequest, TurnResult, turn_result_to_chat_response


def test_brain_language_detector_supports_te_kn_en():
    te_res = detect_language("తెలంగాణ రాజధాని ఏది?")
    kn_res = detect_language("ಕರ್ನಾಟಕದ ರಾಜಧಾನಿ ಯಾವುದು?")
    en_res = detect_language("What is the capital of France?")
    assert te_res.language == "te" and te_res.confidence >= 0.8
    assert kn_res.language == "kn" and kn_res.confidence >= 0.8
    assert en_res.language == "en" and en_res.confidence >= 0.8


def test_unicode_script_distribution_preserves_codepoints():
    te = "తెలంగాణ రాజధాని ఏది? Python కూడా చెప్పండి."
    kn = "ಕರ್ನಾಟಕದ ರಾಜಧಾನಿ ಯಾವುದು? Python ಕೂಡ ಹೇಳಿ."
    te_dist = multilingual_service.get_script_distribution(te)
    kn_dist = multilingual_service.get_script_distribution(kn)
    assert te_dist["telugu_chars"] > 10
    assert te_dist["kannada_chars"] == 0
    assert te_dist["latin_chars"] == 6
    assert kn_dist["kannada_chars"] > 10
    assert kn_dist["telugu_chars"] == 0
    assert kn_dist["latin_chars"] == 6


def test_auto_mode_routes_unicode_te_kn_independently_of_english_ui():
    te_prof = multilingual_service.classify_text("తెలంగాణ రాజధాని ఏది?", language_mode="AUTO")
    kn_prof = multilingual_service.classify_text("ಕರ್ನಾಟಕದ ರಾಜಧಾನಿ ಯಾವುದು?", language_mode="AUTO")
    te_target = multilingual_service.determine_target_response_language(te_prof, "తెలంగాణ రాజధాని ఏది?", "AUTO")
    kn_target = multilingual_service.determine_target_response_language(kn_prof, "ಕರ್ನಾಟಕದ ರಾಜಧಾನಿ ಯಾವುದು?", "AUTO")
    assert te_target.language == "te"
    assert kn_target.language == "kn"


def test_persona_prompts_do_not_contain_copyable_canned_greetings():
    te_prompt = build_saki_system_prompt(mode="casual", language="te")
    kn_prompt = build_saki_system_prompt(mode="casual", language="kn")
    assert "నమస్కారం! నేను బాగున్నాను" not in te_prompt
    assert "ನಮಸ್ಕಾರ! ನಾನು ಚೆನ್ನಾಗಿದ್ದೇನೆ" not in kn_prompt
    assert "Do NOT repeat generic greetings" in te_prompt
    assert "Do NOT repeat generic greetings" in kn_prompt


def test_turn_result_propagates_tts_telemetry():
    res = TurnResult(
        turn_id="turn_tts_test",
        conversation_id="conv_tts_test",
        response_text="హలో",
        detected_language="te",
        has_audio=True,
        audio_duration_sec=1.5,
        tts_latency_ms=412.5,
        voice_used="te_saki",
    )
    chat_res = turn_result_to_chat_response(res)
    assert chat_res.tts_telemetry is not None
    assert chat_res.tts_telemetry["latency_ms"] == 412.5
    assert chat_res.tts_telemetry["voice"] == "te_saki"


def test_idempotency_prevents_duplicate_turn_execution():
    conv_id = f"conv_idem_{uuid.uuid4().hex[:8]}"
    turn_id = f"turn_idem_{uuid.uuid4().hex[:8]}"
    accepted = idempotency_manager.register_turn(conv_id, turn_id)
    assert accepted is True

    done = TurnResult(turn_id=turn_id, conversation_id=conv_id, response_text="హైదరాబాద్.", detected_language="te")
    idempotency_manager.complete_turn(conv_id, turn_id, done)

    accepted2 = idempotency_manager.register_turn(conv_id, turn_id)
    cached2 = idempotency_manager.get_cached_result(conv_id, turn_id)
    assert accepted2 is False
    assert cached2 is not None and cached2.response_text == "హైదరాబాద్."


def test_frontend_ime_and_turn_id_guards_present():
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    with open(os.path.join(root, "frontend", "src", "components", "InputBox.tsx"), "r", encoding="utf-8") as f:
        input_src = f.read()
    with open(os.path.join(root, "frontend", "src", "components", "ChatWindow.tsx"), "r", encoding="utf-8") as f:
        chat_src = f.read()
    with open(os.path.join(root, "frontend", "src", "lib", "api.ts"), "r", encoding="utf-8") as f:
        api_src = f.read()

    assert "isComposingRef" in input_src
    assert "keyCode === 229" in input_src
    assert "isTypingRef" in chat_src
    assert "activeTurnIdRef" in chat_src
    assert "turn_id: resolvedTurnId" in api_src
    assert "language_mode" in api_src


def test_long_te_kn_paragraphs_not_falsely_flagged_as_repetition():
    long_te = (
        "ఆధునిక కృత్రిమ మేధస్సు మరియు సహజ భాషా ప్రాసెసింగ్ రంగాలలో స్థానిక భాషలకు మద్దతు ఇవ్వడం చాలా అవసరం. "
        "తెలుగు వంటి ద్రావిడ భాషలలో సంక్లిష్టమైన వ్యాకరణ నిర్మాణాలు, సంధులు మరియు సమాసాలు ఉంటాయి. "
        "సకి సిస్టమ్ పూర్తిగా స్థానికంగా పనిచేస్తూ యూనికోడ్ అక్షరాలను ఎటువంటి మార్పు లేకుండా భద్రపరచగలదా?"
    )
    long_kn = (
        "ಆಧುನಿಕ ಕೃತಕ ಬುದ್ಧಿಮತ್ತೆ ಮತ್ತು ನೈಸರ್ಗಿಕ ಭಾಷಾ ಸಂಸ್ಕರಣೆ ಕ್ಷೇತ್ರಗಳಲ್ಲಿ ಪ್ರಾದೇಶಿಕ ಭಾಷೆಗಳಿಗೆ ಬೆಂಬಲ ನೀಡುವುದು ಬಹಳ ಮುಖ್ಯವಾಗಿದೆ. "
        "ಕನ್ನಡ ಭಾಷೆಯ ವ್ಯಾಕರಣ ಮತ್ತು ಯುನಿಕೋಡ್ ಅಕ್ಷರಗಳನ್ನು ಯಾವುದೇ ಬದಲಾವಣೆ ಇಲ್ಲದೆ ಸ್ಥಳೀಯ ವ್ಯವಸ್ಥೆಯಲ್ಲಿ ಉಳಿಸಿಕೊಳ್ಳುವುದು ಅತ್ಯಗತ್ಯ. "
        "ಸಕಿ ವ್ಯವಸ್ಥೆಯು ಕನ್ನಡ ಯುನಿಕೋಡ್ ಪಠ್ಯವನ್ನು ನಿಖರವಾಗಿ ಗುರುತಿಸಿ ಕನ್ನಡದಲ್ಲೇ ಉತ್ತರ ನೀಡಬಲ್ಲದೇ?"
    )
    p_te = multilingual_service.classify_text(long_te, language_mode="AUTO")
    p_kn = multilingual_service.classify_text(long_kn, language_mode="AUTO")
    assert p_te.language == "te" and p_te.script_plausible is True and p_te.recognition_uncertain is False
    assert p_kn.language == "kn" and p_kn.script_plausible is True and p_kn.recognition_uncertain is False


def test_chat_request_preserves_turn_id_for_idempotency():
    from backend.models.schemas import ChatRequest
    from backend.services.conversation.types import chat_request_to_turn_request

    req = ChatRequest(message="తెలంగాణ రాజధాని ఏది?", conversation_id="conv_id", turn_id="turn_custom_99")
    t_req = chat_request_to_turn_request(req)
    assert t_req.turn_id == "turn_custom_99"
    assert t_req.request_id == "turn_custom_99"


def test_manual_kn_mode_overrides_shared_romanized_words():
    prof = multilingual_service.classify_text("Damaskara Sakhi Karnata Kada Rajadhani Gaudu", language_mode="KN")
    target = multilingual_service.determine_target_response_language(
        prof, "Damaskara Sakhi Karnata Kada Rajadhani Gaudu", manual_mode="KN"
    )
    assert target.language == "kn"
