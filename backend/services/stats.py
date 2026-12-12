"""Statistics shared by the dashboard API and the evaluation suite (Roadmap Steps 5.1–5.2)."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from scipy.stats import binomtest

from backend.schemas.metrics import LatencySummary, Rate

CONFIDENCE = 0.95
P50, P95 = 50, 95


def wilson(successes: int, n: int) -> Rate:
    """A proportion with its 95% Wilson interval; nothing observed means total uncertainty."""
    if n == 0:
        return Rate(value=0.0, ci=(0.0, 1.0), n=0)
    interval = binomtest(successes, n).proportion_ci(confidence_level=CONFIDENCE, method="wilson")
    return Rate(value=successes / n, ci=(float(interval.low), float(interval.high)), n=n)


def summarize_latency(values: Sequence[float]) -> LatencySummary | None:
    if not values:
        return None
    p50, p95 = np.percentile(np.asarray(values, dtype=float), [P50, P95])
    return LatencySummary(n=len(values), p50=round(float(p50), 1), p95=round(float(p95), 1))
