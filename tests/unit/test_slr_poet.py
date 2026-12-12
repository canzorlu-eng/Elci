"""Tests for the SLR service (Roadmap Step 2.4, D10)."""

import json
from pathlib import Path

import numpy as np
import pytest
import torch

from backend.services.preprocessing import FEATURE_DIM, HolisticClip
from backend.services.sequence import SequenceConfig
from backend.services.slr_poet import META_FILE, SlrService, load_slr

NUM_CLASSES = 6
VOCAB = (1, 3, 4, 5)
CONFIG = SequenceConfig(max_length=8, cut=True)
PREP = {
    "keypoints": FEATURE_DIM,
    "padding": "copy",
    "troncate": "downsampling",
    "cut": 1,
    "max_seq_length": 8,
    "fix_lenght": 1,
}


def _clip(frames: int = 5) -> HolisticClip:
    rng = np.random.default_rng(1)
    return HolisticClip(
        pose=rng.random((frames, 33, 2)),
        face=rng.random((frames, 478, 2)),
        right_hand=rng.random((frames, 21, 2)),
        left_hand=rng.random((frames, 21, 2)),
    )


def _fixed_model(logits: list[float]) -> SlrService:
    calls: list[tuple[int, ...]] = []

    def model(x: torch.Tensor) -> torch.Tensor:
        calls.append(tuple(x.shape))
        return torch.tensor([logits])

    service = SlrService(model, CONFIG, VOCAB, NUM_CLASSES)
    service.calls = calls  # type: ignore[attr-defined]
    return service


def test_model_receives_one_prepared_sequence() -> None:
    service = _fixed_model([0.0] * NUM_CLASSES)

    service.predict(_clip())

    assert service.calls == [(1, 8, FEATURE_DIM)]  # type: ignore[attr-defined]


def test_out_of_vocabulary_classes_are_never_returned() -> None:
    # class 0 and 2 dominate the raw logits but are not in the vocabulary
    result = _fixed_model([9.0, 1.0, 9.0, 3.0, 2.0, 0.0]).predict(_clip())

    assert {p.class_id for p in result.ranked} <= set(VOCAB)
    assert [p.class_id for p in result.ranked] == [3, 4, 1, 5]


def test_vocabulary_probabilities_are_renormalized() -> None:
    result = _fixed_model([9.0, 1.0, 9.0, 3.0, 2.0, 0.0]).predict(_clip())

    assert sum(p.probability for p in result.ranked) == pytest.approx(1.0)
    assert result.ranked[0].probability > result.ranked[1].probability


def test_vocabulary_mass_shows_how_much_the_model_believed_in_the_vocabulary() -> None:
    inside = _fixed_model([0.0, 9.0, 0.0, 0.0, 0.0, 0.0]).predict(_clip())
    outside = _fixed_model([9.0, 0.0, 0.0, 0.0, 0.0, 0.0]).predict(_clip())

    assert inside.vocab_mass > 0.99
    assert outside.vocab_mass < 0.01


def test_latency_is_measured() -> None:
    assert _fixed_model([0.0] * NUM_CLASSES).predict(_clip()).slr_ms >= 0


def test_vocabulary_outside_the_model_is_refused() -> None:
    with pytest.raises(ValueError, match="vocabulary"):
        SlrService(lambda x: x, CONFIG, (1, NUM_CLASSES), NUM_CLASSES)


class _Toy(torch.nn.Module):
    def __init__(self) -> None:
        super().__init__()
        self.head = torch.nn.Linear(FEATURE_DIM, NUM_CLASSES)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        logits: torch.Tensor = self.head(x.mean(dim=1))
        return logits


def _export_toy(path: Path, prep: dict[str, object]) -> None:
    program = torch.export.export(_Toy().eval(), (torch.zeros(1, 8, FEATURE_DIM),))
    meta = {"num_classes": NUM_CLASSES, "data_preprocessing": prep}
    torch.export.save(program, path, extra_files={META_FILE: json.dumps(meta)})


def test_exported_archive_loads_and_predicts(tmp_path: Path) -> None:
    archive = tmp_path / "toy.pt2"
    _export_toy(archive, PREP)

    service = load_slr(archive, VOCAB)
    result = service.predict(_clip())

    assert len(result.ranked) == len(VOCAB)


def test_archive_built_for_other_features_is_refused(tmp_path: Path) -> None:
    archive = tmp_path / "toy.pt2"
    _export_toy(archive, {**PREP, "keypoints": 194})

    with pytest.raises(ValueError, match="keypoints"):
        load_slr(archive, VOCAB)
