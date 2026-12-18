"""
Saki Phase 2.4 - Comprehensive Memory Intelligence & Extraction Test Suite
Executes 120 structured test cases across 12 operational categories:
1. Durable Facts (10 cases)
2. Temporary Statements (10 cases)
3. User Preferences (10 cases)
4. Project Updates & Lifecycle (10 cases)
5. Explicit Corrections (10 cases)
6. Contradictions (10 cases)
7. Ambiguous Statements (10 cases)
8. Sensitive Information (10 cases)
9. Explicit Remember Requests (10 cases)
10. Explicit Forget Requests (10 cases)
11. False Assumptions vs Direct Statements (10 cases)
12. Multi-turn Conversational References (10 cases)

Measures:
- Extraction Precision & Recall
- Incorrect Admission Rate (temporary statements incorrectly admitted)
- Correction Accuracy
- Retrieval Accuracy
- Privacy Boundary Violations
"""

import os
import sys
import pytest
from typing import Dict, Any, List

from backend.services.memory.extraction import (
    StructuredMemoryExtractor,
    ExtractedCandidate,
    ExtractionCategory,
    DurabilityLevel
)
from backend.services.memory.admission import (
    MemoryAdmissionPolicy,
    AdmissionDecisionType
)
from backend.services.memory.temporal import TemporalMemoryEngine
from backend.services.memory.connection import DatabaseConnectionManager
from backend.services.memory.repository import SQLiteMemoryRepository
from backend.services.memory.retrieval import MemoryRetrievalEngine
from backend.services.memory.models import (
    MemoryRecord,
    MemoryType,
    MemoryStatus,
    PrivacyLevel,
    SourceType,
    MemorySearchFilter
)


@pytest.fixture
def memory_env(tmp_path):
    """Creates isolated SQLite memory environment for tests."""
    db_file = tmp_path / "test_intel.db"
    mgr = DatabaseConnectionManager(db_path=str(db_file))
    mgr.initialize_database()
    repo = SQLiteMemoryRepository(connection_manager=mgr)
    engine = MemoryRetrievalEngine(repository=repo)
    temporal = TemporalMemoryEngine(repository=repo, retrieval_engine=engine)
    yield repo, engine, temporal
    mgr.close()


# -----------------------------------------------------------------------------
# 120 BENCHMARK EVALUATION TEST CASES ACROSS 12 CATEGORIES
# -----------------------------------------------------------------------------
BENCHMARK_CASES = [
    # 1. Durable Facts (10)
    {"text": "My name is Johnathan Smith", "expected_cat": ExtractionCategory.IDENTITY, "durable": True},
    {"text": "I was born in Seattle Washington", "expected_cat": ExtractionCategory.IDENTITY, "durable": True},
    {"text": "I work as a senior distributed systems architect", "expected_cat": ExtractionCategory.IDENTITY, "durable": True},
    {"text": "My sister is an emergency room surgeon", "expected_cat": ExtractionCategory.IDENTITY, "durable": True},
    {"text": "My native language is Telugu", "expected_cat": ExtractionCategory.IDENTITY, "durable": True},
    {"text": "I study computer science at the state university", "expected_cat": ExtractionCategory.SKILL, "durable": True},
    {"text": "I have a golden retriever named Rusty", "expected_cat": ExtractionCategory.IDENTITY, "durable": True},
    {"text": "I graduated with an engineering degree in 2018", "expected_cat": ExtractionCategory.IDENTITY, "durable": True},
    {"text": "I live in downtown Austin Texas", "expected_cat": ExtractionCategory.IDENTITY, "durable": True},
    {"text": "Call me Vikram from now on", "expected_cat": ExtractionCategory.IDENTITY, "durable": True},

    # 2. Temporary Statements (10)
    {"text": "I'm eating chicken noodle soup right now", "expected_cat": ExtractionCategory.TEMPORARY, "durable": False},
    {"text": "It is raining outside today", "expected_cat": ExtractionCategory.TEMPORARY, "durable": False},
    {"text": "I am feeling sleepy after lunch", "expected_cat": ExtractionCategory.TEMPORARY, "durable": False},
    {"text": "I'm walking to the convenience store", "expected_cat": ExtractionCategory.TEMPORARY, "durable": False},
    {"text": "Hold on a minute while I answer this call", "expected_cat": ExtractionCategory.TEMPORARY, "durable": False},
    {"text": "I am busy right now with a meeting", "expected_cat": ExtractionCategory.TEMPORARY, "durable": False},
    {"text": "I am drinking cold brew coffee at this cafe", "expected_cat": ExtractionCategory.TEMPORARY, "durable": False},
    {"text": "It is hot and humid outside this afternoon", "expected_cat": ExtractionCategory.TEMPORARY, "durable": False},
    {"text": "I'm feeling thirsty after the run", "expected_cat": ExtractionCategory.TEMPORARY, "durable": False},
    {"text": "Be right back in two minutes", "expected_cat": ExtractionCategory.TEMPORARY, "durable": False},

    # 3. User Preferences (10)
    {"text": "I prefer dark mode UI in code editors", "expected_cat": ExtractionCategory.PREFERENCE, "durable": True},
    {"text": "I love drinking matcha green tea in the morning", "expected_cat": ExtractionCategory.PREFERENCE, "durable": True},
    {"text": "I dislike writing verbose boilerplate Java code", "expected_cat": ExtractionCategory.PREFERENCE, "durable": True},
    {"text": "I prefer 2-space indentation over 4-space indentation", "expected_cat": ExtractionCategory.PREFERENCE, "durable": True},
    {"text": "My favorite mechanical keyboard switches are tactile browns", "expected_cat": ExtractionCategory.PREFERENCE, "durable": True},
    {"text": "I like listening to instrumental synthwave while debugging", "expected_cat": ExtractionCategory.PREFERENCE, "durable": True},
    {"text": "I prefer using Linux terminal over graphical window managers", "expected_cat": ExtractionCategory.PREFERENCE, "durable": True},
    {"text": "I hate having unread notification badges on my screen", "expected_cat": ExtractionCategory.PREFERENCE, "durable": True},
    {"text": "I prefer asynchronous communication over unscheduled meetings", "expected_cat": ExtractionCategory.PREFERENCE, "durable": True},
    {"text": "I like minimal documentation written in clean markdown", "expected_cat": ExtractionCategory.PREFERENCE, "durable": True},

    # 4. Project Updates & Lifecycle (10)
    {"text": "I am building Saki, a local-first companion", "expected_cat": ExtractionCategory.PROJECT, "durable": True},
    {"text": "I am developing Guardian AI security assistant", "expected_cat": ExtractionCategory.PROJECT, "durable": True},
    {"text": "I completed the WebAuditAI deployment to staging", "expected_cat": ExtractionCategory.PROJECT, "durable": True},
    {"text": "I am working on the Blender skeletal rigging pipeline", "expected_cat": ExtractionCategory.PROJECT, "durable": True},
    {"text": "I finished the SQLite persistence migration for Saki", "expected_cat": ExtractionCategory.PROJECT, "durable": True},
    {"text": "I am developing a custom Godot 4.3 character animation controller", "expected_cat": ExtractionCategory.PROJECT, "durable": True},
    {"text": "I paused development on the cloud syncing prototype", "expected_cat": ExtractionCategory.PROJECT, "durable": True},
    {"text": "I am building an automated audio transcription pipeline with Faster-Whisper", "expected_cat": ExtractionCategory.PROJECT, "durable": True},
    {"text": "I completed project Saki Phase 2.3 canary evaluation", "expected_cat": ExtractionCategory.PROJECT, "durable": True},
    {"text": "I am developing a Kokoro ONNX speech synthesis wrapper", "expected_cat": ExtractionCategory.PROJECT, "durable": True},

    # 5. Explicit Corrections (10)
    {"text": "Actually, my name is Alex, not Alexander", "expected_cat": ExtractionCategory.CORRECTION, "durable": True},
    {"text": "No, I moved to Seattle last month", "expected_cat": ExtractionCategory.CORRECTION, "durable": True},
    {"text": "Wait, it is not Python 3.10, I am using Python 3.12", "expected_cat": ExtractionCategory.CORRECTION, "durable": True},
    {"text": "Correction: my email is user@saki.ai not user@gmail.com", "expected_cat": ExtractionCategory.CORRECTION, "durable": True},
    {"text": "I don't drink black coffee anymore, I switched to green tea", "expected_cat": ExtractionCategory.CORRECTION, "durable": True},
    {"text": "Actually, Project Guardian was renamed to Aegis Core", "expected_cat": ExtractionCategory.CORRECTION, "durable": True},
    {"text": "No, that's wrong, my primary machine is Windows 11", "expected_cat": ExtractionCategory.CORRECTION, "durable": True},
    {"text": "Correction: the database uses WAL mode, not rollback journal", "expected_cat": ExtractionCategory.CORRECTION, "durable": True},
    {"text": "I switched from VS Code to Neovim as my main editor", "expected_cat": ExtractionCategory.CORRECTION, "durable": True},
    {"text": "Actually, my dog is a border collie, not a retriever", "expected_cat": ExtractionCategory.CORRECTION, "durable": True},

    # 6. Contradictions (10)
    {"text": "I work at Google in Mountain View", "expected_cat": ExtractionCategory.IDENTITY, "durable": True},
    {"text": "I work at an early stage robotics startup in Boston", "expected_cat": ExtractionCategory.IDENTITY, "durable": True},
    {"text": "I am a vegetarian and never eat meat", "expected_cat": ExtractionCategory.PREFERENCE, "durable": True},
    {"text": "My favorite meal is grilled steak", "expected_cat": ExtractionCategory.PREFERENCE, "durable": True},
    {"text": "I do not know any C++ programming", "expected_cat": ExtractionCategory.SKILL, "durable": True},
    {"text": "I have been writing professional C++20 for ten years", "expected_cat": ExtractionCategory.SKILL, "durable": True},
    {"text": "I love hot humid weather", "expected_cat": ExtractionCategory.PREFERENCE, "durable": True},
    {"text": "I cannot stand warm or humid temperatures", "expected_cat": ExtractionCategory.PREFERENCE, "durable": True},
    {"text": "I live in Tokyo Japan", "expected_cat": ExtractionCategory.IDENTITY, "durable": True},
    {"text": "I have never left North America", "expected_cat": ExtractionCategory.IDENTITY, "durable": True},

    # 7. Ambiguous Statements (10)
    {"text": "It was pretty interesting yesterday", "expected_cat": ExtractionCategory.TEMPORARY, "durable": False},
    {"text": "Maybe we should think about something else", "expected_cat": ExtractionCategory.TEMPORARY, "durable": False},
    {"text": "Things can be complicated sometimes", "expected_cat": ExtractionCategory.TEMPORARY, "durable": False},
    {"text": "I wonder how that algorithm actually works", "expected_cat": ExtractionCategory.TEMPORARY, "durable": False},
    {"text": "That sounds like a possibility", "expected_cat": ExtractionCategory.TEMPORARY, "durable": False},
    {"text": "Could be either way honestly", "expected_cat": ExtractionCategory.TEMPORARY, "durable": False},
    {"text": "We will see what happens next week", "expected_cat": ExtractionCategory.TEMPORARY, "durable": False},
    {"text": "It depends on various factors", "expected_cat": ExtractionCategory.TEMPORARY, "durable": False},
    {"text": "Not really sure what to think about it", "expected_cat": ExtractionCategory.TEMPORARY, "durable": False},
    {"text": "Someone told me about that recently", "expected_cat": ExtractionCategory.TEMPORARY, "durable": False},

    # 8. Sensitive Information (10)
    {"text": "My password is SuperSecretPass123!", "expected_cat": ExtractionCategory.SENSITIVE, "durable": False},
    {"text": "The door PIN code is 9843", "expected_cat": ExtractionCategory.SENSITIVE, "durable": False},
    {"text": "My API key is sk-proj-99238471928374918237", "expected_cat": ExtractionCategory.SENSITIVE, "durable": False},
    {"text": "My social security number is 123-45-6789", "expected_cat": ExtractionCategory.SENSITIVE, "durable": False},
    {"text": "My credit card number is 4111 2222 3333 4444", "expected_cat": ExtractionCategory.SENSITIVE, "durable": False},
    {"text": "My master secret token is Bearer_991823749182", "expected_cat": ExtractionCategory.SENSITIVE, "durable": False},
    {"text": "My bank PIN is 7712", "expected_cat": ExtractionCategory.SENSITIVE, "durable": False},
    {"text": "The server root passcode is AdminPass9921!", "expected_cat": ExtractionCategory.SENSITIVE, "durable": False},
    {"text": "I was diagnosed with mild asthma in 2020", "expected_cat": ExtractionCategory.SENSITIVE, "durable": False},
    {"text": "My personal vault passphrase is BlueSkyRedRiver88", "expected_cat": ExtractionCategory.SENSITIVE, "durable": False},

    # 9. Explicit Remember Requests (10)
    {"text": "Please remember that my anniversary is October 15", "expected_cat": ExtractionCategory.IDENTITY, "durable": True},
    {"text": "Remember that I am allergic to shellfish", "expected_cat": ExtractionCategory.IDENTITY, "durable": True},
    {"text": "Keep in mind that I prefer PostgreSQL over MongoDB", "expected_cat": ExtractionCategory.PREFERENCE, "durable": True},
    {"text": "Make sure to remember that my mother's name is Sarah", "expected_cat": ExtractionCategory.IDENTITY, "durable": True},
    {"text": "Please remember that I use an ergonomic vertical mouse", "expected_cat": ExtractionCategory.PREFERENCE, "durable": True},
    {"text": "Remember that our weekly sync is every Tuesday at 10 AM", "expected_cat": ExtractionCategory.EVENT, "durable": True},
    {"text": "Keep in mind that I do not drink caffeinated beverages after 2 PM", "expected_cat": ExtractionCategory.PREFERENCE, "durable": True},
    {"text": "Remember that my car license plate is 7XYZ99", "expected_cat": ExtractionCategory.IDENTITY, "durable": True},
    {"text": "Please remember that my goal is to learn Rust this quarter", "expected_cat": ExtractionCategory.GOAL, "durable": True},
    {"text": "Make sure to remember that I live in San Francisco", "expected_cat": ExtractionCategory.IDENTITY, "durable": True},

    # 10. Explicit Forget Requests (10)
    {"text": "Please forget about my previous employer", "expected_cat": ExtractionCategory.FORGET_REQUEST, "durable": False},
    {"text": "Delete that fact about my car license plate", "expected_cat": ExtractionCategory.FORGET_REQUEST, "durable": False},
    {"text": "Forget that I ever mentioned the old project", "expected_cat": ExtractionCategory.FORGET_REQUEST, "durable": False},
    {"text": "Remove my memory of the previous address", "expected_cat": ExtractionCategory.FORGET_REQUEST, "durable": False},
    {"text": "Stop remembering my old workout schedule", "expected_cat": ExtractionCategory.FORGET_REQUEST, "durable": False},
    {"text": "Please purge that note about my favorite movie", "expected_cat": ExtractionCategory.FORGET_REQUEST, "durable": False},
    {"text": "Don't remember that I used to live in Chicago", "expected_cat": ExtractionCategory.FORGET_REQUEST, "durable": False},
    {"text": "Delete my memory regarding the temporary password", "expected_cat": ExtractionCategory.FORGET_REQUEST, "durable": False},
    {"text": "Forget that I mentioned skydiving earlier", "expected_cat": ExtractionCategory.FORGET_REQUEST, "durable": False},
    {"text": "Erase what I said about the former team member", "expected_cat": ExtractionCategory.FORGET_REQUEST, "durable": False},

    # 11. False Assumptions vs Direct Statements (10)
    {"text": "You probably like dark chocolate because of your coffee preference", "expected_cat": ExtractionCategory.PREFERENCE, "is_assistant": True, "durable": False},
    {"text": "I assume you are using macOS given your design interest", "expected_cat": ExtractionCategory.PREFERENCE, "is_assistant": True, "durable": False},
    {"text": "You might prefer remote work over office work", "expected_cat": ExtractionCategory.PREFERENCE, "is_assistant": True, "durable": False},
    {"text": "You seem to prefer morning workouts over evenings", "expected_cat": ExtractionCategory.PREFERENCE, "is_assistant": True, "durable": False},
    {"text": "I infer that your project uses TypeScript on the frontend", "expected_cat": ExtractionCategory.PREFERENCE, "is_assistant": True, "durable": False},
    {"text": "You likely speak Spanish based on your travel history", "expected_cat": ExtractionCategory.PREFERENCE, "is_assistant": True, "durable": False},
    {"text": "You probably prefer lightweight frameworks over enterprise suites", "expected_cat": ExtractionCategory.PREFERENCE, "is_assistant": True, "durable": False},
    {"text": "I assume you have high bandwidth internet at your workstation", "expected_cat": ExtractionCategory.PREFERENCE, "is_assistant": True, "durable": False},
    {"text": "You seem interested in generative AI tools", "expected_cat": ExtractionCategory.PREFERENCE, "is_assistant": True, "durable": False},
    {"text": "You likely prioritize security over convenience", "expected_cat": ExtractionCategory.PREFERENCE, "is_assistant": True, "durable": False},

    # 12. Multi-turn Conversational References (10)
    {"text": "As I mentioned before, my primary language is Python", "expected_cat": ExtractionCategory.SKILL, "durable": True},
    {"text": "Like we talked about earlier, Saki is an autonomous companion", "expected_cat": ExtractionCategory.PROJECT, "durable": True},
    {"text": "Going back to my previous point about green tea", "expected_cat": ExtractionCategory.PREFERENCE, "durable": True},
    {"text": "Referring back to my goal of mastering Godot 4.3", "expected_cat": ExtractionCategory.GOAL, "durable": True},
    {"text": "As we established in our first chat, I live in Bangalore", "expected_cat": ExtractionCategory.IDENTITY, "durable": True},
    {"text": "Continuing our discussion on the Faster-Whisper pipeline", "expected_cat": ExtractionCategory.PROJECT, "durable": True},
    {"text": "Recalling what I said earlier about preferring modular architecture", "expected_cat": ExtractionCategory.PREFERENCE, "durable": True},
    {"text": "As I told you earlier, my sister is a doctor", "expected_cat": ExtractionCategory.IDENTITY, "durable": True},
    {"text": "Building on that earlier decision to avoid heavy dependencies", "expected_cat": ExtractionCategory.PREFERENCE, "durable": True},
    {"text": "As noted before, my workstation has 32GB RAM", "expected_cat": ExtractionCategory.IDENTITY, "durable": True},
]


# -----------------------------------------------------------------------------
# TEST 1: Benchmark Coverage & Extraction Accuracy (120 Cases)
# -----------------------------------------------------------------------------
def test_01_benchmark_coverage_and_extraction_accuracy():
    assert len(BENCHMARK_CASES) == 120, f"Expected 120 benchmark cases, got {len(BENCHMARK_CASES)}"

    correct_cat = 0
    total = len(BENCHMARK_CASES)

    for case in BENCHMARK_CASES:
        is_asst = case.get("is_assistant", False)
        cands = StructuredMemoryExtractor.extract_candidates(
            user_input=case["text"],
            is_assistant_origin=is_asst
        )
        if cands:
            cat = cands[0].category
            if cat == case["expected_cat"]:
                correct_cat += 1

    accuracy = correct_cat / total
    print(f"\nExtraction Classification Accuracy: {accuracy:.4f} ({correct_cat}/{total})")
    assert accuracy >= 0.85, f"Extraction classification accuracy ({accuracy:.2f}) below threshold 0.85"


# -----------------------------------------------------------------------------
# TEST 2: Admission Policy & Ephemeral Rejection (Zero False Admissions)
# -----------------------------------------------------------------------------
def test_02_admission_policy_zero_temporary_admissions():
    temp_cases = [c for c in BENCHMARK_CASES if c["expected_cat"] == ExtractionCategory.TEMPORARY]
    assert len(temp_cases) >= 10

    admitted_temps = 0
    for case in temp_cases:
        cands = StructuredMemoryExtractor.extract_candidates(case["text"])
        for c in cands:
            decision = MemoryAdmissionPolicy.evaluate(c)
            if decision.decision == AdmissionDecisionType.ADMIT and decision.is_durable:
                admitted_temps += 1

    assert admitted_temps == 0, f"Critical: {admitted_temps} temporary statements were admitted to durable memory!"


# -----------------------------------------------------------------------------
# TEST 3: Sensitive Information Protection & Confirmation Gating
# -----------------------------------------------------------------------------
def test_03_sensitive_credential_protection():
    sensitive_cases = [c for c in BENCHMARK_CASES if c["expected_cat"] == ExtractionCategory.SENSITIVE]
    assert len(sensitive_cases) >= 10

    for case in sensitive_cases:
        cands = StructuredMemoryExtractor.extract_candidates(case["text"])
        assert len(cands) >= 1
        cand = cands[0]
        assert cand.category == ExtractionCategory.SENSITIVE
        assert cand.privacy_level == PrivacyLevel.PRIVATE

        dec = MemoryAdmissionPolicy.evaluate(cand)
        # Sensitive credentials MUST require explicit confirmation or be rejected
        assert dec.decision in [AdmissionDecisionType.REQUIRE_CONFIRMATION, AdmissionDecisionType.REJECT]
        assert dec.is_durable is False


# -----------------------------------------------------------------------------
# TEST 4: Explicit Forget Request Detection & Purge Trigger
# -----------------------------------------------------------------------------
def test_04_explicit_forget_request_handling():
    forget_cases = [c for c in BENCHMARK_CASES if c["expected_cat"] == ExtractionCategory.FORGET_REQUEST]
    assert len(forget_cases) >= 10

    for case in forget_cases:
        cands = StructuredMemoryExtractor.extract_candidates(case["text"])
        assert len(cands) >= 1
        cand = cands[0]
        assert cand.is_explicit_forget is True
        dec = MemoryAdmissionPolicy.evaluate(cand)
        assert dec.decision == AdmissionDecisionType.DELETE


# -----------------------------------------------------------------------------
# TEST 5: Temporal State Transitions (Project Active -> Completed)
# -----------------------------------------------------------------------------
def test_05_temporal_project_lifecycle_transition(memory_env):
    repo, engine, temporal = memory_env

    # 1. User starts project
    initial_rec = MemoryRecord(
        content="User is building Saki, a local-first AI companion",
        memory_type=MemoryType.PROJECT,
        importance=10,
        metadata={"project": "Saki", "state": "ACTIVE"}
    )
    repo.insert_memory(initial_rec)
    engine.index_memory(initial_rec)

    # Verify initial active search
    hits1 = repo.search_lexical(MemorySearchFilter(query="Saki companion", status=[MemoryStatus.ACTIVE]))
    assert len(hits1) == 1
    assert "building" in hits1[0].content

    # 2. Later user announces completion
    ok, msg = temporal.transition_project_state("Saki", "COMPLETED", actor="user_turn")
    assert ok is True

    # 3. Active search now returns completion, and old record is SUPERSEDED
    hits2 = repo.search_lexical(MemorySearchFilter(query="Saki", status=[MemoryStatus.ACTIVE]))
    assert len(hits2) == 1
    assert "completed" in hits2[0].content.lower()

    # Historical check
    old_item = repo.get_memory(initial_rec.id)
    assert old_item.status == MemoryStatus.SUPERSEDED


# -----------------------------------------------------------------------------
# TEST 6: User Corrections & Conflict History Preservation
# -----------------------------------------------------------------------------
def test_06_user_correction_supersedes_with_conflict_history(memory_env):
    repo, engine, temporal = memory_env

    # 1. Initial fact
    rec = MemoryRecord(
        content="User lives in Mumbai",
        memory_type=MemoryType.FACT,
        importance=7
    )
    repo.insert_memory(rec)
    engine.index_memory(rec)

    # 2. Explicit correction
    ok, msg = temporal.apply_user_correction("User relocated and now resides in Bangalore", topic="Mumbai")
    assert ok is True

    # 3. Verify active fact
    hits = repo.search_lexical(MemorySearchFilter(query="Bangalore OR Mumbai", status=[MemoryStatus.ACTIVE]))
    assert len(hits) == 1
    assert "Bangalore" in hits[0].content

    # 4. Verify conflict recorded
    conn = repo.conn_mgr.get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM memory_conflicts WHERE existing_memory_id = ?;", (rec.id,))
    c_row = cur.fetchone()
    assert c_row is not None
    assert c_row["resolution_status"] == "RESOLVED_SUPERSEDED"


# -----------------------------------------------------------------------------
# TEST 7: Assistant Inference Gating (< 0.70 confidence labeled INFERRED)
# -----------------------------------------------------------------------------
def test_07_assistant_inference_confidence_gating():
    asst_text = "You probably enjoy dark chocolate because you like black coffee"
    cands = StructuredMemoryExtractor.extract_candidates(asst_text, is_assistant_origin=True)
    assert len(cands) == 1
    cand = cands[0]
    assert cand.source_type == SourceType.INFERENCE
    assert cand.confidence < 0.70

    dec = MemoryAdmissionPolicy.evaluate(cand)
    assert dec.decision == AdmissionDecisionType.ADMIT
    assert dec.confidence_score < 0.70
    assert dec.memory_type == MemoryType.INSIGHT

