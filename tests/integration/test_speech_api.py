"""Staff replies over HTTP: speech or typed text → simple Turkish + pictograms (FR-009, D21)."""

from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.main import create_app

DEMO = ["CUZDAN", "KIMLIK", "YOK", "DUN"]
JOURNEY_TWO = "Bölgenizde arıza var, akşam 6'ya kadar düzelecek."
Wav = Callable[..., bytes]


class FakeTranscriber:
    def __init__(self, text: str) -> None:
        self.text = text
        self.calls = 0

    def transcribe(self, samples: Any) -> str:
        self.calls += 1
        assert samples.size > 0
        return self.text


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    settings = Settings(
        models_dir=tmp_path / "models", database_path=tmp_path / "elci.db", speech_max_bytes=400_000
    )
    with TestClient(create_app(settings)) as test_client:
        yield test_client


def _request(client: TestClient, *, confirm: bool | None = True) -> str:
    draft = client.post("/api/v1/requests/draft", json={"session_id": "s1", "glosses": DEMO})
    request_id: str = draft.json()["request_id"]
    if confirm is not None:
        client.post(f"/api/v1/requests/{request_id}/citizen-confirm", json={"confirmed": confirm})
    return request_id


def _speak(client: TestClient, request_id: str, audio: bytes, media: str = "audio/wav") -> Any:
    return client.post(
        "/api/v1/speech/transcribe",
        data={"request_id": request_id},
        files={"audio": ("reply.wav", audio, media)},
    )


def test_spoken_reply_reaches_the_kiosk_simplified(client: TestClient, wav: Wav) -> None:
    fake = FakeTranscriber(JOURNEY_TWO)
    client.app.state.transcriber = fake  # type: ignore[attr-defined]
    request_id = _request(client)

    response = _speak(client, request_id, wav(1.0))

    assert response.status_code == 201, response.text
    reply = response.json()["reply"]
    assert reply["source"] == "speech"
    assert reply["sentences"] == ["Bölgenizde arıza var.", "Akşam 6'ya kadar düzelecek."]
    assert reply["pictograms"] == ["fault", "clock"]
    assert response.json()["latency_ms"]["stt_ms"] > 0
    polled = client.get("/api/v1/speech/replies", params={"request_id": request_id}).json()
    assert polled["items"] == [reply]


def test_webm_from_the_browser_is_accepted(client: TestClient, wav: Wav) -> None:
    client.app.state.transcriber = FakeTranscriber("Tamam.")  # type: ignore[attr-defined]
    request_id = _request(client)

    response = _speak(client, request_id, wav(1.0), media="audio/webm;codecs=opus")

    # The bytes are wav here; PyAV reads the container, the media type only gates the upload.
    assert response.status_code == 201, response.text


def test_typed_reply_goes_through_the_same_simplifier(client: TestClient) -> None:
    request_id = _request(client)
    client.post(f"/api/v1/requests/{request_id}/staff-approve", json={})

    response = client.post(
        "/api/v1/speech/replies", json={"request_id": request_id, "text": JOURNEY_TWO}
    )

    assert response.status_code == 201, response.text
    assert response.json()["reply"]["source"] == "text"
    assert response.json()["reply"]["pictograms"] == ["fault", "clock"]
    assert response.json()["latency_ms"]["stt_ms"] is None


def test_without_a_model_staff_are_told_to_type(client: TestClient, wav: Wav) -> None:
    response = _speak(client, _request(client), wav(1.0))

    assert response.status_code == 503
    assert response.json()["error_code"] == "STT_UNAVAILABLE"


@pytest.mark.parametrize(
    ("clip", "media", "status", "code"),
    [
        ((1.0, 44_100), "video/mp4", 415, "UNSUPPORTED_AUDIO"),
        ((5.0, 44_100), "audio/wav", 413, "AUDIO_TOO_LARGE"),
        (None, "audio/wav", 422, "INVALID_AUDIO"),
        ((31.0, 4_000), "audio/wav", 422, "AUDIO_TOO_LONG"),  # small enough to pass the size cap
    ],
)
def test_bad_audio_is_refused_before_transcription(
    client: TestClient, wav: Wav, clip: tuple[float, int] | None, media: str, status: int, code: str
) -> None:
    fake = FakeTranscriber("Tamam.")
    client.app.state.transcriber = fake  # type: ignore[attr-defined]
    audio = (
        b"garbage" if clip is None else wav(clip[0], rate=clip[1], channels=1 + (clip[1] > 8_000))
    )

    response = _speak(client, _request(client), audio, media)

    assert response.status_code == status, response.text
    assert response.json()["error_code"] == code
    assert fake.calls == 0


def test_silence_is_reported_not_sent(client: TestClient, wav: Wav) -> None:
    client.app.state.transcriber = FakeTranscriber("")  # type: ignore[attr-defined]
    request_id = _request(client)

    response = _speak(client, request_id, wav(1.0))

    assert response.status_code == 422
    assert response.json()["error_code"] == "NO_SPEECH"
    assert client.get("/api/v1/speech/replies", params={"request_id": request_id}).json() == {
        "items": []
    }


@pytest.mark.parametrize(("confirm", "status"), [(None, 409), (False, 409)])
def test_drafts_and_rejected_requests_cannot_be_answered(
    client: TestClient, confirm: bool | None, status: int
) -> None:
    request_id = _request(client, confirm=confirm)

    response = client.post(
        "/api/v1/speech/replies", json={"request_id": request_id, "text": "Tamam."}
    )

    assert response.status_code == status
    assert response.json()["error_code"] == "REQUEST_NOT_OPEN"


def test_unknown_request_and_bad_ids_are_refused(client: TestClient) -> None:
    unknown = client.post(
        "/api/v1/speech/replies", json={"request_id": f"req_{'f' * 32}", "text": "Tamam."}
    )
    bad_poll = client.get("/api/v1/speech/replies", params={"request_id": "../etc"})

    assert unknown.status_code == 404
    assert bad_poll.status_code == 422


def test_health_reports_whisper_without_blocking_readiness(client: TestClient) -> None:
    components = client.get("/api/v1/health").json()["components"]

    assert components["whisper"] == "not_loaded"
