import sqlite3
from pathlib import Path
from contextlib import contextmanager
from .config import settings


def connect() -> sqlite3.Connection:
    path = Path(settings.database_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=15, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 15000")
    return conn


@contextmanager
def database():
    conn = connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with database() as db:
        db.execute("PRAGMA journal_mode = WAL")
        db.executescript("""
        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            occurred_at TEXT NOT NULL,
            received_at TEXT NOT NULL,
            service TEXT NOT NULL,
            environment TEXT NOT NULL,
            level TEXT NOT NULL,
            message TEXT NOT NULL,
            trace_id TEXT,
            duration_ms REAL,
            status_code INTEGER,
            method TEXT,
            path TEXT,
            metadata TEXT NOT NULL DEFAULT '{}'
        );
        CREATE INDEX IF NOT EXISTS idx_events_occurred ON events(occurred_at DESC, id DESC);
        CREATE INDEX IF NOT EXISTS idx_events_service ON events(service, occurred_at DESC);
        CREATE INDEX IF NOT EXISTS idx_events_level ON events(level, occurred_at DESC);
        CREATE TABLE IF NOT EXISTS alert_rules (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            metric TEXT NOT NULL,
            operator TEXT NOT NULL DEFAULT 'gt',
            threshold REAL NOT NULL,
            window_minutes INTEGER NOT NULL DEFAULT 5,
            severity TEXT NOT NULL DEFAULT 'warning',
            enabled INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS alert_incidents (
            id TEXT PRIMARY KEY,
            rule_id TEXT NOT NULL,
            rule_name TEXT NOT NULL,
            severity TEXT NOT NULL,
            metric TEXT NOT NULL,
            observed_value REAL NOT NULL,
            threshold REAL NOT NULL,
            status TEXT NOT NULL DEFAULT 'firing',
            started_at TEXT NOT NULL,
            resolved_at TEXT,
            FOREIGN KEY(rule_id) REFERENCES alert_rules(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_incidents_status ON alert_incidents(status, started_at DESC);
        """)
