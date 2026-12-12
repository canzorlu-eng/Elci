"""Tests for train-only TİD landmark augmentation (Roadmap Step 2.7, CLAUDE.md rule 5)."""

import numpy as np
import pytest

from backend.services.preprocessing import PoetPoints
from ml.augment_tid import AugmentConfig, augment, require_train_split

FRAMES = 40


def _points(frames: int = FRAMES, *, left_hand: bool = True) -> PoetPoints:
    rng = np.random.default_rng(3)
    right = rng.uniform(0.15, 0.35, (frames, 21, 2))  # signer's right hand: image left
    left = rng.uniform(0.65, 0.85, (frames, 21, 2)) if left_hand else np.zeros((frames, 21, 2))
    return PoetPoints(
        upper_body=rng.uniform(0.2, 0.8, (frames, 12, 2)),
        face=rng.uniform(0.4, 0.6, (frames, 43, 2)),
        right_hand=right,
        left_hand=left,
    )


def test_horizontal_flip_cannot_be_enabled() -> None:
    with pytest.raises(ValueError, match="flip"):
        AugmentConfig(allow_horizontal_flip=True)


@pytest.mark.parametrize("seed", range(25))
def test_hands_never_swap_sides(seed: int) -> None:
    augmented = augment(_points(), np.random.default_rng(seed), AugmentConfig())

    right_x = augmented.right_hand[..., 0].mean()
    left_x = augmented.left_hand[..., 0].mean()
    assert right_x < left_x  # a mirror would put the dominant hand on the other side


@pytest.mark.parametrize("seed", range(10))
def test_undetected_parts_stay_undetected(seed: int) -> None:
    augmented = augment(_points(left_hand=False), np.random.default_rng(seed), AugmentConfig())

    assert not augmented.left_hand.any()
    assert augmented.right_hand.any(axis=(1, 2)).all()


@pytest.mark.parametrize("seed", range(10))
def test_point_layout_is_preserved_and_length_stays_near_the_original(seed: int) -> None:
    original = _points()

    augmented = augment(original, np.random.default_rng(seed), AugmentConfig())

    assert augmented.upper_body.shape[1:] == (12, 2)
    assert augmented.face.shape[1:] == (43, 2)
    assert augmented.right_hand.shape[1:] == (21, 2)
    assert FRAMES * 0.5 <= augmented.frames <= FRAMES * 1.3


def test_input_is_not_mutated_and_seeds_are_reproducible() -> None:
    original = _points()
    before = original.right_hand.copy()

    first = augment(original, np.random.default_rng(1), AugmentConfig())
    second = augment(original, np.random.default_rng(1), AugmentConfig())

    np.testing.assert_array_equal(original.right_hand, before)
    np.testing.assert_array_equal(first.right_hand, second.right_hand)
    assert not np.array_equal(first.right_hand[: original.frames], before[: first.frames])


def test_single_frame_clips_survive() -> None:
    augmented = augment(_points(frames=1), np.random.default_rng(0), AugmentConfig())

    assert augmented.frames >= 1


@pytest.mark.parametrize("split", ["val", "test"])
def test_augmentation_refuses_held_out_splits(split: str) -> None:
    with pytest.raises(ValueError, match="train"):
        require_train_split(split)


def test_augmentation_accepts_the_train_split() -> None:
    require_train_split("train")
