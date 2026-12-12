"""Class-balanced sampling with signer weighting (Roadmap Step 2.7).

Every class gets the same expected share of each epoch, whatever its clip count. Within
a class, clips from signers with fewer recordings are drawn more often (`signer_alpha`
sets how strongly: 0 = off, 1 = every signer of the class equally). The model then cannot
coast on the classes, or the signers, it sees most.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence

import numpy as np
import torch
from numpy.typing import NDArray
from torch.utils.data import WeightedRandomSampler

DEFAULT_SIGNER_ALPHA = 0.5


def balanced_weights(
    classes: Sequence[int], signers: Sequence[str], signer_alpha: float = DEFAULT_SIGNER_ALPHA
) -> NDArray[np.float64]:
    """Per-sample draw probabilities: equal per class, signer-balanced within a class."""
    if len(classes) != len(signers) or not classes:
        raise ValueError("need one signer per sample, and at least one sample")
    cells = Counter(zip(classes, signers, strict=True))
    raw = np.array([cells[(c, s)] ** -signer_alpha for c, s in zip(classes, signers, strict=True)])
    labels = np.array(classes)
    class_totals = {c: raw[labels == c].sum() for c in set(classes)}
    per_class = np.array([raw[i] / class_totals[c] for i, c in enumerate(classes)])
    weights: NDArray[np.float64] = per_class / len(class_totals)
    return weights


def balanced_sampler(
    classes: Sequence[int],
    signers: Sequence[str],
    *,
    signer_alpha: float = DEFAULT_SIGNER_ALPHA,
    generator: torch.Generator | None = None,
) -> WeightedRandomSampler:
    weights = balanced_weights(classes, signers, signer_alpha)
    return WeightedRandomSampler(
        weights.tolist(), num_samples=len(classes), replacement=True, generator=generator
    )
