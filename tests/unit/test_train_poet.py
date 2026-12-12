"""Tests for the PoET head fine-tune (Roadmap Step 2.7)."""

import numpy as np
import pytest
import torch

from backend.services.preprocessing import FEATURE_DIM, PoetPoints
from backend.services.sequence import SequenceConfig
from ml.train_poet import (
    Dataset,
    EarlyStopping,
    FitResult,
    Outcome,
    TrainConfig,
    accuracy,
    fit,
    freeze_except,
    make_batch,
    render_report,
)

VOCAB = (2, 5)
SEQUENCE = SequenceConfig(max_length=8, cut=False)


def _points(frames: int, offset: float) -> PoetPoints:
    rng = np.random.default_rng(frames)
    return PoetPoints(
        upper_body=rng.random((frames, 12, 2)) + offset,
        face=rng.random((frames, 43, 2)),
        right_hand=rng.random((frames, 21, 2)) * (1 + offset),
        left_hand=rng.random((frames, 21, 2)),
    )


def _dataset(split: str, size: int = 8) -> Dataset:
    return Dataset(
        split=split,
        points=tuple(_points(5 + i, offset=i % 2) for i in range(size)),
        classes=tuple(VOCAB[i % 2] for i in range(size)),
        signers=tuple(f"s{i % 3}" for i in range(size)),
    )


class _Toy(torch.nn.Module):
    def __init__(self) -> None:
        super().__init__()
        self.encoder = torch.nn.Linear(FEATURE_DIM, 4)
        self.mlp_classifier = torch.nn.Linear(4, 6)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        out: torch.Tensor = self.mlp_classifier(self.encoder(x).mean(dim=1))
        return out


def test_batch_is_prepared_like_inference() -> None:
    batch = make_batch(_dataset("val").points[:3], SEQUENCE)

    assert batch.shape == (3, 8, FEATURE_DIM)
    assert batch.dtype == torch.float32


def test_batch_augments_only_when_given_a_generator() -> None:
    points = _dataset("train").points[:2]

    plain = make_batch(points, SEQUENCE)
    again = make_batch(points, SEQUENCE)
    augmented = make_batch(points, SEQUENCE, rng=np.random.default_rng(0))

    assert torch.equal(plain, again)
    assert not torch.equal(plain, augmented)


def test_freeze_except_leaves_only_the_head_trainable() -> None:
    model = _Toy()

    freeze_except(model, ("mlp_classifier",))

    trainable = {name for name, p in model.named_parameters() if p.requires_grad}
    assert trainable == {"mlp_classifier.weight", "mlp_classifier.bias"}


def test_accuracy_is_computed_over_the_vocabulary_only() -> None:
    logits = torch.tensor([[9.0, 0, 1, 0, 0, 2], [9.0, 0, 3, 0, 0, 1]])

    assert accuracy(logits, torch.tensor([5, 5]), VOCAB) == pytest.approx(0.5)


def test_early_stopping_keeps_the_best_and_stops_after_patience() -> None:
    stopper = EarlyStopping(patience=2)

    improved = [stopper.update(score) for score in (0.5, 0.7, 0.6, 0.65)]

    assert improved == [True, True, False, False]
    assert stopper.best == pytest.approx(0.7)
    assert stopper.should_stop


def test_fit_trains_the_head_and_reports_the_best_val_score() -> None:
    model = _Toy()
    encoder_before = model.encoder.weight.detach().clone()
    head_before = model.mlp_classifier.weight.detach().clone()
    config = TrainConfig(epochs=3, batch_size=4, patience=5, seed=0)

    result = fit(model, _dataset("train"), _dataset("val"), VOCAB, SEQUENCE, config)

    assert 0.0 <= result.best_val <= 1.0
    assert 1 <= result.best_epoch <= 3
    assert torch.equal(model.encoder.weight, encoder_before)
    assert not torch.equal(model.mlp_classifier.weight, head_before)


def test_fit_refuses_to_augment_anything_but_train() -> None:
    config = TrainConfig(epochs=1, batch_size=4)

    with pytest.raises(ValueError, match="train"):
        fit(_Toy(), _dataset("val"), _dataset("val"), VOCAB, SEQUENCE, config)


def test_report_keeps_the_pretrained_model_unless_fine_tuning_wins_on_val() -> None:
    fitted = FitResult(best_val=0.93, best_epoch=2, history=(0.91, 0.93))
    lost = Outcome(
        (10, 5, 5), TrainConfig(), base_val=0.95, base_test=0.9, tuned_test=0.92, fit=fitted
    )
    won = Outcome(
        (10, 5, 5), TrainConfig(), base_val=0.90, base_test=0.9, tuned_test=0.92, fit=fitted
    )

    assert not lost.is_better
    assert "no (pretrained wins on val)" in render_report(lost)
    assert won.is_better
    assert "0.9000 → 0.9300 (best epoch 2)" in render_report(won)
