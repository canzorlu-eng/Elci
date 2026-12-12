"""PoET-compatible sequence preparation (Roadmap Step 2.2, D17).

Reproduces PoET's eval-mode `preprocess` for the settings its AUTSL checkpoint uses, and
is tested for exact equality against PoET's own function:

1. **cut** — drop leading/trailing frames with fewer than 10 non-zero hand values, unless
   that would leave five frames or fewer;
2. **pad (copy)** — a short clip repeats its frames, centre-out, to reach the length;
   frames keep their order and no zero frames are added;
3. **truncate (downsampling)** — a long clip drops every other frame, repeatedly. The last
   round takes frames alternately from the left and right of that round's candidates.

Any other checkpoint setting is refused at load time rather than silently mishandled.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

HAND_VALUES = 80  # the last 80 feature columns are both hands (x, y × 20 points × 2)
MIN_HAND_VALUES = 10
MIN_KEPT_FRAMES = 5


@dataclass(frozen=True)
class SequenceConfig:
    max_length: int
    cut: bool

    @classmethod
    def from_checkpoint(cls, prep: Mapping[str, object]) -> SequenceConfig:
        required = {"fix_lenght": 1, "padding": "copy", "troncate": "downsampling"}
        for key, supported in required.items():
            if prep.get(key) != supported:
                raise ValueError(f"unsupported {key}={prep.get(key)!r}; expected {supported!r}")
        max_length = prep.get("max_seq_length")
        if not isinstance(max_length, int) or max_length < 1:
            raise ValueError(f"unsupported max_seq_length={max_length!r}")
        return cls(max_length=max_length, cut=prep.get("cut") == 1)


def _cut(features: NDArray[np.float32]) -> NDArray[np.float32]:
    has_hands = np.count_nonzero(features[:, -HAND_VALUES:], axis=1) >= MIN_HAND_VALUES
    frames = len(features)
    start = int(np.argmax(has_hands)) if has_hands.any() else frames
    end = int(np.argmax(has_hands[::-1])) if has_hands.any() else frames
    if start < frames - MIN_KEPT_FRAMES:
        return features[start : frames - end]
    return features


def _centre_out(length: int) -> list[int]:
    centre = length // 2
    order = [centre]
    for step in range(1, centre + 1):
        order.append(centre - step)
        if centre + step < length:
            order.append(centre + step)
    return order


def _pad_copy(features: NDArray[np.float32], target: int) -> NDArray[np.float32]:
    order = _centre_out(len(features))
    missing = target - len(features)
    extra = order * (missing // len(order)) + order[: missing % len(order)]
    repeats = 1 + np.bincount(extra, minlength=len(features))
    return np.repeat(features, repeats, axis=0)


def _downsample(features: NDArray[np.float32], target: int) -> NDArray[np.float32]:
    keep = list(range(len(features)))
    to_drop = len(features) - target
    while to_drop > 0:
        candidates = keep[::2]
        if len(candidates) <= to_drop:
            removed = set(candidates)
            to_drop -= len(candidates)
        else:
            left = candidates[: (to_drop + 1) // 2]
            right = candidates[len(candidates) - to_drop // 2 :]
            removed = set(left) | set(right)
            to_drop = 0
        keep = [index for index in keep if index not in removed]
    return features[keep]


def prepare_sequence(features: NDArray[np.floating], config: SequenceConfig) -> NDArray[np.float32]:
    """(frames, F) features → a new (max_length, F) float32 array for the model."""
    prepared = np.asarray(features, dtype=np.float32)
    if config.cut:
        prepared = _cut(prepared)
    if len(prepared) < config.max_length:
        prepared = _pad_copy(prepared, config.max_length)
    elif len(prepared) > config.max_length:
        prepared = _downsample(prepared, config.max_length)
    return np.array(prepared, dtype=np.float32)
