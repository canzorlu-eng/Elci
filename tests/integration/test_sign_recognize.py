"""Integration tests for POST /api/v1/sign/recognize (Roadmap Step 2.5, FR-002, FR-004)."""

from collections.abc import Iterator
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.db.sqlite import connect
from backend.main import create_app
from backend.services.preprocessing import HolisticClip
from backend.services.slr_poet import ARCHIVE_NAME, Prediction, SlrResult

URL = "/api/v1/sign/recognize"
CUZDAN, KIMLIK, PARA, DUN = 46, 112, 154, 55


class _StubSlr:
    def __init__(self, *probabilities: tuple[int, float], vocab_mass: float = 0.9) -> None:
        self.ranked = tuple(Prediction(c, p) for c, p in probabilities)
        self.vocab_mass = vocab_mass
        self.calls = 0

    def predict(self, clip: HolisticClip) -> SlrResult:
        self.calls += 1
        return SlrResult(ranked=self.ranked, vocab_mass=self.vocab_mass, slr_ms=12.5)


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    settings = Settings(models_dir=tmp_path / "models", database_path=tmp_path / "elci.db")
    yield create_app(settings)


def _use(app: FastAPI, slr: _StubSlr) -> None:
    app.state.recognizer = app.state.recognizer_factory(slr)


def _frame(*, hands: bool = True) -> dict[str, Any]:
    hand = [[0.6, 0.5]] * 21 if hands else []
    return {"pose": [[0.5, 0.4]] * 33, "face": [], "left_hand": [], "right_hand": hand}


def _body(frames: list[dict[str, Any]]) -> dict[str, Any]:
    return {"session_id": "s1", "kiosk_point": "pilot_1", "mediapipe_ms": 90.0, "frames": frames}


def _telemetry(app: FastAPI) -> list[Any]:
    with closing(connect(app.state.settings.database_path)) as conn:
        return conn.execute("SELECT * FROM telemetry_events").fetchall()


def test_ambiguous_sign_returns_three_ranked_candidates_and_logs_telemetry(app: FastAPI) -> None:
    with TestClient(app) as client:
        _use(app, _StubSlr((CUZDAN, 0.35), (KIMLIK, 0.30), (PARA, 0.18), (DUN, 0.17)))

        response = client.post(URL, json=_body([_frame()] * 5))

    assert response.status_code == 200
    body = response.json()
    assert body["decision"] == "ambiguous"
    assert [c["gloss"] for c in body["candidates"]] == ["CUZDAN", "KIMLIK", "PARA"]
    assert [c["rank"] for c in body["candidates"]] == [1, 2, 3]
    assert body["candidates"][0]["label_tr"] == "Cüzdan"
    [row] = _telemetry(app)
    assert row["decision_type"] == "ambiguous_top3"
    assert row["top1_confidence"] == pytest.approx(0.35)
    assert row["margin"] == pytest.approx(0.05)
    assert row["slr_ms"] == pytest.approx(12.5)
    assert row["kiosk_point"] == "pilot_1"


def test_confident_sign_is_selected_directly(app: FastAPI) -> None:
    with TestClient(app) as client:
        _use(app, _StubSlr((CUZDAN, 0.91), (KIMLIK, 0.05), (PARA, 0.04)))

        body = client.post(URL, json=_body([_frame()])).json()

    assert body["decision"] == "confident"
    assert body["selected"]["gloss"] == "CUZDAN"
    assert body["selected"]["icon"] == "wallet"
    assert body["candidates"] == []
    assert _telemetry(app)[0]["decision_type"] == "confident_auto"


def test_low_confidence_is_rejected_with_fallbacks_and_no_guess(app: FastAPI) -> None:
    with TestClient(app) as client:
        _use(app, _StubSlr((CUZDAN, 0.20), (KIMLIK, 0.19), (PARA, 0.18)))

        body = client.post(URL, json=_body([_frame()])).json()

    assert body["decision"] == "rejected"
    assert body["selected"] is None
    assert body["candidates"] == []
    assert body["fallback_options"] == ["retry_sign", "text_input", "remote_interpreter"]
    assert body["message_tr"].startswith("İşaret net anlaşılamadı")


def test_sign_outside_the_vocabulary_is_rejected_even_when_it_looks_confident(
    app: FastAPI,
) -> None:
    # The masked probabilities say CUZDAN, but the model put only 4% of its belief on the
    # vocabulary at all: it saw some other sign (D19, ml/reports/oov_check.md).
    with TestClient(app) as client:
        _use(app, _StubSlr((CUZDAN, 0.95), (KIMLIK, 0.03), (PARA, 0.02), vocab_mass=0.04))

        body = client.post(URL, json=_body([_frame()])).json()

    assert body["decision"] == "rejected"
    assert body["candidates"] == []
    [row] = _telemetry(app)
    assert row["decision_type"] == "rejected"
    assert row["top1_confidence"] == pytest.approx(0.95)
    assert row["margin"] == pytest.approx(0.92)


def test_vocabulary_floor_is_configurable(tmp_path: Path) -> None:
    settings = Settings(
        models_dir=tmp_path / "models",
        database_path=tmp_path / "elci.db",
        slr_vocab_mass_min=0.0,
    )
    app = create_app(settings)
    with TestClient(app) as client:
        _use(app, _StubSlr((CUZDAN, 0.95), (KIMLIK, 0.03), (PARA, 0.02), vocab_mass=0.04))

        body = client.post(URL, json=_body([_frame()])).json()

    assert body["decision"] == "confident"


def test_no_hands_in_any_frame_is_rejected_without_running_the_model(app: FastAPI) -> None:
    stub = _StubSlr((CUZDAN, 0.99))
    with TestClient(app) as client:
        _use(app, stub)

        body = client.post(URL, json=_body([_frame(hands=False)] * 3)).json()

    assert body["decision"] == "rejected"
    assert stub.calls == 0
    assert _telemetry(app)[0]["decision_type"] == "rejected"


def test_invalid_payload_uses_the_error_envelope_without_echoing_input(app: FastAPI) -> None:
    with TestClient(app) as client:
        response = client.post(URL, json=_body([]))

    assert response.status_code == 422
    body = response.json()
    assert body["error_code"] == "INVALID_REQUEST"
    assert body["message"]
    assert "input" not in str(body["details"])


def test_model_not_loaded_returns_503_envelope(app: FastAPI) -> None:
    with TestClient(app) as client:
        response = client.post(URL, json=_body([_frame()]))

    assert response.status_code == 503
    assert response.json()["error_code"] == "SLR_NOT_READY"


def test_unknown_route_uses_the_error_envelope(app: FastAPI) -> None:
    with TestClient(app) as client:
        response = client.get("/api/v1/nope")

    assert response.status_code == 404
    assert response.json()["error_code"] == "NOT_FOUND"


def test_startup_reports_database_ready_and_missing_model(app: FastAPI) -> None:
    with TestClient(app) as client:
        components = client.get("/api/v1/health").json()["components"]

    assert components["sqlite"] == "ready"
    assert components["slr_model"] == "not_loaded"


@pytest.mark.slow
@pytest.mark.skipif(not (Path("models") / ARCHIVE_NAME).exists(), reason="run ml.export_poet")
def test_real_model_loads_at_startup_and_answers(tmp_path: Path) -> None:
    settings = Settings(database_path=tmp_path / "elci.db")
    with TestClient(create_app(settings)) as client:
        health = client.get("/api/v1/health").json()["components"]
        response = client.post(URL, json=_body([_frame()] * 10))

    assert health["slr_model"] == "ready"
    assert response.status_code == 200
    assert response.json()["decision"] in {"confident", "ambiguous", "rejected"}
