"""Fine-tune PoET's classifier head on the İBB vocabulary (Roadmap Step 2.7, FR-005).

PoET was pre-trained on all 226 AUTSL classes. This trains only the classifier head
(optionally the last encoder layer too) on the vocabulary's train clips. It uses augmented
landmarks, class-balanced and signer-weighted sampling, and the vocabulary-masked loss that
inference uses. Early stopping watches val. The result is kept only if it beats the
pretrained model on val. Test scores both, once, for the report.

    make train-slr                # → models/poet/finetuned.pt, only if it wins on val
    make export-slr ARGS=--finetuned
"""

from __future__ import annotations

import argparse
import json
import logging
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import torch

from backend.services.municipal_catalog import load_catalog
from backend.services.poet_checkpoint import load_poet_checkpoint
from backend.services.preprocessing import PoetPoints, poet_points, points_features
from backend.services.sequence import SequenceConfig, prepare_sequence
from ml.augment_tid import AugmentConfig, augment, require_train_split
from ml.extract_landmarks import LANDMARK_DIR, load_clip, output_path
from ml.poet_local import (
    POET_CHECKPOINT,
    POET_FINETUNED,
    PoetLogits,
    build_model,
    load_poet_module,
)
from ml.samplers import balanced_sampler

logger = logging.getLogger("train_poet")
REPORT = Path("ml/reports/poet_finetune.md")
MANIFEST_DIR = Path("ml/manifests")
HEAD = ("mlp_classifier",)
LAST_ENCODER_LAYER = "transformer_encoder.layers.1"
EVAL_BATCH = 256

Model = torch.nn.Module


@dataclass(frozen=True)
class TrainConfig:
    epochs: int = 20
    batch_size: int = 64
    lr: float = 1e-3
    weight_decay: float = 1e-4
    patience: int = 4
    seed: int = 0
    unfreeze_last_layer: bool = False
    augment: AugmentConfig = field(default_factory=AugmentConfig)


@dataclass(frozen=True)
class Dataset:
    split: str
    points: tuple[PoetPoints, ...]
    classes: tuple[int, ...]
    signers: tuple[str, ...]


@dataclass(frozen=True)
class FitResult:
    best_val: float
    best_epoch: int
    history: tuple[float, ...]


class EarlyStopping:
    def __init__(self, patience: int) -> None:
        self.patience = patience
        self.best = -1.0
        self._since_best = 0

    def update(self, score: float) -> bool:
        if score > self.best:
            self.best, self._since_best = score, 0
            return True
        self._since_best += 1
        return False

    @property
    def should_stop(self) -> bool:
        return self._since_best >= self.patience


def load_split(split: str, landmark_dir: Path = LANDMARK_DIR) -> tuple[Dataset, int]:
    """The split's clips that have landmarks, plus how many are still missing."""
    samples = json.loads((MANIFEST_DIR / f"{split}.json").read_text())["samples"]
    found = [s for s in samples if output_path(landmark_dir, s["video_id"]).exists()]
    points = tuple(
        poet_points(load_clip(output_path(landmark_dir, s["video_id"]))[0]) for s in found
    )
    dataset = Dataset(
        split=split,
        points=points,
        classes=tuple(s["class_id"] for s in found),
        signers=tuple(s["signer_id"] for s in found),
    )
    return dataset, len(samples) - len(found)


def make_batch(
    points: Sequence[PoetPoints],
    sequence: SequenceConfig,
    rng: np.random.Generator | None = None,
    augment_config: AugmentConfig | None = None,
) -> torch.Tensor:
    """Model input exactly as inference builds it; augmented only when `rng` is given."""
    config = augment_config or AugmentConfig()
    chosen = [augment(p, rng, config) if rng is not None else p for p in points]
    rows = [prepare_sequence(points_features(p), sequence) for p in chosen]
    return torch.from_numpy(np.stack(rows))


def freeze_except(model: Model, trainable: Sequence[str]) -> None:
    for name, parameter in model.named_parameters():
        parameter.requires_grad = any(f".{part}." in f".{name}." for part in trainable)


def _vocab_positions(classes: torch.Tensor, vocab: Sequence[int]) -> torch.Tensor:
    lookup = {class_id: position for position, class_id in enumerate(vocab)}
    return torch.tensor([lookup[int(c)] for c in classes])


def accuracy(logits: torch.Tensor, classes: torch.Tensor, vocab: Sequence[int]) -> float:
    predicted = logits[:, list(vocab)].argmax(dim=1)
    return float((predicted == _vocab_positions(classes, vocab)).float().mean())


def evaluate(model: Model, data: Dataset, vocab: Sequence[int], sequence: SequenceConfig) -> float:
    model.eval()
    logits = []
    with torch.inference_mode():
        for start in range(0, len(data.points), EVAL_BATCH):
            logits.append(model(make_batch(data.points[start : start + EVAL_BATCH], sequence)))
    return accuracy(torch.cat(logits), torch.tensor(data.classes), vocab)


def _train_epoch(
    model: Model,
    data: Dataset,
    vocab: Sequence[int],
    sequence: SequenceConfig,
    config: TrainConfig,
    optimizer: torch.optim.Optimizer,
    rng: np.random.Generator,
    generator: torch.Generator,
) -> None:
    sampler = balanced_sampler(data.classes, data.signers, generator=generator)
    order = list(sampler)
    model.train()
    for start in range(0, len(order), config.batch_size):
        indices = order[start : start + config.batch_size]
        batch = make_batch([data.points[i] for i in indices], sequence, rng, config.augment)
        targets = _vocab_positions(torch.tensor([data.classes[i] for i in indices]), vocab)
        loss = torch.nn.functional.cross_entropy(model(batch)[:, list(vocab)], targets)
        optimizer.zero_grad()
        loss.backward()  # type: ignore[no-untyped-call]  # torch ships it untyped
        optimizer.step()


def fit(
    model: Model,
    train: Dataset,
    val: Dataset,
    vocab: Sequence[int],
    sequence: SequenceConfig,
    config: TrainConfig,
) -> FitResult:
    """Train in place; on return `model` holds the best-on-val weights."""
    require_train_split(train.split)
    rng = np.random.default_rng(config.seed)
    generator = torch.Generator().manual_seed(config.seed)
    torch.manual_seed(config.seed)
    freeze_except(model, HEAD + ((LAST_ENCODER_LAYER,) if config.unfreeze_last_layer else ()))
    trainable = [p for p in model.parameters() if p.requires_grad]
    optimizer = torch.optim.AdamW(trainable, lr=config.lr, weight_decay=config.weight_decay)
    stopper = EarlyStopping(config.patience)
    best_state: dict[str, Any] = {}
    best_epoch, history = 0, []
    for epoch in range(1, config.epochs + 1):
        _train_epoch(model, train, vocab, sequence, config, optimizer, rng, generator)
        score = evaluate(model, val, vocab, sequence)
        history.append(score)
        logger.info("epoch %d: val vocab top-1 %.4f", epoch, score)
        if stopper.update(score):
            best_epoch = epoch
            best_state = {k: v.detach().clone() for k, v in model.state_dict().items()}
        if stopper.should_stop:
            break
    model.load_state_dict(best_state)
    return FitResult(best_val=stopper.best, best_epoch=best_epoch, history=tuple(history))


@dataclass(frozen=True)
class Outcome:
    sizes: tuple[int, int, int]
    config: TrainConfig
    base_val: float
    base_test: float
    tuned_test: float
    fit: FitResult

    @property
    def is_better(self) -> bool:
        return self.fit.best_val > self.base_val


def render_report(outcome: Outcome) -> str:
    fit_result = outcome.fit
    rows = {
        "train / val / test clips": " / ".join(str(n) for n in outcome.sizes),
        "trainable": "head + last encoder layer" if outcome.config.unfreeze_last_layer else "head",
        "val vocab top-1 (pretrained → fine-tuned)": f"{outcome.base_val:.4f} → "
        f"{fit_result.best_val:.4f} (best epoch {fit_result.best_epoch})",
        "test vocab top-1 (pretrained → fine-tuned)": f"{outcome.base_test:.4f} → "
        f"{outcome.tuned_test:.4f}",
        "kept": f"yes, {POET_FINETUNED}" if outcome.is_better else "no (pretrained wins on val)",
        "val history": ", ".join(f"{score:.4f}" for score in fit_result.history),
    }
    lines = ["# PoET head fine-tune (Roadmap Step 2.7)", "", "| | value |", "|---|---|"]
    return "\n".join([*lines, *(f"| {key} | {value} |" for key, value in rows.items())]) + "\n"


def _load_splits() -> tuple[Dataset, Dataset, Dataset]:
    loaded = {name: load_split(name) for name in ("train", "val", "test")}
    for name, (data, missing) in loaded.items():
        logger.info("%s: %d clips (%d without landmarks yet)", name, len(data.points), missing)
    return loaded["train"][0], loaded["val"][0], loaded["test"][0]


def main(argv: Sequence[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--epochs", type=int, default=TrainConfig.epochs)
    parser.add_argument("--unfreeze-last-layer", action="store_true")
    args = parser.parse_args(argv)
    config = TrainConfig(epochs=args.epochs, unfreeze_last_layer=args.unfreeze_last_layer)

    checkpoint = load_poet_checkpoint(POET_CHECKPOINT)
    sequence = SequenceConfig.from_checkpoint(checkpoint["data_preprocessing"])
    vocab = load_catalog(Path("data")).class_ids
    train, val, test = _load_splits()
    model = PoetLogits(build_model(load_poet_module(), checkpoint))
    base_val, base_test = (evaluate(model, data, vocab, sequence) for data in (val, test))
    fit_result = fit(model, train, val, vocab, sequence, config)
    outcome = Outcome(
        sizes=(len(train.points), len(val.points), len(test.points)),
        config=config,
        base_val=base_val,
        base_test=base_test,
        tuned_test=evaluate(model, test, vocab, sequence),
        fit=fit_result,
    )
    if outcome.is_better:
        POET_FINETUNED.parent.mkdir(parents=True, exist_ok=True)
        torch.save({"model_state_dict": model.model.state_dict()}, POET_FINETUNED)
    REPORT.write_text(render_report(outcome))
    logger.info("%s", render_report(outcome))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
