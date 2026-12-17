from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from contextlib import contextmanager

from .config import DB_PATH
from .mariadb import mariadb_connection

DB_BACKEND = os.getenv("ASSISTANT_DB_BACKEND", "sqlite").strip().lower()
if DB_BACKEND not in {"sqlite", "mariadb"}:
    raise RuntimeError("ASSISTANT_DB_BACKEND must be sqlite or mariadb")


def backend_name() -> str:
    return DB_BACKEND


def is_mariadb() -> bool:
    return DB_BACKEND == "mariadb"


@contextmanager
def connect(path: str | Path | None = None):
    # Explicit paths are reserved for isolated SQLite tests and maintenance.
    if path is None and is_mariadb():
        with mariadb_connection() as conn:
            yield conn
        return

    target = Path(path or DB_PATH)
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(target, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=15000")
    conn.execute("PRAGMA journal_mode=WAL")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def migrate(conn) -> None:
    if is_mariadb() and conn.__class__.__name__ == "MariaDBConnection":
        required = {
            "schema_migrations", "assistant_conversations", "assistant_messages",
            "personal_memory", "personal_memory_audit", "personal_memory_meta",
            "tool_registry", "permission_grants", "approval_requests", "audit_events",
            "bridge_sessions", "bridge_messages", "messages", "memory", "facts",
            "tasks", "goals", "chunks", "embeddings", "preferences", "settings",
            "logs", "training_examples",
        }
        cur = conn.execute(
            "SELECT TABLE_NAME FROM information_schema.tables "
            "WHERE table_schema=DATABASE()"
        )
        present = {row["TABLE_NAME"] for row in cur.fetchall()}
        missing = sorted(required - present)
        if missing:
            raise RuntimeError("MariaDB schema is incomplete: " + ", ".join(missing))
        conn.execute("INSERT IGNORE INTO schema_migrations(version) VALUES(?)", (2,))
        conn.commit()
        return

    conn.executescript("""
    CREATE TABLE IF NOT EXISTS schema_migrations(version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS assistant_conversations(
      id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL DEFAULT 'محادثة جديدة',
      created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
      status TEXT NOT NULL DEFAULT 'active');
    CREATE TABLE IF NOT EXISTS assistant_messages(
      id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id INTEGER NOT NULL REFERENCES assistant_conversations(id),
      sender TEXT NOT NULL CHECK(sender IN ('user','qwen','chatgpt','tool','system')),
      content TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
      correlation_id TEXT, metadata_json TEXT NOT NULL DEFAULT '{}');
    CREATE INDEX IF NOT EXISTS idx_assistant_messages_conversation ON assistant_messages(conversation_id,id);
    CREATE TABLE IF NOT EXISTS personal_memory(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      kind TEXT NOT NULL CHECK(kind IN ('profile','preference','project','episode','skill','environment','tool_note')),
      key TEXT NOT NULL, value_json TEXT NOT NULL,
      source TEXT NOT NULL CHECK(source IN ('user_explicit','user_confirmed','observed','imported')),
      confidence REAL NOT NULL DEFAULT 0.8 CHECK(confidence BETWEEN 0 AND 1),
      sensitivity TEXT NOT NULL DEFAULT 'normal' CHECK(sensitivity IN ('normal','sensitive','secret')),
      created_at TEXT NOT NULL, updated_at TEXT NOT NULL, last_confirmed_at TEXT, valid_until TEXT,
      status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active','superseded','archived','disputed')),
      user_confirmed INTEGER NOT NULL DEFAULT 0 CHECK(user_confirmed IN (0,1)),
      source_ref TEXT NOT NULL DEFAULT '', metadata_json TEXT NOT NULL DEFAULT '{}',
      UNIQUE(kind,key,source_ref));
    CREATE INDEX IF NOT EXISTS idx_personal_memory_lookup ON personal_memory(kind,status,key);
    CREATE INDEX IF NOT EXISTS idx_personal_memory_validity ON personal_memory(valid_until,status);
    CREATE TABLE IF NOT EXISTS personal_memory_audit(
      id INTEGER PRIMARY KEY AUTOINCREMENT, memory_id INTEGER, action TEXT NOT NULL,
      occurred_at TEXT NOT NULL, details_json TEXT NOT NULL DEFAULT '{}');
    CREATE TABLE IF NOT EXISTS personal_memory_meta(`key` TEXT PRIMARY KEY,value TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS tool_registry(
      id TEXT PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1,
      availability_state TEXT NOT NULL DEFAULT 'unknown', authentication_state TEXT NOT NULL DEFAULT 'unknown',
      capabilities_json TEXT NOT NULL DEFAULT '[]', last_checked_at TEXT, details_json TEXT NOT NULL DEFAULT '{}');
    CREATE TABLE IF NOT EXISTS permission_grants(
      id INTEGER PRIMARY KEY AUTOINCREMENT, capability TEXT NOT NULL, target TEXT NOT NULL,
      granted_at TEXT NOT NULL, expires_at TEXT, revoked_at TEXT, grant_source TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS approval_requests(
      id TEXT PRIMARY KEY, action TEXT NOT NULL, target TEXT NOT NULL, details_json TEXT NOT NULL,
      status TEXT NOT NULL DEFAULT 'pending', created_at TEXT NOT NULL, expires_at TEXT NOT NULL,
      decided_at TEXT, idempotency_key TEXT UNIQUE);
    CREATE TABLE IF NOT EXISTS audit_events(
      id INTEGER PRIMARY KEY AUTOINCREMENT, event_type TEXT NOT NULL, actor TEXT NOT NULL,
      target TEXT, outcome TEXT NOT NULL, details_json TEXT NOT NULL DEFAULT '{}',
      created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS bridge_sessions(
      id TEXT PRIMARY KEY, title TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'active',
      max_rounds INTEGER NOT NULL DEFAULT 3, rounds_used INTEGER NOT NULL DEFAULT 0,
      created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS bridge_messages(
      id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES bridge_sessions(id),
      sender TEXT NOT NULL, recipient TEXT NOT NULL, content TEXT NOT NULL,
      round_number INTEGER NOT NULL, correlation_id TEXT NOT NULL,
      idempotency_key TEXT NOT NULL UNIQUE, status TEXT NOT NULL, created_at TEXT NOT NULL);
    """)
    conn.execute("INSERT OR IGNORE INTO schema_migrations(version) VALUES(1)")
    conn.commit()


def ensure_conversation(conn) -> int:
    row = conn.execute(
        "SELECT id FROM assistant_conversations WHERE status='active' ORDER BY id DESC LIMIT 1"
    ).fetchone()
    if row:
        return int(row["id"])
    cur = conn.execute("INSERT INTO assistant_conversations(title) VALUES('محادثة جديدة')")
    conn.commit()
    return int(cur.lastrowid)
