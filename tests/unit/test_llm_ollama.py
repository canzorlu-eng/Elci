"""Ollama structured-output client: every failure falls back, and `llm_ms` is always set."""

import json
from collections.abc import Callable
from typing import Any

import httpx
import pytest
from pydantic import BaseModel

from backend.config import Settings
from backend.schemas.health import ComponentState
from backend.services.llm_ollama import OllamaClient, setup_llm
from backend.services.text_tr import numbers

Handler = Callable[[httpx.Request], httpx.Response]


class Sentence(BaseModel):
    sentence: str


def client(handler: Handler) -> OllamaClient:
    return OllamaClient(
        "http://ollama.test",
        "qwen3.5:4b",
        timeout_s=3.0,
        keep_alive="30m",
        transport=httpx.MockTransport(handler),
    )


def chat(content: str) -> Handler:
    return lambda _request: httpx.Response(200, json={"message": {"content": content}})


def test_a_schema_valid_answer_is_parsed_and_timed() -> None:
    outcome = client(chat('{"sentence": "Dün cüzdanımı kaybettim."}')).generate(
        "system", "prompt", Sentence
    )

    assert outcome.value == Sentence(sentence="Dün cüzdanımı kaybettim.")
    assert outcome.error is None
    assert outcome.llm_ms >= 0


def test_the_request_asks_for_the_schema_without_reasoning_or_sampling() -> None:
    seen: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        return httpx.Response(200, json={"message": {"content": '{"sentence": "x"}'}})

    client(handler).generate("sistem", "istek", Sentence)

    body = seen[0]
    assert body["format"] == Sentence.model_json_schema()
    assert body["stream"] is False
    assert body["think"] is False
    assert body["options"] == {"temperature": 0, "num_predict": 80}
    assert [m["role"] for m in body["messages"]] == ["system", "user"]


def _raise(error: Exception) -> Handler:
    def handler(_request: httpx.Request) -> httpx.Response:
        raise error

    return handler


@pytest.mark.parametrize(
    ("handler", "error"),
    [
        (_raise(httpx.ReadTimeout("slow")), "timeout"),
        (_raise(httpx.ConnectError("down")), "unreachable"),
        (lambda _r: httpx.Response(500, json={"error": "boom"}), "http_500"),
        (chat("not json"), "invalid_output"),
        (chat('{"wrong": "field"}'), "invalid_output"),
        (lambda _r: httpx.Response(200, json={"done": True}), "invalid_output"),
    ],
)
def test_every_failure_returns_no_value_but_keeps_the_time(handler: Handler, error: str) -> None:
    outcome = client(handler).generate("system", "prompt", Sentence)

    assert outcome.value is None
    assert outcome.error == error
    assert outcome.llm_ms >= 0


def test_a_rejected_answer_keeps_its_time() -> None:
    outcome = client(chat('{"sentence": "x"}')).generate("s", "p", Sentence).rejected()

    assert (outcome.value, outcome.error) == (None, "guardrail")


def _tags(*names: str) -> Handler:
    return lambda _r: httpx.Response(200, json={"models": [{"name": n} for n in names]})


def test_setup_is_disabled_unless_enabled() -> None:
    assert setup_llm(Settings(ollama_enabled=False)) == (None, ComponentState.DISABLED)


@pytest.mark.parametrize(
    "handler",
    [_tags("llama3.2:1b"), _raise(httpx.ConnectError("down")), lambda _r: httpx.Response(503)],
)
def test_setup_reports_not_loaded_without_the_model_or_server(handler: Handler) -> None:
    llm, state = setup_llm(Settings(ollama_enabled=True), transport=httpx.MockTransport(handler))

    assert (llm, state) == (None, ComponentState.NOT_LOADED)


def test_setup_is_ready_when_the_model_is_pulled() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "qwen3.5:4b"}]})
        return httpx.Response(200, json={"done": True})  # warm-up

    llm, state = setup_llm(Settings(ollama_enabled=True), transport=httpx.MockTransport(handler))

    assert state == ComponentState.READY
    assert llm is not None
    llm.close()


def test_numbers_are_read_as_written() -> None:
    assert numbers("Akşam 6'ya kadar, 18.30'da ya da 2,5 saatte") == {"6", "18.30", "2,5"}
