"""Audio decoding, transcript cleanup and STT setup (Roadmap Step 4.1, D13)."""

from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest

from backend.config import Settings
from backend.schemas.health import ComponentState
from backend.services.stt_whisper import (
    MODEL_DIR,
    SAMPLE_RATE,
    AudioError,
    clean_transcript,
    decode,
    setup_transcriber,
)

WHISPER_DIR = Path("models") / MODEL_DIR
REAL_SPEECH = Path("tests/fixtures/audio/staff_reply_tr.wav")  # optional, gitignored
Wav = Callable[..., bytes]
LONG_REPLY = "Büroya gidin, izlediğiniz için teşekkür ederim ama önce kimliğinizi alın."


def test_decoding_resamples_to_mono_16k(wav: Wav) -> None:
    decoded = decode(wav(1.5), max_seconds=30)

    assert decoded.samples.dtype == np.float32
    assert decoded.samples.ndim == 1
    assert decoded.seconds == pytest.approx(1.5, abs=0.05)
    assert decoded.samples.size == pytest.approx(1.5 * SAMPLE_RATE, rel=0.01)


def test_a_recording_over_the_cap_is_refused(wav: Wav) -> None:
    with pytest.raises(AudioError) as caught:
        decode(wav(3.0, rate=8_000, channels=1), max_seconds=2)

    assert caught.value.code == "AUDIO_TOO_LONG"


@pytest.mark.parametrize("payload", [b"", b"not audio at all", b"RIFF\x00\x00\x00\x00WAVE"])
def test_bytes_that_are_not_audio_are_refused(payload: bytes) -> None:
    with pytest.raises(AudioError) as caught:
        decode(payload, max_seconds=30)

    assert caught.value.code == "INVALID_AUDIO"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("  Bölgenizde   arıza var. ", "Bölgenizde arıza var."),
        ("Altyazı M.K.", ""),
        ("İzlediğiniz için teşekkür ederim.", ""),
        # Inside a real reply the phrase is kept: only a near-silent caption is dropped.
        (LONG_REPLY, LONG_REPLY),
    ],
)
def test_silence_captions_are_dropped(raw: str, expected: str) -> None:
    assert clean_transcript(raw) == expected


def test_setup_reports_disabled_and_missing_models(tmp_path: Path) -> None:
    disabled = Settings(models_dir=tmp_path, whisper_enabled=False)
    missing = Settings(models_dir=tmp_path)

    assert setup_transcriber(disabled) == (None, ComponentState.DISABLED)
    assert setup_transcriber(missing) == (None, ComponentState.NOT_LOADED)


@pytest.mark.slow
@pytest.mark.skipif(not (WHISPER_DIR / "model.bin").exists(), reason="whisper-small not fetched")
def test_real_model_loads_offline_and_hears_nothing_in_a_tone(wav: Wav) -> None:
    transcriber, state = setup_transcriber(Settings())

    assert state == ComponentState.READY
    assert transcriber is not None
    assert transcriber.transcribe(decode(wav(2.0), max_seconds=30).samples) == ""


@pytest.mark.slow
@pytest.mark.skipif(not REAL_SPEECH.exists(), reason="no recorded Turkish reply in fixtures")
def test_real_model_transcribes_a_recorded_turkish_reply() -> None:
    transcriber, _ = setup_transcriber(Settings())
    assert transcriber is not None

    text = transcriber.transcribe(decode(REAL_SPEECH.read_bytes(), max_seconds=30).samples)

    assert "arıza" in text.lower()
