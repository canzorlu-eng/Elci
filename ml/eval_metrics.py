"""Metric helpers for the evaluation suite (Roadmap Step 5.1).

Intervals come from SciPy (Wilson for proportions, in `backend/services/stats.py`, and the
percentile bootstrap for anything else); F1 and confusion matrices from scikit-learn. This
module only adapts them to the snapshot schema in `backend/schemas/metrics.py`.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

import numpy as np
from numpy.typing import NDArray
from scipy.stats import bootstrap
from sklearn.metrics import confusion_matrix, f1_score

from backend.schemas.metrics import CoveragePoint
from backend.services.stats import CONFIDENCE

RESAMPLES = 1000
MIN_RESAMPLED = 2


def bootstrap_ci(
    statistic: Callable[[NDArray[np.intp]], float], n: int, seed: int = 0
) -> tuple[float, float]:
    """95% percentile interval of `statistic` over resampled row indices 0..n-1."""
    if n < MIN_RESAMPLED:  # one observation has no spread to resample
        value = statistic(np.arange(n))
        return (value, value)
    result = bootstrap(
        (np.arange(n),),
        lambda idx: statistic(np.asarray(idx, dtype=np.intp)),
        n_resamples=RESAMPLES,
        confidence_level=CONFIDENCE,
        method="percentile",
        vectorized=False,
        rng=np.random.default_rng(seed),
    )
    low, high = result.confidence_interval
    if np.isnan(low) or np.isnan(high):  # every resample gave the same value
        value = statistic(np.arange(n))
        return (value, value)
    return (float(low), float(high))


def top_k_accuracy(ranked: NDArray[np.integer], labels: NDArray[np.integer], k: int) -> float:
    return float((ranked[:, :k] == labels[:, None]).any(axis=1).mean())


def recall_at_k(rankings: Sequence[Sequence[str]], expected: Sequence[str], k: int) -> float:
    hits = [want in ranking[:k] for ranking, want in zip(rankings, expected, strict=True)]
    return sum(hits) / len(hits)


def mrr_at_k(rankings: Sequence[Sequence[str]], expected: Sequence[str], k: int) -> float:
    reciprocal = [
        1 / (list(ranking[:k]).index(want) + 1) if want in ranking[:k] else 0.0
        for ranking, want in zip(rankings, expected, strict=True)
    ]
    return sum(reciprocal) / len(reciprocal)


def macro_f1(truth: Sequence[str], predicted: Sequence[str]) -> float:
    return float(f1_score(list(truth), list(predicted), average="macro", zero_division=0))


def confusion(
    truth: Sequence[str], predicted: Sequence[str], labels: Sequence[str]
) -> list[list[int]]:
    matrix = confusion_matrix(list(truth), list(predicted), labels=list(labels))
    return [[int(cell) for cell in row] for row in matrix]


def per_class_recall(matrix: Sequence[Sequence[int]]) -> list[float]:
    return [row[i] / sum(row) if sum(row) else 0.0 for i, row in enumerate(matrix)]


def coverage_curve(
    confidence: Sequence[float], correct: Sequence[bool], thresholds: Sequence[float]
) -> list[CoveragePoint]:
    """Answer only when top-1 confidence ≥ threshold: what share is answered, how well."""
    scores = np.asarray(confidence, dtype=float)
    right = np.asarray(correct, dtype=bool)
    points = []
    for threshold in thresholds:
        answered = scores >= threshold
        accuracy = float(right[answered].mean()) if answered.any() else None
        points.append(
            CoveragePoint(threshold=threshold, coverage=float(answered.mean()), accuracy=accuracy)
        )
    return points
