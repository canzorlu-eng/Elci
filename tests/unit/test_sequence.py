"""Tests for PoET-compatible sequence preparation (Roadmap Step 2.2, D17)."""

import importlib.util
import sys
import types
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import torch

from backend.services.preprocessing import FEATURE_DIM
from backend.services.sequence import SequenceConfig, prepare_sequence

POET_SRC = Path("models/poet/src")
CHECKPOINT_PREP = {
    "keypoints": FEATURE_DIM,
    "padding": "copy",
    "troncate": "downsampling",
    "arms": False,
    "cut": 1,
    "max_seq_length": 128,
    "fix_lenght": 1,
}
CONFIG = SequenceConfig.from_checkpoint(CHECKPOINT_PREP)
HAND_VALUES = 80


def _features(frames: int, handless_start: int = 0, handless_end: int = 0) -> np.ndarray:
    rng = np.random.default_rng(frames)
    features = rng.uniform(-1, 1, (frames, FEATURE_DIM)).astype(np.float32)
    features[:handless_start, -HAND_VALUES:] = 0
    if handless_end:
        features[-handless_end:, -HAND_VALUES:] = 0
    return features


def test_short_clip_is_padded_to_the_checkpoint_length() -> None:
    assert prepare_sequence(_features(40), CONFIG).shape == (128, FEATURE_DIM)


def test_long_clip_is_downsampled_to_the_checkpoint_length() -> None:
    assert prepare_sequence(_features(300), CONFIG).shape == (128, FEATURE_DIM)


def test_padding_repeats_real_frames_in_order_never_zeros() -> None:
    features = _features(10)

    prepared = prepare_sequence(features, CONFIG)

    assert prepared.any(axis=1).all()
    first_rows = [np.flatnonzero((features == row).all(axis=1))[0] for row in prepared]
    assert first_rows == sorted(first_rows)


def test_hand_less_frames_at_both_ends_are_cut() -> None:
    features = _features(60, handless_start=7, handless_end=5)

    prepared = prepare_sequence(features, CONFIG)

    assert prepared[:, -HAND_VALUES:].any(axis=1).all()


def test_input_is_not_mutated_and_output_is_deterministic() -> None:
    features = _features(200)
    before = features.copy()

    first, second = prepare_sequence(features, CONFIG), prepare_sequence(features, CONFIG)

    np.testing.assert_array_equal(features, before)
    np.testing.assert_array_equal(first, second)


@pytest.mark.parametrize(
    ("key", "value"),
    [("padding", "0"), ("troncate", "center_crop"), ("fix_lenght", 0), ("max_seq_length", 0)],
)
def test_unsupported_checkpoint_settings_fail_fast(key: str, value: object) -> None:
    with pytest.raises(ValueError, match=key):
        SequenceConfig.from_checkpoint({**CHECKPOINT_PREP, key: value})


def _poet_preprocess(monkeypatch: pytest.MonkeyPatch) -> Any:
    """PoET's model.py, with its extraction import stubbed; monkeypatch removes it after."""
    extraction = types.ModuleType("mediapipe_extraction")
    extraction.articulators_to_array = None  # type: ignore[attr-defined]  # unused in this path
    monkeypatch.setitem(sys.modules, "mediapipe_extraction", extraction)
    spec = importlib.util.spec_from_file_location("_poet_model", POET_SRC / "model.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.preprocess


@pytest.mark.skipif(not POET_SRC.exists(), reason="PoET source not fetched (models/poet/src)")
@pytest.mark.parametrize(
    ("frames", "start", "end"),
    [
        (1, 0, 0),
        (9, 0, 0),
        (40, 3, 2),
        (127, 0, 0),
        (128, 0, 0),
        (129, 0, 0),
        (200, 4, 9),
        (300, 0, 0),
    ],
)
def test_matches_poet_preprocess(
    monkeypatch: pytest.MonkeyPatch, frames: int, start: int, end: int
) -> None:
    poet_preprocess = _poet_preprocess(monkeypatch)
    features = _features(frames, handless_start=start, handless_end=end)

    reference = poet_preprocess(
        types.SimpleNamespace(**CHECKPOINT_PREP), mediapipeFeature=features.copy()
    )

    expected = reference.numpy() if isinstance(reference, torch.Tensor) else reference
    np.testing.assert_array_equal(prepare_sequence(features, CONFIG), expected)
