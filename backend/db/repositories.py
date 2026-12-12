"""Data access for SQLite tables. Every statement is parameterised (Roadmap Step 2.5)."""

from __future__ import annotations

from contextlib import closing
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from backend.db.sqlite import connect


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


@dataclass(frozen=True)
class TelemetryEvent:
    """One anonymous dashboard event; by construction it has no field for identity or media."""

    kiosk_point: str
    decision_type: str
    top1_confidence: float
    margin: float
    slr_ms: float
    mediapipe_ms: float | None = None
    user_selected_rank: int | None = None
    category: str | None = None
    department: str | None = None
    rag_ms: float | None = None
    orchestrator_ms: float | None = None
    llm_ms: float | None = None
    timestamp: str = field(default_factory=_now)


_COLUMNS = tuple(TelemetryEvent.__dataclass_fields__)
_INSERT = (
    f"INSERT INTO telemetry_events ({', '.join(_COLUMNS)}) "  # noqa: S608 — fixed column names
    f"VALUES ({', '.join(':' + c for c in _COLUMNS)})"
)


def insert_telemetry(database: Path, event: TelemetryEvent) -> int:
    with closing(connect(database)) as connection, connection:
        cursor = connection.execute(_INSERT, asdict(event))
        return int(cursor.lastrowid or 0)
