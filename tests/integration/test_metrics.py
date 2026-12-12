"""`GET /metrics/dashboard` over real request flows (Roadmap Step 5.2, FR-010).

Telemetry and drafts are seeded through the public API, so the aggregates are checked
against what the kiosk and staff desk actually write.
"""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.db.metrics_repository import insert_snapshot
from backend.main import create_app
from backend.schemas.metrics import LatencySummary, RagSetting, RagSnapshot
from backend.services.municipal_catalog import load_catalog
from backend.services.preprocessing import HolisticClip
from backend.services.slr_poet import Prediction, SlrResult
from backend.services.stats import wilson

LOCATION = "Kadıköy İskele Meydanı"
PERSONAL_KEYS = {"location", "turkish_summary", "source_glosses", "session_id", "glosses", "id"}
VOCAB = load_catalog(Path("data")).class_ids


class _ConfidentSlr:
    def predict(self, clip: HolisticClip) -> SlrResult:
        ranked = (Prediction(VOCAB[0], 0.95), Prediction(VOCAB[1], 0.03))
        return SlrResult(ranked=ranked, vocab_mass=0.9, slr_ms=4.0)


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    settings = Settings(models_dir=tmp_path / "models", database_path=tmp_path / "elci.db")
    with TestClient(create_app(settings)) as test_client:
        state: Any = test_client.app.state  # type: ignore[attr-defined]
        state.recognizer = state.recognizer_factory(_ConfidentSlr())
        yield test_client


def _draft(client: TestClient, glosses: list[str]) -> str:
    response = client.post("/api/v1/requests/draft", json={"session_id": "s1", "glosses": glosses})
    assert response.status_code == 201, response.text
    request_id: str = response.json()["request_id"]
    return request_id


def _sign(client: TestClient, *, hands: bool) -> None:
    hand = [[0.6, 0.5]] * 21 if hands else []
    frame = {"pose": [[0.5, 0.4]] * 33, "face": [], "left_hand": [], "right_hand": hand}
    body = {"session_id": "s1", "kiosk_point": "pilot_1", "mediapipe_ms": 90.0, "frames": [frame]}
    assert client.post("/api/v1/sign/recognize", json=body).status_code == 200


def _keys(value: Any) -> set[str]:
    if isinstance(value, dict):
        return set(value) | {k for v in value.values() for k in _keys(v)}
    if isinstance(value, list):
        return {k for item in value for k in _keys(item)}
    return set()


def _seed(client: TestClient) -> None:
    _sign(client, hands=True)
    _sign(client, hands=False)
    saved = _draft(client, ["CUZDAN", "KIMLIK", "YOK", "DUN"])
    _draft(client, ["MUSLUK", "KOTU"])
    client.post(f"/api/v1/requests/{saved}/citizen-confirm", json={"confirmed": True})
    approved = client.post(f"/api/v1/requests/{saved}/staff-approve", json={"location": LOCATION})
    assert approved.status_code == 200, approved.text


def test_dashboard_aggregates_requests_decisions_and_stage_timings(client: TestClient) -> None:
    _seed(client)

    response = client.get("/api/v1/metrics/dashboard")

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["requests"]["by_status"] == {
        "DRAFT": 1,
        "CITIZEN_CONFIRMED": 0,
        "APPROVED": 1,
        "REJECTED": 0,
    }
    assert body["requests"]["approved_by_department"] == [{"name": "Kayıp Eşya Bürosu", "count": 1}]
    assert body["requests"]["staff_edited"]["value"] == 1.0  # the location was added
    assert body["recognition"] == {"confident": 1, "ambiguous": 0, "rejected": 1}
    assert {t["name"] for t in body["topics"]} == {"kayip_esya", "su_tesisat"}
    stages = {s["stage"]: s["summary"] for s in body["latency"]}
    assert stages["orchestrator_ms"]["n"] == 2
    assert stages["mediapipe_ms"]["n"] == 2
    assert stages["slr_ms"]["n"] == 2
    assert stages["llm_ms"] is None  # the LLM is off


def test_dashboard_never_returns_personal_fields_or_text(client: TestClient) -> None:
    _seed(client)

    body = client.get("/api/v1/metrics/dashboard").json()

    assert not _keys(body) & PERSONAL_KEYS
    text = str(body)
    assert LOCATION not in text
    assert "kayboldu" not in text and "CUZDAN" not in text


def test_dashboard_shows_the_latest_eval_snapshot(client: TestClient) -> None:
    snapshot = RagSnapshot(
        eval_set="toy",
        settings=[
            RagSetting(
                name="full",
                recall_at_3=wilson(29, 30),
                mrr_at_3=0.9,
                rag_ms=LatencySummary(n=30, p50=60, p95=90),
            )
        ],
    )
    insert_snapshot(client.app.state.settings.database_path, "rag_hybrid_rerank", snapshot)  # type: ignore[attr-defined]

    snapshots = client.get("/api/v1/metrics/dashboard").json()["snapshots"]

    assert [s["model_name"] for s in snapshots] == ["rag_hybrid_rerank"]
    assert snapshots[0]["metrics"]["settings"][0]["recall_at_3"]["n"] == 30


def test_empty_database_gives_zeros_not_errors(client: TestClient) -> None:
    body = client.get("/api/v1/metrics/dashboard").json()

    assert body["recognition"] == {"confident": 0, "ambiguous": 0, "rejected": 0}
    assert body["requests"]["staff_edited"] == {"value": 0.0, "ci": [0.0, 1.0], "n": 0}
    assert all(stage["summary"] is None for stage in body["latency"])
    assert body["snapshots"] == []
