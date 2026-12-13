"""Optional local LLM: Ollama + Qwen3.5-4B with JSON Schema structured outputs (Step 4.5, P2).

The LLM never decides anything: routing, urgency and pictograms stay deterministic. It only
rewrites two texts (the draft sentence and a staff reply), its answer must match a Pydantic
schema, and every failure (Ollama down, slower than `OLLAMA_TIMEOUT_S`, malformed output)
returns no value so the caller keeps its deterministic text. Only the error kind is logged,
never the text, because it is citizen or staff speech.
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, replace
from typing import Any, Generic, Protocol, TypeVar

import httpx
from pydantic import BaseModel

from backend.config import Settings
from backend.schemas.health import ComponentState

logger = logging.getLogger("elci.llm")

MS_PER_SECOND = 1000.0
WARM_UP_TIMEOUT_S = 180.0  # loading 4B weights from disk on CPU can take a while
MAX_OUTPUT_TOKENS = 80  # one or two short sentences; caps the CPU time of a runaway answer

T = TypeVar("T", bound=BaseModel)


@dataclass(frozen=True)
class LlmOutcome(Generic[T]):
    value: T | None
    llm_ms: float
    error: str | None = None  # timeout | unreachable | http_<status> | invalid_output | guardrail

    def rejected(self) -> LlmOutcome[T]:
        """The model answered, but the answer failed a guardrail: use the fallback."""
        return replace(self, value=None, error="guardrail")


class StructuredLlm(Protocol):
    def generate(self, system: str, prompt: str, schema: type[T]) -> LlmOutcome[T]: ...


class OllamaClient:
    def __init__(
        self,
        base_url: str,
        model: str,
        *,
        timeout_s: float,
        keep_alive: str,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.model = model
        self._keep_alive = keep_alive
        self._http = httpx.Client(base_url=base_url, timeout=timeout_s, transport=transport)

    def _chat_body(self, system: str, prompt: str, schema: type[BaseModel]) -> dict[str, Any]:
        return {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "format": schema.model_json_schema(),
            "stream": False,
            "think": False,  # Qwen's reasoning trace would blow the latency budget
            "keep_alive": self._keep_alive,
            "options": {"temperature": 0, "num_predict": MAX_OUTPUT_TOKENS},
        }

    def generate(self, system: str, prompt: str, schema: type[T]) -> LlmOutcome[T]:
        started = time.perf_counter()
        value: T | None = None
        error: str | None = None
        try:
            response = self._http.post("/api/chat", json=self._chat_body(system, prompt, schema))
            response.raise_for_status()
            value = schema.model_validate_json(response.json()["message"]["content"])
        except httpx.TimeoutException:
            error = "timeout"
        except httpx.HTTPStatusError as failure:
            error = f"http_{failure.response.status_code}"
        except httpx.HTTPError:
            error = "unreachable"
        except (ValueError, KeyError, TypeError):  # JSON, schema or envelope mismatch
            error = "invalid_output"
        llm_ms = round((time.perf_counter() - started) * MS_PER_SECOND, 1)
        if error:
            logger.warning("LLM fallback (%s) after %.0f ms", error, llm_ms)
        return LlmOutcome(value=value, llm_ms=llm_ms, error=error)

    def has_model(self) -> bool:
        response = self._http.get("/api/tags")
        response.raise_for_status()
        names = {item.get("name") for item in response.json().get("models", [])}
        return self.model in names or f"{self.model}:latest" in names

    def warm_up(self) -> None:
        """Load the weights into RAM so the first citizen does not pay for it."""
        try:
            self._http.post(
                "/api/generate",
                json={"model": self.model, "keep_alive": self._keep_alive},
                timeout=WARM_UP_TIMEOUT_S,
            ).raise_for_status()
            logger.info("LLM %s loaded", self.model)
        except httpx.HTTPError as failure:
            logger.warning("LLM warm-up failed: %s", type(failure).__name__)

    def close(self) -> None:
        self._http.close()


def setup_llm(
    settings: Settings, transport: httpx.BaseTransport | None = None
) -> tuple[OllamaClient | None, ComponentState]:
    """Disabled unless OLLAMA_ENABLED; not loaded when Ollama or the model is missing."""
    if not settings.ollama_enabled:
        return None, ComponentState.DISABLED
    client = OllamaClient(
        settings.ollama_url,
        settings.ollama_model,
        timeout_s=settings.ollama_timeout_s,
        keep_alive=settings.ollama_keep_alive,
        transport=transport,
    )
    try:
        if not client.has_model():
            logger.warning("Ollama has no %s (run `ollama pull %s`)", client.model, client.model)
            client.close()
            return None, ComponentState.NOT_LOADED
    except (httpx.HTTPError, ValueError):
        logger.warning("Ollama unreachable at %s; drafting without the LLM", settings.ollama_url)
        client.close()
        return None, ComponentState.NOT_LOADED
    threading.Thread(target=client.warm_up, name="llm-warm-up", daemon=True).start()
    return client, ComponentState.READY
