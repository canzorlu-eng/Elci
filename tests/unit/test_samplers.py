"""Tests for class-balanced sampling (Roadmap Step 2.7)."""

from collections import Counter

import numpy as np
import pytest
import torch

from ml.samplers import balanced_sampler, balanced_weights


def _labels(counts: dict[int, int]) -> list[int]:
    return [label for label, count in counts.items() for _ in range(count)]


def test_rare_and_common_classes_get_equal_expected_share() -> None:
    classes = _labels({0: 1000, 1: 100})
    signers = ["s1"] * len(classes)

    weights = balanced_weights(classes, signers)

    share = {c: weights[np.array(classes) == c].sum() for c in (0, 1)}
    assert share[0] == pytest.approx(share[1])


def test_signer_weighting_favours_underrepresented_signers_within_a_class() -> None:
    classes = [0] * 10
    signers = ["busy"] * 8 + ["rare"] * 2

    weights = balanced_weights(classes, signers)

    assert weights[-1] > weights[0]
    assert weights.sum() == pytest.approx(1.0)


def test_signer_weighting_never_changes_class_shares() -> None:
    classes = [0] * 6 + [1] * 4
    signers = ["a", "a", "a", "a", "a", "b", "a", "b", "b", "b"]

    weights = balanced_weights(classes, signers, signer_alpha=1.0)

    assert weights[:6].sum() == pytest.approx(weights[6:].sum())


def test_sampler_draws_classes_roughly_equally() -> None:
    classes = _labels({0: 1000, 1: 100})
    sampler = balanced_sampler(
        classes, ["s"] * len(classes), generator=torch.Generator().manual_seed(0)
    )

    drawn = Counter(classes[i] for i in sampler)

    assert len(list(sampler)) == len(classes)
    assert 0.45 < drawn[1] / len(classes) < 0.55


def test_mismatched_inputs_are_refused() -> None:
    with pytest.raises(ValueError):
        balanced_weights([0, 1], ["s"])
    with pytest.raises(ValueError):
        balanced_weights([], [])
