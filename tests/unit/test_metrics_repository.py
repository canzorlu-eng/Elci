"""Dashboard reads and eval snapshots in SQLite (Roadmap Steps 5.1–5.2)."""

from contextlib import closing
from pathlib import Path

from backend.db.metrics_repository import insert_snapshot, latest_snapshots, read_dashboard
from backend.db.repositories import DraftEvent, TelemetryEvent, insert_draft_event, insert_telemetry
from backend.db.sqlite import connect, init_db
from backend.schemas.metrics import LatencySummary, RagSetting, RagSnapshot
from backend.services.stats import wilson


def _rag(recall_hits: int) -> RagSnapshot:
    return RagSnapshot(
        eval_set="toy",
        settings=[
            RagSetting(
                name="full",
                recall_at_3=wilson(recall_hits, 3),
                mrr_at_3=0.5,
                rag_ms=LatencySummary(n=3, p50=10, p95=12),
            )
        ],
    )


def test_latest_snapshot_of_each_model_wins(tmp_path: Path) -> None:
    database = tmp_path / "elci.db"
    init_db(database)
    insert_snapshot(database, "rag", _rag(1))
    insert_snapshot(database, "rag", _rag(3))
    insert_snapshot(database, "other_rag", _rag(2))

    snapshots = latest_snapshots(database)

    assert [s.model_name for s in snapshots] == ["other_rag", "rag"]
    latest = snapshots[1].metrics
    assert isinstance(latest, RagSnapshot)
    assert latest.settings[0].recall_at_3.value == 1.0


def test_a_snapshot_that_no_longer_validates_is_skipped(tmp_path: Path) -> None:
    database = tmp_path / "elci.db"
    init_db(database)
    with closing(connect(database)) as connection, connection:
        connection.execute(
            "INSERT INTO eval_snapshots (model_name, created_at, metrics_json) VALUES (?, ?, ?)",
            ("old", "2026-12-12T00:00:00+00:00", '{"kind": "slr", "top1": 0.9}'),
        )

    assert latest_snapshots(database) == []


def test_dashboard_rows_count_and_time_without_reading_text(tmp_path: Path) -> None:
    database = tmp_path / "elci.db"
    init_db(database)
    for decision, slr_ms in (
        ("confident_auto", 20.0),
        ("rejected", 30.0),
        ("confident_auto", 40.0),
    ):
        insert_telemetry(
            database,
            TelemetryEvent(
                kiosk_point="k",
                decision_type=decision,
                top1_confidence=0.9,
                margin=0.5,
                slr_ms=slr_ms,
            ),
        )
    insert_draft_event(database, DraftEvent(orchestrator_ms=80.0, rag_ms=60.0))
    insert_draft_event(database, DraftEvent(orchestrator_ms=90.0, rag_ms=None, llm_ms=4000.0))

    rows = read_dashboard(database)

    assert rows.decisions == {"confident_auto": 2, "rejected": 1}
    assert sorted(rows.stages["slr_ms"]) == [20.0, 30.0, 40.0]
    assert rows.stages["rag_ms"] == [60.0]
    assert rows.stages["llm_ms"] == [4000.0]
    assert rows.stages["mediapipe_ms"] == []
    assert (rows.approved, rows.staff_edited, rows.by_status) == (0, 0, {})
