"""Offline staff speech-to-text with faster-whisper `small` int8 (Roadmap Step 4.1, FR-009).

The model loads once at startup from `models/whisper-small/` with `local_files_only`, so
nothing is ever fetched. Audio is decoded in memory through PyAV (wav or the browser's
webm/opus, D13) and never written anywhere by this module.
"""

from __future__ import annotations

import io
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np
import numpy.typing as npt
from av.error import FFmpegError

from backend.config import Settings
from backend.schemas.health import ComponentState
from backend.services.text_tr import normalize_tr

logger = logging.getLogger("elci.stt")

MODEL_DIR = Path("whisper-small")
SAMPLE_RATE = 16_000
BEAM_SIZE = 5
# Whisper's well-known Turkish captions for near-silence; never show them to a citizen.
HALLUCINATIONS = ("altyazı m.k", "izlediğiniz için teşekkür", "abone olmayı unutmayın")
HALLUCINATION_MAX_WORDS = 6

Samples = npt.NDArray[np.float32]


class AudioError(Exception):
    def __init__(self, code: str, message_tr: str) -> None:
        super().__init__(message_tr)
        self.code = code
        self.message_tr = message_tr


class Transcriber(Protocol):
    def transcribe(self, samples: Samples) -> str: ...


@dataclass(frozen=True)
class DecodedAudio:
    samples: Samples

    @property
    def seconds(self) -> float:
        return self.samples.size / SAMPLE_RATE


def decode(audio: bytes, *, max_seconds: float) -> DecodedAudio:
    """Mono 16 kHz float samples, or an AudioError the API turns into a 422."""
    from faster_whisper import decode_audio  # heavy import, only when audio arrives

    try:
        samples = decode_audio(io.BytesIO(audio), sampling_rate=SAMPLE_RATE)
    except (FFmpegError, ValueError, IndexError) as error:
        raise AudioError("INVALID_AUDIO", "Ses kaydı okunamadı.") from error
    decoded = DecodedAudio(np.asarray(samples, dtype=np.float32))
    if decoded.samples.size == 0:
        raise AudioError("INVALID_AUDIO", "Ses kaydı boş.")
    if decoded.seconds > max_seconds:
        raise AudioError("AUDIO_TOO_LONG", f"Kayıt en fazla {max_seconds:.0f} saniye olabilir.")
    return decoded


def clean_transcript(text: str) -> str:
    """Join-safe transcript; a known silence caption becomes empty."""
    cleaned = " ".join(text.split())
    normalized = normalize_tr(cleaned)
    is_short = len(cleaned.split()) <= HALLUCINATION_MAX_WORDS
    if is_short and any(phrase in normalized for phrase in HALLUCINATIONS):
        return ""
    return cleaned


class WhisperTranscriber:
    """faster-whisper bound to Turkish, with VAD so pauses and silence are skipped."""

    def __init__(self, model_dir: Path) -> None:
        from faster_whisper import WhisperModel

        self._model = WhisperModel(
            str(model_dir), device="cpu", compute_type="int8", local_files_only=True
        )

    def transcribe(self, samples: Samples) -> str:
        segments, _info = self._model.transcribe(
            samples,
            language="tr",
            beam_size=BEAM_SIZE,
            vad_filter=True,
            condition_on_previous_text=False,
            without_timestamps=True,
        )
        return clean_transcript(" ".join(segment.text for segment in segments))


def setup_transcriber(settings: Settings) -> tuple[WhisperTranscriber | None, ComponentState]:
    if not settings.whisper_enabled:
        return None, ComponentState.DISABLED
    model_dir = settings.models_dir / MODEL_DIR
    if not (model_dir / "model.bin").exists():
        logger.warning("whisper model missing: %s (run `make fetch-models`)", model_dir)
        return None, ComponentState.NOT_LOADED
    try:
        return WhisperTranscriber(model_dir), ComponentState.READY
    except (OSError, RuntimeError, ValueError):
        logger.exception("whisper failed to load from %s", model_dir)
        return None, ComponentState.ERROR
