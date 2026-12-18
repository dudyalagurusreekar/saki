"""
Saki Phase 2.1 - SQLite Database Schema & DDL Specifications
Contains initialization scripts, table definitions, foreign keys,
indexes, and automatic FTS5 synchronization triggers.
"""

SCHEMA_VERSION = 2

CREATE_SCHEMA_MIGRATIONS_TABLE = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    description TEXT NOT NULL,
    applied_at REAL NOT NULL
);
"""

CREATE_MEMORIES_TABLE = """
CREATE TABLE IF NOT EXISTS memories (
    id TEXT PRIMARY KEY,
    memory_type TEXT NOT NULL,
    content TEXT NOT NULL,
    canonical_hash TEXT NOT NULL,
    importance INTEGER NOT NULL DEFAULT 5,
    confidence REAL NOT NULL DEFAULT 0.8,
    frequency INTEGER NOT NULL DEFAULT 1,
    created_at REAL NOT NULL,
    last_seen REAL NOT NULL,
    status TEXT NOT NULL DEFAULT 'ACTIVE',
    privacy_level TEXT NOT NULL DEFAULT 'PRIVATE',
    source_type TEXT NOT NULL DEFAULT 'CONVERSATION',
    source_id TEXT,
    metadata_json TEXT NOT NULL DEFAULT '{}'
);

CREATE INDEX IF NOT EXISTS idx_memories_type ON memories(memory_type);
CREATE INDEX IF NOT EXISTS idx_memories_status ON memories(status);
CREATE INDEX IF NOT EXISTS idx_memories_hash ON memories(canonical_hash);
CREATE INDEX IF NOT EXISTS idx_memories_privacy ON memories(privacy_level);
CREATE INDEX IF NOT EXISTS idx_memories_last_seen ON memories(last_seen);
"""

CREATE_MEMORIES_FTS_TABLE = """
CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(
    memory_id UNINDEXED,
    content,
    tokenize = 'unicode61 remove_diacritics 2'
);
"""

# Automatic Triggers to keep FTS5 synchronized with the relational memories table
CREATE_FTS_TRIGGERS = """
-- Insert trigger: sync new memory into FTS
CREATE TRIGGER IF NOT EXISTS trg_memories_ai AFTER INSERT ON memories
BEGIN
    INSERT INTO memories_fts(rowid, memory_id, content)
    VALUES (new.rowid, new.id, new.content);
END;

-- Update trigger: sync modified content into FTS
CREATE TRIGGER IF NOT EXISTS trg_memories_au AFTER UPDATE OF content ON memories
BEGIN
    DELETE FROM memories_fts WHERE memory_id = old.id;
    INSERT INTO memories_fts(rowid, memory_id, content)
    VALUES (new.rowid, new.id, new.content);
END;

-- Delete trigger: sync deleted memory from FTS
CREATE TRIGGER IF NOT EXISTS trg_memories_ad AFTER DELETE ON memories
BEGIN
    DELETE FROM memories_fts WHERE memory_id = old.id;
END;
"""

CREATE_MEMORY_EMBEDDINGS_TABLE = """
CREATE TABLE IF NOT EXISTS memory_embeddings (
    memory_id TEXT PRIMARY KEY,
    embedding BLOB NOT NULL,
    dimensions INTEGER NOT NULL,
    model_name TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'VALID',
    created_at REAL NOT NULL,
    FOREIGN KEY(memory_id) REFERENCES memories(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_embeddings_model ON memory_embeddings(model_name);
CREATE INDEX IF NOT EXISTS idx_embeddings_status ON memory_embeddings(status);
"""

CREATE_CONVERSATION_SUMMARIES_TABLE = """
CREATE TABLE IF NOT EXISTS conversation_summaries (
    id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL,
    start_turn_id TEXT NOT NULL,
    end_turn_id TEXT NOT NULL,
    summary_text TEXT NOT NULL,
    key_topics_json TEXT NOT NULL DEFAULT '[]',
    created_at REAL NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_summaries_conv ON conversation_summaries(conversation_id);
"""

CREATE_MEMORY_CONFLICTS_TABLE = """
CREATE TABLE IF NOT EXISTS memory_conflicts (
    id TEXT PRIMARY KEY,
    existing_memory_id TEXT NOT NULL,
    conflicting_content TEXT NOT NULL,
    new_source_type TEXT NOT NULL DEFAULT 'CONVERSATION',
    new_source_id TEXT,
    detected_at REAL NOT NULL,
    resolution_status TEXT NOT NULL DEFAULT 'PENDING',
    resolution_notes TEXT,
    FOREIGN KEY(existing_memory_id) REFERENCES memories(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_conflicts_mem ON memory_conflicts(existing_memory_id);
CREATE INDEX IF NOT EXISTS idx_conflicts_status ON memory_conflicts(resolution_status);
"""

CREATE_MEMORY_AUDIT_LOG_TABLE = """
CREATE TABLE IF NOT EXISTS memory_audit_log (
    id TEXT PRIMARY KEY,
    memory_id TEXT NOT NULL,
    action TEXT NOT NULL,
    actor TEXT NOT NULL DEFAULT 'system',
    details_json TEXT NOT NULL DEFAULT '{}',
    timestamp REAL NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_audit_mem ON memory_audit_log(memory_id);
CREATE INDEX IF NOT EXISTS idx_audit_action ON memory_audit_log(action);
CREATE INDEX IF NOT EXISTS idx_audit_time ON memory_audit_log(timestamp);
"""

ALL_TABLE_DDL = [
    CREATE_SCHEMA_MIGRATIONS_TABLE,
    CREATE_MEMORIES_TABLE,
    CREATE_MEMORIES_FTS_TABLE,
    CREATE_FTS_TRIGGERS,
    CREATE_MEMORY_EMBEDDINGS_TABLE,
    CREATE_CONVERSATION_SUMMARIES_TABLE,
    CREATE_MEMORY_CONFLICTS_TABLE,
    CREATE_MEMORY_AUDIT_LOG_TABLE,
]

# Incremental versioned migrations dictionary: {target_version: (description, [statements])}
INCREMENTAL_MIGRATIONS = {
    2: (
        "Phase 2.2: Add embedding status and vector index",
        [
            "ALTER TABLE memory_embeddings ADD COLUMN status TEXT NOT NULL DEFAULT 'VALID';",
            "CREATE INDEX IF NOT EXISTS idx_embeddings_status ON memory_embeddings(status);"
        ]
    )
}

