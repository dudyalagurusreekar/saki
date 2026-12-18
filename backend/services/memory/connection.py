"""
Saki Phase 2.1 - SQLite Connection Management, WAL Mode & Transactions
Provides thread-safe connection pooling, automatic WAL mode configuration,
foreign key enforcement, transaction wrappers, and schema migrations.
"""

import os
import sqlite3
import threading
import time
from contextlib import contextmanager
from typing import Generator, Optional

from backend.services.memory.schema import (
    SCHEMA_VERSION,
    ALL_TABLE_DDL,
    INCREMENTAL_MIGRATIONS
)

DEFAULT_DB_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))),
    "data",
    "saki_memory.db"
)


class DatabaseConnectionManager:
    """
    Thread-safe connection manager for Saki's SQLite persistent memory store.
    Guarantees WAL mode, foreign keys, and isolated connections across threads.
    """

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path or DEFAULT_DB_PATH
        self._local = threading.local()
        self._init_lock = threading.Lock()
        self._initialized = False

    def _create_connection(self) -> sqlite3.Connection:
        """Instantiates and configures a high-performance SQLite connection."""
        os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
        conn = sqlite3.connect(
            self.db_path,
            timeout=10.0,
            check_same_thread=False
        )
        conn.row_factory = sqlite3.Row

        # Production SQLite Pragmas for Speed & Safety
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA synchronous = NORMAL;")
        conn.execute("PRAGMA busy_timeout = 5000;")
        return conn

    def get_connection(self) -> sqlite3.Connection:
        """Retrieves or creates a thread-isolated SQLite connection."""
        if not hasattr(self._local, "connection") or self._local.connection is None:
            self._local.connection = self._create_connection()
        return self._local.connection

    def close_connection(self) -> None:
        """Closes the calling thread's active connection if open."""
        if hasattr(self._local, "connection") and self._local.connection is not None:
            try:
                self._local.connection.close()
            except Exception:
                pass
            self._local.connection = None

    def close(self) -> None:
        """Alias for close_connection to support standard resource lifecycle."""
        self.close_connection()

    @contextmanager
    def transaction(self, conn: Optional[sqlite3.Connection] = None) -> Generator[sqlite3.Connection, None, None]:
        """
        Atomic transaction context manager.
        Automatically commits on successful block completion or rolls back on exception.
        """
        target_conn = conn or self.get_connection()
        # Explicit transaction start
        target_conn.execute("BEGIN;")
        try:
            yield target_conn
            target_conn.commit()
        except Exception:
            target_conn.rollback()
            raise

    def initialize_database(self) -> None:
        """
        Initializes database schema, executes DDL statements,
        and verifies schema versioning in an atomic lock.
        """
        with self._init_lock:
            conn = self.get_connection()
            with conn:
                # 1. Check migrations table
                cur = conn.cursor()
                cur.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='schema_migrations';"
                )
                has_migrations = cur.fetchone() is not None

                current_ver = 0
                if has_migrations:
                    cur.execute("SELECT MAX(version) FROM schema_migrations;")
                    row = cur.fetchone()
                    current_ver = row[0] if (row and row[0] is not None) else 0

                # 2. Apply initial DDL or incremental migrations
                if current_ver == 0:
                    for ddl in ALL_TABLE_DDL:
                        conn.executescript(ddl)

                    conn.execute(
                        "INSERT OR REPLACE INTO schema_migrations (version, description, applied_at) VALUES (?, ?, ?);",
                        (SCHEMA_VERSION, f"Initial Schema (v{SCHEMA_VERSION})", time.time())
                    )
                elif current_ver < SCHEMA_VERSION:
                    for ver in range(current_ver + 1, SCHEMA_VERSION + 1):
                        if ver in INCREMENTAL_MIGRATIONS:
                            desc, stmts = INCREMENTAL_MIGRATIONS[ver]
                            for stmt in stmts:
                                try:
                                    conn.execute(stmt)
                                except sqlite3.OperationalError as ex:
                                    # Handle idempotent alter if column already exists
                                    if "duplicate column name" not in str(ex).lower():
                                        raise
                            conn.execute(
                                "INSERT INTO schema_migrations (version, description, applied_at) VALUES (?, ?, ?);",
                                (ver, desc, time.time())
                            )
            self._initialized = True

    def get_schema_version(self) -> int:
        """Returns the current applied schema version."""
        conn = self.get_connection()
        cur = conn.cursor()
        try:
            cur.execute("SELECT MAX(version) FROM schema_migrations;")
            row = cur.fetchone()
            return row[0] if (row and row[0] is not None) else 0
        except sqlite3.OperationalError:
            return 0


# Global singleton connection manager
db_manager = DatabaseConnectionManager()
