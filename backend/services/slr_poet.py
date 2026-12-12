"""Sign recognition with the exported PoET model (Roadmap Step 2.4, D10, D17, D18).

landmarks → `poet_features` → `prepare_sequence` → model → logits. The model scores all
226 AUTSL classes, and the logits are masked to the İBB vocabulary before softmax (D10),
so an out-of-vocabulary class is never returned. `vocab_mass` is the share of the
*unmasked* probability that fell inside the vocabulary. A low value means the model saw
some other sign, which the masked probabilities alone would hide.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import torch
from numpy.typing import NDArray

from backend.services.preprocessing import FEATURE_DIM, HolisticClip, poet_features
from backend.services.sequence import SequenceConfig, prepare_sequence

ARCHIVE_NAME = Path("poet/poet_autsl.pt2")  # relative to Settings.models_dir
SLR_ARCHIVE = Path("models") / ARCHIVE_NAME
META_FILE = "elci_meta.json"
MS_PER_SECOND = 1000.0

Model = Callable[[torch.Tensor], torch.Tensor]


@dataclass(frozen=True)
class Prediction:
    class_id: int
    probability: float


@dataclass(frozen=True)
class SlrResult:
    ranked: tuple[Prediction, ...]  # vocabulary classes only, most probable first
    vocab_mass: float
    slr_ms: float


def _softmax(logits: NDArray[np.float64]) -> NDArray[np.float64]:
    shifted = np.exp(logits - logits.max())
    result: NDArray[np.float64] = shifted / shifted.sum()
    return result


class SlrService:
    def __init__(
        self, model: Model, config: SequenceConfig, vocab_ids: Sequence[int], num_classes: int
    ) -> None:
        if not vocab_ids or any(not 0 <= c < num_classes for c in vocab_ids):
            raise ValueError(f"vocabulary class ids must lie in [0, {num_classes})")
        self._model = model
        self._config = config
        self._vocab = np.array(vocab_ids)

    def logits(self, clip: HolisticClip) -> NDArray[np.float64]:
        """Raw scores for all AUTSL classes, before the vocabulary mask (ml/live_check)."""
        sequence = prepare_sequence(poet_features(clip), self._config)
        with torch.inference_mode():
            scores: NDArray[np.float64] = (
                self._model(torch.from_numpy(sequence)[None])[0].double().numpy()
            )
        return scores

    def predict(self, clip: HolisticClip) -> SlrResult:
        started = time.perf_counter()
        logits = self.logits(clip)
        vocab_probs = _softmax(logits[self._vocab])
        order = np.argsort(-vocab_probs, kind="stable")
        ranked = tuple(Prediction(int(self._vocab[i]), float(vocab_probs[i])) for i in order)
        vocab_mass = float(_softmax(logits)[self._vocab].sum())
        elapsed = (time.perf_counter() - started) * MS_PER_SECOND
        return SlrResult(ranked=ranked, vocab_mass=vocab_mass, slr_ms=elapsed)


def load_slr(archive: Path, vocab_ids: Sequence[int]) -> SlrService:
    """Load the exported program; refuse archives built for another feature layout."""
    extra = {META_FILE: ""}
    program = torch.export.load(archive, extra_files=extra)
    meta = json.loads(extra[META_FILE])
    prep = meta["data_preprocessing"]
    if prep.get("keypoints") != FEATURE_DIM:
        raise ValueError(f"archive expects keypoints={prep.get('keypoints')}, not {FEATURE_DIM}")
    module = program.module()
    return SlrService(module, SequenceConfig.from_checkpoint(prep), vocab_ids, meta["num_classes"])
