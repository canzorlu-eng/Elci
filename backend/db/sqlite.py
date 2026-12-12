"""SQLite bootstrap (Roadmap Step 2.5, DATA_MODEL §3). Created at startup; offline, one file."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

BUSY_TIMEOUT_S = 5.0

SCHEMA = """
CREATE TABLE IF NOT EXISTS service_requests (
    id                TEXT PRIMARY KEY,
    created_at        TEXT NOT NULL,
    status            TEXT NOT NULL
                      CHECK (status IN ('DRAFT', 'CITIZEN_CONFIRMED', 'APPROVED', 'REJECTED')),
    source_glosses    TEXT NOT NULL,
    turkish_summary   TEXT NOT NULL,
    intent            TEXT NOT NULL,
    category          TEXT NOT NULL,
    department        TEXT NOT NULL,
    urgency           TEXT NOT NULL CHECK (urgency IN ('low', 'medium', 'high', 'critical')),
    location          TEXT,
    duration          TEXT,
    rag_references    TEXT,
    citizen_confirmed INTEGER NOT NULL DEFAULT 0 CHECK (citizen_confirmed IN (0, 1)),
    staff_approved    INTEGER NOT NULL DEFAULT 0 CHECK (staff_approved IN (0, 1)),
    staff_edited      INTEGER NOT NULL DEFAULT 0 CHECK (staff_edited IN (0, 1))
);

CREATE TABLE IF NOT EXISTS telemetry_events (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp          TEXT NOT NULL,
    kiosk_point        TEXT NOT NULL,
    decision_type      TEXT NOT NULL
                       CHECK (decision_type IN ('confident_auto', 'ambiguous_top3', 'rejected')),
    top1_confidence    REAL NOT NULL,
    margin             REAL NOT NULL,
    user_selected_rank INTEGER CHECK (user_selected_rank IN (1, 2, 3)),
    category           TEXT,
    department         TEXT,
    mediapipe_ms       REAL,
    slr_ms             REAL NOT NULL,
    rag_ms             REAL,
    orchestrator_ms    REAL,
    llm_ms             REAL
);

CREATE TABLE IF NOT EXISTS draft_events (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp       TEXT NOT NULL,
    orchestrator_ms REAL NOT NULL,
    rag_ms          REAL,
    llm_ms          REAL
);

CREATE TABLE IF NOT EXISTS eval_snapshots (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    model_name   TEXT NOT NULL,
    created_at   TEXT NOT NULL,
    metrics_json TEXT NOT NULL
);
"""


def connect(path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(path, timeout=BUSY_TIMEOUT_S)
    connection.row_factory = sqlite3.Row
    return connection


def init_db(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(connect(path)) as connection:
        connection.execute("PRAGMA journal_mode=WAL")
        connection.executescript(SCHEMA)
        connection.commit()
