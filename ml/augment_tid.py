"""Train-only TİD landmark augmentation (Roadmap Step 2.7, CLAUDE.md rule 5).

Augmentation works on `PoetPoints`, the raw image x, y of the points PoET reads, before
`points_features` normalizes them. That normalization centres each body part on every frame
and divides by a clip-wide scale, so translation and uniform scaling would have no effect;
they are deliberately left out. Only what survives the normalization is used:

- **rotation** (±10°, a tilted camera or body) and **aspect scaling** (±10% on x vs y);
  both are linear maps about the image origin, so an undetected (all-zero) part stays zero;
- **jitter** (σ = 0.002, about MediaPipe's own noise), on detected points only;
- **speed** 0.8–1.2×, **frame drop** (10%), and **crop** (up to 10% at each end).

**There is no horizontal flip.** Mirroring swaps the dominant hand and can change a sign's
meaning, so `allow_horizontal_flip=True` is refused. Use `require_train_split` before
augmenting: val and test are never augmented.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from backend.services.preprocessing import FloatArray, PoetPoints

TRAIN_SPLIT = "train"


@dataclass(frozen=True)
class AugmentConfig:
    rotate_deg: float = 10.0
    aspect: float = 0.10
    jitter: float = 0.002
    speed: tuple[float, float] = (0.8, 1.2)
    drop: float = 0.10
    crop: float = 0.10
    allow_horizontal_flip: bool = False

    def __post_init__(self) -> None:
        if self.allow_horizontal_flip:
            raise ValueError(
                "horizontal flip changes the dominant hand and can change a TİD sign's "
                "meaning; it needs per-class verification and is not supported"
            )


def require_train_split(split: str) -> None:
    if split != TRAIN_SPLIT:
        raise ValueError(f"augmentation is for the train split only, not {split!r}")


def _parts(points: PoetPoints) -> tuple[FloatArray, ...]:
    return (points.upper_body, points.face, points.right_hand, points.left_hand)


def _rebuild(parts: tuple[FloatArray, ...]) -> PoetPoints:
    upper_body, face, right_hand, left_hand = parts
    return PoetPoints(upper_body, face, right_hand, left_hand)


def _spatial(points: PoetPoints, rng: np.random.Generator, config: AugmentConfig) -> PoetPoints:
    angle = np.deg2rad(rng.uniform(-config.rotate_deg, config.rotate_deg))
    stretch = rng.uniform(1 - config.aspect, 1 + config.aspect)
    linear = np.array([[np.cos(angle), -np.sin(angle)], [np.sin(angle), np.cos(angle)]]) @ np.diag(
        [stretch, 1 / stretch]
    )

    def transform(part: FloatArray) -> FloatArray:
        detected = part.any(axis=2, keepdims=True)
        noise = rng.normal(0.0, config.jitter, part.shape) * detected
        return np.asarray(part @ linear.T + noise)

    return _rebuild(tuple(transform(part) for part in _parts(points)))


def _frame_order(frames: int, rng: np.random.Generator, config: AugmentConfig) -> NDArray[np.intp]:
    """Which original frames to keep, in order: crop, then re-time, then drop."""
    max_cut = int(frames * config.crop)
    start = int(rng.integers(0, max_cut + 1))
    end = frames - int(rng.integers(0, max_cut + 1))
    length = max(1, round((end - start) / rng.uniform(*config.speed)))
    order = np.rint(np.linspace(start, end - 1, length)).astype(np.intp)
    kept = order[rng.random(len(order)) >= config.drop]
    return kept if len(kept) > 0 else order[:1]


def augment(points: PoetPoints, rng: np.random.Generator, config: AugmentConfig) -> PoetPoints:
    """Return a new, randomly augmented copy; `points` is never modified."""
    order = _frame_order(points.frames, rng, config)
    retimed = _rebuild(tuple(part[order] for part in _parts(points)))
    return _spatial(retimed, rng, config)
