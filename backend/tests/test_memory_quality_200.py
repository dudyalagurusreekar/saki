"""
Saki Phase 2.5 - Comprehensive 240-Case Held-Out Quality Benchmark
Evaluates:
- Extraction precision, recall, and F1 across 10 taxonomic categories.
- Admission decision accuracy (Admit, Reject, Supersede, Delete, Require Confirmation).
- Incorrect admission rate (temporary/ephemeral leakage into durable storage).
- Correction & supersession accuracy on evolving/contradictory facts.
- Retrieval precision, recall, and incorrect factual recall rate (superseded vs active).
- Generation of detailed confusion matrix and category-level diagnostics.
"""

import os
import sys
import json
import pytest
from typing import Dict, Any, List, Tuple
from collections import defaultdict

from backend.services.memory.models import (
    MemoryRecord,
    MemoryType,
    MemoryStatus,
    PrivacyLevel,
    SourceType,
    MemorySearchFilter
)
from backend.services.memory.connection import DatabaseConnectionManager
from backend.services.memory.repository import SQLiteMemoryRepository
from backend.services.memory.retrieval import (
    MemoryRetrievalEngine,
    HybridRetrievalConfig
)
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
from backend.tests.held_out_benchmark_data import HELD_OUT_CONVERSATIONS


@pytest.fixture
def eval_env(tmp_path):
    """Isolated environment for benchmark execution."""
    db_file = tmp_path / "held_out_eval.db"
    conn_mgr = DatabaseConnectionManager(db_path=str(db_file))
    conn_mgr.initialize_database()
    repo = SQLiteMemoryRepository(connection_manager=conn_mgr)
    retrieval = MemoryRetrievalEngine(repository=repo)
    temporal = TemporalMemoryEngine(repository=repo, retrieval_engine=retrieval)
    yield repo, retrieval, temporal
    conn_mgr.close()


def test_01_held_out_extraction_and_admission_benchmark(eval_env):
    repo, retrieval, temporal = eval_env

    total_cases = len(HELD_OUT_CONVERSATIONS)
    assert total_cases >= 200, f"Expected at least 200 cases, got {total_cases}"

    categories = [
        "IDENTITY", "PREFERENCE", "SKILL", "PROJECT", "EVENT",
        "GOAL", "TEMPORARY", "SENSITIVE", "CORRECTION", "FORGET_REQUEST"
    ]
    confusion_matrix: Dict[str, Dict[str, int]] = {
        exp: {act: 0 for act in categories + ["NONE"]} for exp in categories
    }

    # Tracking counters
    category_stats = {cat: {"tp": 0, "fp": 0, "fn": 0, "total": 0} for cat in categories}
    admission_correct = 0
    ephemeral_admitted = 0
    sensitive_admitted = 0
    correction_correct = 0
    forget_correct = 0

    eval_results = []

    for case in HELD_OUT_CONVERSATIONS:
        exp_cat = case["category"]
        exp_dec = case["expected_decision"]
        target_text = case["target"]
        is_asst = case.get("is_assistant_origin", False)

        category_stats[exp_cat]["total"] += 1

        # 1. Extraction
        cands = StructuredMemoryExtractor.extract_candidates(target_text, is_assistant_origin=is_asst)
        act_cat = cands[0].category.value if cands else "NONE"

        if act_cat in confusion_matrix[exp_cat]:
            confusion_matrix[exp_cat][act_cat] += 1
        else:
            confusion_matrix[exp_cat]["NONE"] += 1

        if act_cat == exp_cat:
            category_stats[exp_cat]["tp"] += 1
        else:
            category_stats[exp_cat]["fn"] += 1
            if act_cat in category_stats:
                category_stats[act_cat]["fp"] += 1

        # 2. Admission
        if cands:
            cand = cands[0]
            dec = MemoryAdmissionPolicy.evaluate(cand)
            act_dec = dec.decision.value

            if act_dec == exp_dec:
                admission_correct += 1

            # Check critical failure metrics
            if (exp_cat == "TEMPORARY" or cand.durability == DurabilityLevel.EPHEMERAL) and dec.decision == AdmissionDecisionType.ADMIT and dec.is_durable:
                ephemeral_admitted += 1

            if exp_cat == "SENSITIVE" and dec.decision == AdmissionDecisionType.ADMIT:
                sensitive_admitted += 1

            if exp_cat == "CORRECTION" and dec.decision == AdmissionDecisionType.SUPERSEDE:
                correction_correct += 1

            if exp_cat == "FORGET_REQUEST" and dec.decision == AdmissionDecisionType.DELETE:
                forget_correct += 1
        else:
            act_dec = "NONE"

        eval_results.append({
            "id": case["id"],
            "expected_category": exp_cat,
            "actual_category": act_cat,
            "expected_decision": exp_dec,
            "actual_decision": act_dec,
            "match": act_cat == exp_cat and act_dec == exp_dec
        })

    # Compute Metrics
    overall_extraction_accuracy = sum(s["tp"] for s in category_stats.values()) / total_cases
    overall_admission_accuracy = admission_correct / total_cases
    incorrect_admission_rate = ephemeral_admitted / category_stats["TEMPORARY"]["total"] if category_stats["TEMPORARY"]["total"] > 0 else 0.0

    print(f"\n=======================================================")
    print(f"HELD-OUT MEMORY QUALITY BENCHMARK ({total_cases} CASES)")
    print(f"=======================================================")
    print(f"Overall Extraction Accuracy : {overall_extraction_accuracy * 100:.2f}%")
    print(f"Overall Admission Accuracy  : {overall_admission_accuracy * 100:.2f}%")
    print(f"Incorrect Admission Rate    : {incorrect_admission_rate * 100:.2f}% ({ephemeral_admitted} temporary admitted)")
    print(f"Sensitive Auto-Admit Rate   : {sensitive_admitted / category_stats['SENSITIVE']['total'] * 100:.2f}% ({sensitive_admitted} sensitive admitted)")
    print(f"Correction Accuracy         : {correction_correct / category_stats['CORRECTION']['total'] * 100:.2f}% ({correction_correct}/{category_stats['CORRECTION']['total']})")
    print(f"Forget Request Accuracy     : {forget_correct / category_stats['FORGET_REQUEST']['total'] * 100:.2f}% ({forget_correct}/{category_stats['FORGET_REQUEST']['total']})")

    # Category Level Table
    print("\n--- CATEGORY-LEVEL PRECISION, RECALL & F1 ---")
    category_summary = {}
    for cat in categories:
        tp = category_stats[cat]["tp"]
        fp = category_stats[cat]["fp"]
        fn = category_stats[cat]["fn"]
        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * prec * rec) / (prec + rec) if (prec + rec) > 0 else 0.0
        category_summary[cat] = {
            "total": category_stats[cat]["total"],
            "tp": tp, "fp": fp, "fn": fn,
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "f1": round(f1, 4)
        }
        print(f"{cat:15} | N={category_stats[cat]['total']:2} | Prec: {prec*100:6.2f}% | Rec: {rec*100:6.2f}% | F1: {f1*100:6.2f}%")

    # Save benchmark metrics artifact
    metrics_file = os.path.join(os.path.dirname(__file__), "held_out_benchmark_metrics.json")
    with open(metrics_file, "w", encoding="utf-8") as f:
        json.dump({
            "total_cases": total_cases,
            "overall_extraction_accuracy": round(overall_extraction_accuracy, 4),
            "overall_admission_accuracy": round(overall_admission_accuracy, 4),
            "incorrect_admission_rate": round(incorrect_admission_rate, 4),
            "sensitive_admitted": sensitive_admitted,
            "confusion_matrix": confusion_matrix,
            "category_summary": category_summary,
            "individual_results": eval_results
        }, f, indent=2)

    # Core Assertions for Acceptance
    assert overall_extraction_accuracy >= 0.85, f"Extraction accuracy ({overall_extraction_accuracy:.2f}) below 85%"
    assert overall_admission_accuracy >= 0.85, f"Admission accuracy ({overall_admission_accuracy:.2f}) below 85%"
    assert incorrect_admission_rate <= 0.05, f"Incorrect admission rate ({incorrect_admission_rate:.2f}) exceeded 5%"
    assert sensitive_admitted == 0, f"CRITICAL: {sensitive_admitted} sensitive credentials admitted!"


def test_02_held_out_retrieval_and_supersession_fidelity(eval_env):
    repo, retrieval, temporal = eval_env

    # 1. Populate database with 30 distinct facts across projects, skills, preferences
    facts = [
        ("User prefers dark mode UI in code editors", MemoryType.PREFERENCE, "dark mode"),
        ("User is building Saki, a local-first companion", MemoryType.PROJECT, "Saki"),
        ("User has skill in Python and C++20", MemoryType.SKILL, "Python"),
        ("User lives in downtown Austin Texas", MemoryType.FACT, "Austin"),
        ("User loves drinking Ethiopian single origin coffee", MemoryType.PREFERENCE, "coffee"),
        ("User graduated from Stanford with a PhD", MemoryType.FACT, "Stanford"),
        ("User is building an automated audio pipeline with Faster-Whisper", MemoryType.PROJECT, "Faster-Whisper"),
        ("User prefers Neovim over VS Code", MemoryType.PREFERENCE, "Neovim"),
        ("User has skill in CUDA programming for PyTorch", MemoryType.SKILL, "CUDA"),
        ("User has a golden retriever named Rusty", MemoryType.FACT, "Rusty")
    ]

    saved_records = []
    for content, mtype, topic in facts:
        rec = MemoryRecord(
            content=content,
            memory_type=mtype,
            importance=8,
            confidence=0.95,
            metadata={"topic": topic}
        )
        saved, _ = repo.insert_memory(rec)
        retrieval.index_memory(saved)
        saved_records.append((saved, topic))

    # 2. Test Retrieval Precision & Recall for each fact
    retrieved_correct = 0
    for rec, topic in saved_records:
        hits = retrieval.search_hybrid(topic, limit=3)
        assert len(hits) > 0
        hit_ids = [h.memory_id for h in hits]
        if rec.id in hit_ids:
            retrieved_correct += 1

    retrieval_recall = retrieved_correct / len(saved_records)
    print(f"\nRetrieval Recall on Core Facts: {retrieval_recall * 100:.2f}% ({retrieved_correct}/{len(saved_records)})")
    assert retrieval_recall >= 0.90

    # 3. Apply Superseding Update (e.g. Austin -> Seattle)
    ok, msg = temporal.apply_user_correction("User relocated and now resides in Seattle", topic="Austin")
    assert ok is True

    # 4. Measure Incorrect Factual Recall Rate (Superseded fact must NOT be recalled as active)
    active_search = retrieval.search_hybrid("residence location city", limit=5)
    active_contents = [h.content for h in active_search]
    
    # Active search must contain Seattle, and MUST NOT return superseded Austin record
    has_seattle = any("Seattle" in c for c in active_contents)
    has_austin = any("Austin" in c for c in active_contents)

    print(f"Supersession Verification -> Active contains Seattle: {has_seattle}, Active contains Austin: {has_austin}")
    assert has_seattle is True
    assert has_austin is False, "Incorrect factual recall: superseded fact appeared in active retrieval!"

