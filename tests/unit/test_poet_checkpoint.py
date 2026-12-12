"""Tests for safe PoET checkpoint loading (Roadmap D18)."""

import pickle
from pathlib import Path

import numpy as np
import pytest
import torch

from backend.services.poet_checkpoint import load_poet_checkpoint
from backend.services.preprocessing import FEATURE_DIM

POET_CHECKPOINT = Path("models/poet/AUTSL/AUTSL_PoET.pth")


class _Smuggled:
    """Any class outside the allowlist; real attacks use __reduce__ to run code on load."""


def _minimal(**extra: object) -> dict[str, object]:
    return {
        "num_classes": 2,
        "data_preprocessing": {"keypoints": FEATURE_DIM, "lr": np.float64(0.1)},
        "model_parameters": {},
        "model_state_dict": {"w": torch.zeros(2)},
        **extra,
    }


def test_allowlisted_numpy_scalars_load(tmp_path: Path) -> None:
    path = tmp_path / "ok.pth"
    torch.save(_minimal(), path)

    checkpoint = load_poet_checkpoint(path)

    assert checkpoint["data_preprocessing"]["lr"] == pytest.approx(0.1)


def test_checkpoint_with_any_other_global_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "evil.pth"
    torch.save(_minimal(payload=_Smuggled()), path)

    with pytest.raises(pickle.UnpicklingError):
        load_poet_checkpoint(path)


def test_file_without_poet_keys_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "other.pth"
    torch.save({"state": torch.zeros(1)}, path)

    with pytest.raises(ValueError, match="not a PoET checkpoint"):
        load_poet_checkpoint(path)


@pytest.mark.skipif(not POET_CHECKPOINT.exists(), reason="PoET weights not fetched")
def test_real_checkpoint_expects_our_feature_size() -> None:
    checkpoint = load_poet_checkpoint(POET_CHECKPOINT)

    assert checkpoint["data_preprocessing"]["keypoints"] == FEATURE_DIM
    assert checkpoint["model_state_dict"]["embedding.0.weight"].shape[1] == FEATURE_DIM
