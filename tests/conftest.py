"""Fixtures shared by unit and integration tests."""

import io
import wave
from collections.abc import Callable
from typing import TypeVar

import numpy as np
import pytest
from pydantic import BaseModel

from backend.services.llm_ollama import LlmOutcome

WavMaker = Callable[..., bytes]
T = TypeVar("T", bound=BaseModel)
LLM_MS = 812.5


def _wav_bytes(seconds: float, rate: int = 44_100, channels: int = 2) -> bytes:
    """A quiet 440 Hz tone as 16-bit PCM WAV, the way a browser or a phone might record it."""
    t = np.arange(int(seconds * rate)) / rate
    tone = (0.1 * np.sin(2 * np.pi * 440 * t) * 32767).astype(np.int16)
    frames = np.repeat(tone[:, None], channels, axis=1).tobytes()
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setnchannels(channels)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(frames)
    return buffer.getvalue()


@pytest.fixture
def wav() -> WavMaker:
    return _wav_bytes


class FakeLlm:
    """Scripted local LLM: answers `payload` in the requested schema, or fails with `error`."""

    def __init__(self, payload: dict[str, object] | None = None, error: str = "timeout") -> None:
        self.payload = payload
        self.error = error
        self.prompts: list[str] = []

    def generate(self, system: str, prompt: str, schema: type[T]) -> LlmOutcome[T]:
        self.prompts.append(prompt)
        if self.payload is None:
            return LlmOutcome(value=None, llm_ms=LLM_MS, error=self.error)
        return LlmOutcome(value=schema.model_validate(self.payload), llm_ms=LLM_MS)


@pytest.fixture
def fake_llm() -> type[FakeLlm]:
    return FakeLlm
