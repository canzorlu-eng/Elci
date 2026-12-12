"""The optional local LLM over HTTP: used when asked and faithful, never needed (Step 4.5)."""

from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.main import create_app

DEMO = ["CUZDAN", "KIMLIK", "YOK", "DUN"]
POLISHED = "Dün cüzdanımı ve kimliğimi kaybettim."
FakeLlm = Any  # the conftest fixture's class


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    settings = Settings(
        models_dir=tmp_path / "models",
        database_path=tmp_path / "elci.db",
        ollama_enabled=False,  # a developer .env may enable it
    )
    with TestClient(create_app(settings)) as test_client:
        yield test_client


def _use(client: TestClient, llm: object) -> None:
    state: Any = client.app.state  # type: ignore[attr-defined]
    state.llm = llm
    state.orchestrator = replace(state.orchestrator, llm=llm)


def _draft(client: TestClient, *, use_llm: bool) -> dict[str, Any]:
    response = client.post(
        "/api/v1/requests/draft", json={"session_id": "s1", "glosses": DEMO, "use_llm": use_llm}
    )
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


def test_the_llm_is_off_by_default(client: TestClient) -> None:
    assert client.get("/api/v1/health").json()["components"]["ollama_qwen35"] == "disabled"
    body = _draft(client, use_llm=True)

    assert body["common_schema"]["description"] == "Dün cüzdan ve kimlik kayboldu."
    assert body["latency_ms"]["llm_ms"] is None
    assert body["degraded"] == []


def test_a_polished_sentence_is_what_the_citizen_confirms_and_staff_read(
    client: TestClient, fake_llm: FakeLlm
) -> None:
    _use(client, fake_llm({"sentence": POLISHED}))

    body = _draft(client, use_llm=True)

    assert body["citizen_confirmation"]["question_tr"] == f"{POLISHED} Doğru mu?"
    assert body["latency_ms"]["llm_ms"] > 0
    assert body["degraded"] == []
    assert body["classification"]["department"] == "Kayıp Eşya Bürosu"  # routing untouched
    stored = client.get(f"/api/v1/requests/{body['request_id']}").json()
    assert stored["turkish_summary"] == POLISHED


def test_a_slow_llm_degrades_to_the_template_without_failing(
    client: TestClient, fake_llm: FakeLlm
) -> None:
    _use(client, fake_llm(None, error="timeout"))

    body = _draft(client, use_llm=True)

    assert body["citizen_confirmation"]["question_tr"] == "Dün cüzdan ve kimlik kayboldu. Doğru mu?"
    assert body["degraded"] == ["llm"]
    assert body["latency_ms"]["llm_ms"] > 0


def test_the_llm_is_only_used_when_the_client_asks(client: TestClient, fake_llm: FakeLlm) -> None:
    llm = fake_llm({"sentence": POLISHED})
    _use(client, llm)

    body = _draft(client, use_llm=False)

    assert body["latency_ms"]["llm_ms"] is None
    assert llm.prompts == []


def _confirmed_request(client: TestClient) -> str:
    request_id: str = _draft(client, use_llm=False)["request_id"]
    client.post(f"/api/v1/requests/{request_id}/citizen-confirm", json={"confirmed": True})
    return request_id


@pytest.mark.parametrize(
    ("payload", "simplified_by", "first"),
    [
        (
            {"sentences": ["Bölgenizde arıza var", "Akşam 6'ya kadar düzelecek"]},
            "llm",
            "Bölgenizde arıza var.",
        ),
        (None, "rules", "Bölgenizdeki arıza için çalışıyoruz."),
    ],
)
def test_staff_replies_use_a_faithful_rewrite_or_the_rules(
    client: TestClient,
    fake_llm: FakeLlm,
    payload: dict[str, Any] | None,
    simplified_by: str,
    first: str,
) -> None:
    _use(client, fake_llm(payload))
    text = "Bölgenizdeki arıza için çalışıyoruz, akşam 6'ya kadar düzelecek."

    response = client.post(
        "/api/v1/speech/replies", json={"request_id": _confirmed_request(client), "text": text}
    )

    reply = response.json()["reply"]
    assert reply["simplified_by"] == simplified_by
    assert reply["pictograms"] == ["fault", "clock"]
    assert response.json()["latency_ms"]["llm_ms"] > 0
    assert reply["sentences"][0] == first
