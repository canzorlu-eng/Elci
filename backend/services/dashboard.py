"""Institutional dashboard aggregates (Roadmap Step 5.2, FR-010).

Only counts, shares and timings leave this module: it never reads a request's summary,
glosses or location, and telemetry holds no identity by construction (DATA_MODEL §3).
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import get_args

from backend.db.metrics_repository import latest_snapshots, read_dashboard
from backend.schemas.metrics import (
    DashboardResponse,
    NamedCount,
    RequestStats,
    StageLatency,
    TierCounts,
)
from backend.schemas.request import Status
from backend.services.stats import summarize_latency, wilson

STAGES = get_args(StageLatency.model_fields["stage"].annotation)


def build_dashboard(database: Path) -> DashboardResponse:
    rows = read_dashboard(database)
    decisions = rows.decisions
    return DashboardResponse(
        generated_at=datetime.now(UTC).isoformat(timespec="seconds"),
        requests=RequestStats(
            by_status={status: rows.by_status.get(status, 0) for status in get_args(Status)},
            approved_by_department=[
                NamedCount(name=n, count=c) for n, c in rows.approved_by_department
            ],
            staff_edited=wilson(rows.staff_edited, rows.approved),
        ),
        recognition=TierCounts(
            confident=decisions.get("confident_auto", 0),
            ambiguous=decisions.get("ambiguous_top3", 0),
            rejected=decisions.get("rejected", 0),
        ),
        topics=[NamedCount(name=name, count=count) for name, count in rows.topics],
        latency=[
            StageLatency(stage=stage, summary=summarize_latency(rows.stages.get(stage, [])))
            for stage in STAGES
        ],
        snapshots=latest_snapshots(database),
    )
