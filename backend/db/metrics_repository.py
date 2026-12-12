"""Dashboard reads and evaluation snapshots (Roadmap Steps 5.1–5.2, DATA_MODEL §3).

Every query returns counts or timings only. The request summary, glosses and location
columns are never selected here.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from pydantic import TypeAdapter, ValidationError

from backend.db.repositories import utc_now
from backend.db.sqlite import connect
from backend.schemas.metrics import EvalSnapshot, Snapshot

logger = logging.getLogger("elci.metrics")
LATENCY_WINDOW = 5000  # most recent timings per stage
STAGE_TABLE: Mapping[str, str] = {
    "mediapipe_ms": "telemetry_events",
    "slr_ms": "telemetry_events",
    "orchestrator_ms": "draft_events",
    "rag_ms": "draft_events",
    "llm_ms": "draft_events",
}
_SNAPSHOT: TypeAdapter[Snapshot] = TypeAdapter(Snapshot)


@dataclass(frozen=True)
class DashboardRows:
    by_status: dict[str, int]
    approved_by_department: list[tuple[str, int]]
    approved: int
    staff_edited: int
    decisions: dict[str, int]  # telemetry decision_type → count
    topics: list[tuple[str, int]]
    stages: dict[str, list[float]]


def insert_snapshot(database: Path, model_name: str, metrics: Snapshot) -> int:
    with closing(connect(database)) as connection, connection:
        cursor = connection.execute(
            "INSERT INTO eval_snapshots (model_name, created_at, metrics_json) VALUES (?, ?, ?)",
            (model_name, utc_now(), metrics.model_dump_json()),
        )
        return int(cursor.lastrowid or 0)


def latest_snapshots(database: Path) -> list[EvalSnapshot]:
    """The newest snapshot of each model; one that no longer validates is skipped."""
    query = (
        "SELECT model_name, created_at, metrics_json FROM eval_snapshots "
        "WHERE id IN (SELECT MAX(id) FROM eval_snapshots GROUP BY model_name) ORDER BY model_name"
    )
    with closing(connect(database)) as connection:
        rows = connection.execute(query).fetchall()
    snapshots = []
    for row in rows:
        try:
            metrics = _SNAPSHOT.validate_json(row["metrics_json"])
        except ValidationError:
            logger.warning("skipping eval snapshot %s: it does not match the schema", row[0])
            continue
        snapshots.append(
            EvalSnapshot(model_name=row[0], created_at=row["created_at"], metrics=metrics)
        )
    return snapshots


def _pairs(rows: list[tuple[str, int]]) -> list[tuple[str, int]]:
    return [(str(name), int(count)) for name, count in rows]


def read_dashboard(database: Path) -> DashboardRows:
    with closing(connect(database)) as connection:
        by_status = dict(
            _pairs(
                connection.execute(
                    "SELECT status, COUNT(*) FROM service_requests GROUP BY status"
                ).fetchall()
            )
        )
        departments = _pairs(
            connection.execute(
                "SELECT department, COUNT(*) AS n FROM service_requests WHERE status = 'APPROVED' "
                "GROUP BY department ORDER BY n DESC, department"
            ).fetchall()
        )
        approved, edited = connection.execute(
            "SELECT COUNT(*), COALESCE(SUM(staff_edited), 0) FROM service_requests "
            "WHERE status = 'APPROVED'"
        ).fetchone()
        decisions = dict(
            _pairs(
                connection.execute(
                    "SELECT decision_type, COUNT(*) FROM telemetry_events GROUP BY decision_type"
                ).fetchall()
            )
        )
        topics = _pairs(
            connection.execute(
                "SELECT category, COUNT(*) AS n FROM service_requests "
                "GROUP BY category ORDER BY n DESC, category"
            ).fetchall()
        )
        stages = {
            stage: [
                float(value)
                for (value,) in connection.execute(
                    f"SELECT {stage} FROM {table} WHERE {stage} IS NOT NULL "  # noqa: S608 — fixed names
                    "ORDER BY id DESC LIMIT ?",
                    (LATENCY_WINDOW,),
                )
            ]
            for stage, table in STAGE_TABLE.items()
        }
    return DashboardRows(
        by_status=by_status,
        approved_by_department=departments,
        approved=int(approved),
        staff_edited=int(edited),
        decisions=decisions,
        topics=topics,
        stages=stages,
    )
