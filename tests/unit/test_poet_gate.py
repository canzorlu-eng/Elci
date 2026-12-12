"""Tests for the PoET gate's scoring (Roadmap Steps 0.4 + 1.3)."""

import numpy as np
import pytest

from backend.services.confidence_policy import Thresholds
from ml.poet_gate import score

THRESHOLDS = Thresholds(confident_min=0.75, margin_min=0.20, reject_below=0.25)
VOCAB = [1, 3]


def test_all_class_and_vocabulary_accuracy() -> None:
    logits = np.array(
        [
            [0.0, 9.0, 0.0, 1.0, 0.0],  # predicts 1 (vocab), label 1: right everywhere
            [8.0, 0.0, 0.0, 5.0, 0.0],  # label 3: wrong overall (0), right in vocab
            [0.0, 1.0, 0.0, 2.0, 7.0],  # predicts 4, label 4 is outside the vocabulary
        ]
    )
    labels = np.array([1, 3, 4])

    result = score(logits, labels, VOCAB, THRESHOLDS)

    assert result.clips == 3
    assert result.top1 == pytest.approx(2 / 3)
    assert result.top5 == pytest.approx(1.0)
    assert result.vocab_clips == 2  # only clips whose label is in the vocabulary
    assert result.vocab_top1 == pytest.approx(1.0)


def test_tier_mix_and_precision_of_confident_answers() -> None:
    logits = np.array(
        [
            [0.0, 10.0, 0.0, 0.0, 0.0],  # vocab probs ≈ [1, 0] → confident, correct
            [0.0, 0.0, 0.0, 10.0, 0.0],  # confident on 3 but label is 1 → confident, wrong
            [0.0, 1.0, 0.0, 1.2, 0.0],  # ≈ 0.45 / 0.55 → ambiguous
        ]
    )
    labels = np.array([1, 1, 3])

    result = score(logits, labels, VOCAB, THRESHOLDS)

    assert result.tiers == {"confident": 2, "ambiguous": 1, "rejected": 0}
    assert result.confident_precision == pytest.approx(0.5)


def test_no_vocabulary_clips_gives_zero_not_a_crash() -> None:
    result = score(np.zeros((1, 5)), np.array([4]), VOCAB, THRESHOLDS)

    assert result.vocab_clips == 0
    assert result.vocab_top1 == 0.0
    assert result.confident_precision == 0.0
