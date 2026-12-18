"""
Saki Phase 2.6 - Rollback Verification and Resilience Test Suite
Verifies:
1. Instant single-toggle configuration rollback to JSON.
2. Graceful fallback on simulated SQLite database corruption/lock.
3. Complete functionality of legacy memory service and load_memory.
4. Behavioral and voice system stability across backend toggles.
5. Strict byte-for-byte SHA-256 immutability of data/memory.json.
"""

import os
import hashlib
import sqlite3
import pytest

from backend.core.config import settings
from backend.services.memory.connection import DatabaseConnectionManager
from backend.services.memory.repository import SQLiteMemoryRepository
from backend.services.memory.retrieval import MemoryRetrievalEngine
from backend.services.memory.canary_service import CanaryMemoryManager
from backend.services.memory_service import load_memory, build_smart_memory_context
from backend.services.behavior_planner import behavior_planner
from backend.services.tts_service import tts_service, TTSLifecycleState

ORIGINAL_MEMORY_JSON_SHA256 = "ae8220a32785de3200090aad33f3f94fed15a3e65cad1b498d415f6bdc908799"


def test_01_single_toggle_instant_config_rollback(tmp_path):
    """Verifies that changing SAKI_MEMORY_BACKEND immediately reverts all queries to JSON."""
    db_file = tmp_path / "rollback_test.db"
    mgr = DatabaseConnectionManager(db_path=str(db_file))
    mgr.initialize_database()
    canary_mgr = CanaryMemoryManager(connection_manager=mgr)
    dummy_mem = load_memory()

    # Step 1: In canary mode, canary session queries SQLite
    settings.SAKI_MEMORY_BACKEND = "canary"
    assert canary_mgr.should_use_sqlite("canary_session_abc") is True
    _, info1 = canary_mgr.retrieve_context(dummy_mem, "Saki companion", conversation_id="canary_session_abc")
    assert info1["backend_used"] == "sqlite"

    # Step 2: Instant Rollback - change config toggle to 'json'
    settings.SAKI_MEMORY_BACKEND = "json"
    assert canary_mgr.should_use_sqlite("canary_session_abc") is False
    _, info2 = canary_mgr.retrieve_context(dummy_mem, "Saki companion", conversation_id="canary_session_abc")
    assert info2["backend_used"] == "json"
    assert info2["fallback_triggered"] is False

    mgr.close()


def test_02_simulated_db_corruption_graceful_failover(tmp_path):
    """Verifies that unreadable or corrupted SQLite database triggers clean JSON fallback."""
    db_file = tmp_path / "corrupt_test.db"
    mgr = DatabaseConnectionManager(db_path=str(db_file))
    mgr.initialize_database()

    class CorruptRetrievalEngine:
        def search_hybrid(self, *args, **kwargs):
            raise sqlite3.DatabaseError("database disk image is malformed")

    canary_mgr = CanaryMemoryManager(
        connection_manager=mgr,
        retrieval_engine=CorruptRetrievalEngine()
    )
    dummy_mem = load_memory()
    settings.SAKI_MEMORY_BACKEND = "canary"

    ctx, info = canary_mgr.retrieve_context(
        memory=dummy_mem,
        query="Saki memory status",
        conversation_id="canary_session_corrupt",
        is_canary_flag=True
    )

    assert info["backend_used"] == "json_fallback"
    assert info["fallback_triggered"] is True
    assert "malformed" in str(info["fallback_reason"]).lower() or "databaseerror" in str(info["fallback_reason"]).lower()
    assert canary_mgr.telemetry.fallback_count == 1
    assert canary_mgr.telemetry.sqlite_errors == 1
    mgr.close()
    settings.SAKI_MEMORY_BACKEND = "json"


def test_03_legacy_memory_uninterrupted():
    """Verifies that load_memory and legacy context building remain fully operational."""
    mem = load_memory()
    assert isinstance(mem, dict)
    assert "memories" in mem
    assert "conversation_history" in mem
    assert "user_model" in mem

    ctx = build_smart_memory_context(mem, query="Saki companion", limit=4)
    assert isinstance(ctx, str)


def test_04_behavior_and_tts_pipeline_stability():
    """Verifies that behavior planning and TTS lifecycle are operational during memory backend routing."""
    # 1. Behavior Planner verification
    cmd = behavior_planner.plan_behavior(
        query="Hello Saki, let's build something great!",
        emotion="friendly",
        is_greeting=True
    )
    assert cmd is not None
    assert hasattr(cmd, "gesture")
    assert hasattr(cmd, "expression")

    # 2. TTS service lifecycle verification
    assert hasattr(tts_service, "enabled")
    assert tts_service.current_lifecycle_state in [
        TTSLifecycleState.TTS_IDLE,
        TTSLifecycleState.TTS_INITIALIZING,
        TTSLifecycleState.TTS_GENERATING,
        TTSLifecycleState.TTS_PLAYING,
        TTSLifecycleState.TTS_COMPLETE
    ]


def test_05_source_json_byte_for_byte_sha256():
    """Verifies that data/memory.json has preserved exact byte-for-byte baseline integrity."""
    memory_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data", "memory.json")
    assert os.path.exists(memory_path), f"Memory file does not exist at {memory_path}"

    with open(memory_path, "rb") as f:
        actual_hash = hashlib.sha256(f.read()).hexdigest()

    assert actual_hash == ORIGINAL_MEMORY_JSON_SHA256, (
        f"CRITICAL: data/memory.json SHA-256 mismatch!\nExpected: {ORIGINAL_MEMORY_JSON_SHA256}\nActual:   {actual_hash}"
    )
