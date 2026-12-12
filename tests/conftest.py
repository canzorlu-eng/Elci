"""Fixtures shared by unit and integration tests."""

import io
import wave
from collections.abc import Callable

import numpy as np
import pytest

WavMaker = Callable[..., bytes]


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
