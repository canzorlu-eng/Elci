"""Integration tests for the request lifecycle API (Roadmap Step 3.8, FR-008, API_SPEC §3–4)."""

from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.main import create_app
from backend.services.router_dept import Suggestion

DEMO = ["CUZDAN", "KIMLIK", "YOK", "DUN"]


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    settings = Settings(models_dir=tmp_path / "models", database_path=tmp_path / "elci.db")
    with TestClient(create_app(settings)) as test_client:
        yield test_client


def _draft(client: TestClient, glosses: list[str] = DEMO, **extra: Any) -> dict[str, Any]:
    response = client.post(
        "/api/v1/requests/draft", json={"session_id": "s1", "glosses": glosses, **extra}
    )
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


def _confirm(client: TestClient, request_id: str, *, confirmed: bool) -> Any:
    return client.post(
        f"/api/v1/requests/{request_id}/citizen-confirm", json={"confirmed": confirmed}
    )


def _approve(client: TestClient, request_id: str, **edits: Any) -> Any:
    return client.post(f"/api/v1/requests/{request_id}/staff-approve", json=edits)


def test_demo_phrase_drafts_a_lost_item_request_for_the_right_office(client: TestClient) -> None:
    body = _draft(client)

    assert body["status"] == "DRAFT"
    assert body["request_id"].startswith("req_")
    assert body["common_schema"]["intent"] == "lost_item"
    assert body["common_schema"]["duration"] == "since_yesterday"
    assert body["classification"]["department"] == "Kayıp Eşya Bürosu"
    assert body["classification"]["advisory_only"] is True
    question = body["citizen_confirmation"]["question_tr"]
    assert question == "Dün cüzdan ve kimlik kayboldu. Doğru mu?"
    assert body["citizen_confirmation"]["pictograms"][:2] == ["wallet", "id_card"]


def test_a_clear_draft_offers_no_alternatives(client: TestClient) -> None:
    assert _draft(client)["citizen_confirmation"]["alternatives"] == []


def test_an_unclear_draft_offers_other_readings_and_takes_the_citizens_pick(
    client: TestClient,
) -> None:
    body = _draft(client, ["KOPRU", "PARA"])

    offered = body["citizen_confirmation"]["alternatives"]
    assert [a["intent"] for a in offered] == ["lost_item", "payment_tax"]
    picked = _draft(client, ["KOPRU", "PARA"], intent="payment_tax")
    assert picked["common_schema"]["intent"] == "payment_tax"
    assert picked["citizen_confirmation"]["alternatives"] == []
    assert picked["citizen_confirmation"]["question_tr"] == (
        f"{offered[1]['sentence_tr']} Doğru mu?"
    )


def test_an_unknown_picked_intent_is_refused(client: TestClient) -> None:
    response = client.post(
        "/api/v1/requests/draft",
        json={"session_id": "s1", "glosses": ["KOPRU"], "intent": "no_such_intent"},
    )

    assert response.status_code == 422
    assert response.json()["error_code"] == "UNKNOWN_INTENT"


def test_draft_carries_the_routed_sop_and_its_core_rules(client: TestClient) -> None:
    body = _draft(client)

    assert body["rag_context"][0]["parent_id"] == "lost_item_wallet_id_01"
    assert body["rag_context"][0]["department"] == "Kayıp Eşya Bürosu"
    assert any("Nüfus Müdürlüğü" in note for note in body["cag_policy_notes"])
    assert body["latency_ms"]["rag_ms"] >= 0
    assert body["degraded"] == []
    stored = client.get(f"/api/v1/requests/{body['request_id']}").json()
    assert stored["rag_references"][0] == body["rag_context"][0]  # staff sees the same SOP


class _BrokenRag:
    def retrieve(self, query: str, category: str | None) -> None:
        raise RuntimeError("index corrupted")


def _swap(client: TestClient, **parts: Any) -> None:
    state: Any = client.app.state  # type: ignore[attr-defined]
    state.orchestrator = replace(state.orchestrator, **parts)


def test_failing_rag_still_drafts_a_routed_request(client: TestClient) -> None:
    _swap(client, rag=_BrokenRag())

    body = _draft(client)

    assert body["degraded"] == ["rag"]
    assert body["rag_context"] == []
    assert body["latency_ms"]["rag_ms"] is None
    assert body["classification"]["department"] == "Kayıp Eşya Bürosu"


def test_startup_reports_cag_ready_and_models_not_loaded(client: TestClient) -> None:
    components = client.get("/api/v1/health").json()["components"]

    assert components["cag_cache"] == "ready"
    assert components["rag_hybrid_reranker"] == "not_loaded"
    assert components["ds6_classifier"] == "not_loaded"


class _StubClassifier:
    def __init__(self, category: str, confidence: float) -> None:
        self.suggestion = Suggestion(category, confidence)
        self.texts: list[str] = []

    def suggest(self, text: str) -> Suggestion:
        self.texts.append(text)
        return self.suggestion


def test_unclear_request_is_routed_by_a_confident_classifier(client: TestClient) -> None:
    classifier = _StubClassifier("su_tesisat", 0.8)
    _swap(client, classifier=classifier)

    body = _draft(client, ["EVET"])

    assert body["classification"]["routing_source"] == "classifier"
    assert body["classification"]["department"] == "İSKİ"
    assert body["classification"]["confidence"] == pytest.approx(0.8)
    assert classifier.texts == ["Seçilen işaretler: evet."]


def test_unsure_classifier_leaves_an_unclear_request_to_beyaz_masa(client: TestClient) -> None:
    _swap(client, classifier=_StubClassifier("su_tesisat", 0.3))

    body = _draft(client, ["EVET"])

    assert body["classification"]["routing_source"] == "fallback"
    assert body["classification"]["department"] == "Beyaz Masa"
    assert body["classification"]["confidence"] is None


def test_known_intent_never_asks_the_classifier(client: TestClient) -> None:
    classifier = _StubClassifier("su_tesisat", 0.99)
    _swap(client, classifier=classifier)

    body = _draft(client)

    assert body["classification"]["routing_source"] == "intent"
    assert classifier.texts == []


def test_staff_cannot_approve_before_citizen_confirmation(client: TestClient) -> None:
    request_id = _draft(client)["request_id"]

    response = _approve(client, request_id)

    assert response.status_code == 409
    assert response.json()["error_code"] == "CITIZEN_CONFIRMATION_REQUIRED"


def test_full_happy_path_with_a_staff_edit(client: TestClient) -> None:
    request_id = _draft(client)["request_id"]

    confirmed = _confirm(client, request_id, confirmed=True)
    approved = _approve(client, request_id, location="Kadıköy İskelesi", urgency="high")

    assert confirmed.json()["status"] == "CITIZEN_CONFIRMED"
    body = approved.json()
    assert approved.status_code == 200
    assert (body["status"], body["staff_edited"]) == ("APPROVED", True)
    assert (body["location"], body["urgency"]) == ("Kadıköy İskelesi", "high")
    listed = client.get("/api/v1/requests").json()["items"]
    assert [item["id"] for item in listed] == [request_id]


def test_default_list_shows_only_approved_requests(client: TestClient) -> None:
    confirmed_id = _draft(client)["request_id"]
    _confirm(client, confirmed_id, confirmed=True)
    _draft(client)

    assert client.get("/api/v1/requests").json()["items"] == []
    waiting = client.get("/api/v1/requests", params={"status": "CITIZEN_CONFIRMED"}).json()
    assert [item["id"] for item in waiting["items"]] == [confirmed_id]


def test_citizen_refusal_rejects_and_blocks_approval(client: TestClient) -> None:
    request_id = _draft(client)["request_id"]

    refused = _confirm(client, request_id, confirmed=False)
    approved = _approve(client, request_id)

    assert refused.json()["status"] == "REJECTED"
    assert approved.status_code == 409
    assert approved.json()["error_code"] == "REQUEST_REJECTED"


def test_changing_the_category_moves_the_department_with_it(client: TestClient) -> None:
    request_id = _draft(client)["request_id"]
    _confirm(client, request_id, confirmed=True)

    body = _approve(client, request_id, category="su_tesisat").json()

    assert (body["category"], body["department"]) == ("su_tesisat", "İSKİ")


def test_unknown_category_edit_is_refused(client: TestClient) -> None:
    request_id = _draft(client)["request_id"]
    _confirm(client, request_id, confirmed=True)

    response = _approve(client, request_id, category="uzay_istasyonu")

    assert response.status_code == 422
    assert response.json()["error_code"] == "UNKNOWN_CATEGORY"


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/api/v1/requests/req_00000000000000000000000000000000"),
        ("post", "/api/v1/requests/req_00000000000000000000000000000000/citizen-confirm"),
    ],
)
def test_unknown_request_is_404(client: TestClient, method: str, path: str) -> None:
    response = client.request(method, path, json={"confirmed": True})

    assert response.status_code == 404
    assert response.json()["error_code"] == "REQUEST_NOT_FOUND"


@pytest.mark.parametrize("glosses", [[], ["cuzdan"], ["X"] * 21])
def test_invalid_glosses_are_refused(client: TestClient, glosses: list[str]) -> None:
    response = client.post("/api/v1/requests/draft", json={"session_id": "s1", "glosses": glosses})

    assert response.status_code == 422
