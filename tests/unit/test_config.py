"""Unit tests for runtime settings validation (Roadmap D9)."""

import pytest
from pydantic import ValidationError

from backend.config import Settings


def test_default_confidence_thresholds_match_policy() -> None:
    settings = Settings(_env_file=None)

    assert settings.slr_confident_min == 0.75
    assert settings.slr_margin_min == 0.20
    assert settings.slr_reject_below == 0.25
    assert settings.slr_vocab_mass_min == 0.10


def test_thresholds_are_read_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SLR_CONFIDENT_MIN", "0.8")

    settings = Settings(_env_file=None)

    assert settings.slr_confident_min == 0.8


def test_reject_threshold_must_be_below_confident_threshold() -> None:
    with pytest.raises(ValidationError, match="slr_reject_below"):
        Settings(_env_file=None, slr_reject_below=0.8, slr_confident_min=0.75)


@pytest.mark.parametrize("value", [-0.1, 1.5])
def test_thresholds_must_be_probabilities(value: float) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, slr_margin_min=value)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, slr_vocab_mass_min=value)
