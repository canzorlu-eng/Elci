"""Tests for the SQLite bootstrap and telemetry repository (Roadmap Step 2.5, DATA_MODEL §3)."""

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from backend.db.repositories import TelemetryEvent, insert_telemetry
from backend.db.sqlite import connect, init_db

TABLES = {"service_requests", "telemetry_events", "draft_events", "eval_snapshots"}


def _event(**overrides: object) -> TelemetryEvent:
    fields: dict[str, object] = {
        "kiosk_point": "beyaz_masa_pilot_1",
        "decision_type": "ambiguous_top3",
        "top1_confidence": 0.35,
        "margin": 0.05,
        "slr_ms": 24.3,
        "mediapipe_ms": 120.0,
    }
    return TelemetryEvent(**{**fields, **overrides})  # type: ignore[arg-type]


def test_init_creates_every_table_and_is_idempotent(tmp_path: Path) -> None:
    database = tmp_path / "nested" / "elci.db"

    init_db(database)
    init_db(database)

    with closing(connect(database)) as conn:
        names = {
            row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
    assert names >= TABLES


def test_telemetry_row_is_written(tmp_path: Path) -> None:
    database = tmp_path / "elci.db"
    init_db(database)

    row_id = insert_telemetry(database, _event())

    with closing(connect(database)) as conn:
        row = conn.execute("SELECT * FROM telemetry_events WHERE id = ?", (row_id,)).fetchone()
    assert row["decision_type"] == "ambiguous_top3"
    assert row["top1_confidence"] == pytest.approx(0.35)
    assert row["margin"] == pytest.approx(0.05)
    assert row["slr_ms"] == pytest.approx(24.3)
    assert row["timestamp"].endswith("+00:00")


def test_telemetry_has_no_identity_columns(tmp_path: Path) -> None:
    database = tmp_path / "elci.db"
    init_db(database)

    with closing(connect(database)) as conn:
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(telemetry_events)")}
    assert not columns & {"session_id", "citizen", "name", "address", "video", "landmarks"}


def test_unknown_decision_type_is_refused_by_the_schema(tmp_path: Path) -> None:
    database = tmp_path / "elci.db"
    init_db(database)

    with pytest.raises(sqlite3.IntegrityError):
        insert_telemetry(database, _event(decision_type="guessed"))
