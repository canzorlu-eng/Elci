"""AC-005 end to end: four signs → a lost-item request saved only after both approvals.

recognize ×4 → draft → citizen-confirm → staff-approve → GET /requests (Roadmap checkpoint
demo-h12). The sign model is a stub that answers each capture confidently in turn, so this
runs without the PoET archive; tests/integration/test_sign_recognize.py covers the real one.
"""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.main import create_app
from backend.services.preprocessing import HolisticClip
from backend.services.slr_poet import Prediction, SlrResult

DEMO = ("CUZDAN", "KIMLIK", "YOK", "DUN")
API = "/api/v1"


class _SignByCapture:
    """Answers the n-th capture with the n-th demo sign, confidently."""

    def __init__(self, class_ids: list[int]) -> None:
        self._class_ids = iter(class_ids)

    def predict(self, clip: HolisticClip) -> SlrResult:
        top = next(self._class_ids)
        return SlrResult(
            ranked=(Prediction(top, 0.93), Prediction(0, 0.02)), vocab_mass=0.95, slr_ms=10.0
        )


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    settings = Settings(models_dir=tmp_path / "models", database_path=tmp_path / "elci.db")
    app = create_app(settings)
    with TestClient(app) as test_client:
        catalog = app.state.catalog
        ids = [catalog.sign(gloss).autsl_class_id for gloss in DEMO]
        app.state.recognizer = app.state.recognizer_factory(_SignByCapture(ids))
        yield test_client


def _capture() -> dict[str, Any]:
    frame = {
        "pose": [[0.5, 0.4]] * 33,
        "face": [],
        "left_hand": [],
        "right_hand": [[0.6, 0.5]] * 21,
    }
    return {
        "session_id": "ac005",
        "kiosk_point": "pilot_1",
        "mediapipe_ms": 80.0,
        "frames": [frame] * 8,
    }


def _approved(client: TestClient) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = client.get(f"{API}/requests").json()["items"]
    return items


def test_demo_phrase_becomes_an_approved_lost_item_request(client: TestClient) -> None:
    glosses = []
    for _ in DEMO:
        sign = client.post(f"{API}/sign/recognize", json=_capture()).json()
        assert sign["decision"] == "confident"
        glosses.append(sign["selected"]["gloss"])
    assert tuple(glosses) == DEMO

    draft = client.post(f"{API}/requests/draft", json={"session_id": "ac005", "glosses": glosses})
    body = draft.json()
    request_id = body["request_id"]

    assert draft.status_code == 201
    assert body["common_schema"]["intent"] == "lost_item"
    assert body["classification"]["department"] == "Kayıp Eşya Bürosu"
    assert body["rag_context"][0]["parent_id"] == "lost_item_wallet_id_01"
    assert any("Nüfus Müdürlüğü" in note for note in body["cag_policy_notes"])
    assert _approved(client) == []  # a draft is not a saved request

    client.post(f"{API}/requests/{request_id}/citizen-confirm", json={"confirmed": True})
    assert _approved(client) == []  # the citizen's yes alone is not enough

    approved = client.post(f"{API}/requests/{request_id}/staff-approve", json={})
    [saved] = _approved(client)

    assert approved.status_code == 200
    assert saved["id"] == request_id
    assert (saved["citizen_confirmed"], saved["staff_approved"]) == (True, True)
    assert saved["department"] == "Kayıp Eşya Bürosu"
    assert saved["source_glosses"] == list(DEMO)
