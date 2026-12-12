"""3-tier confidence policy for sign recognition (FR-004, AC-002, CLAUDE.md rule 4).

* confident — top-1 ≥ confident_min **and** top-1 − top-2 ≥ margin_min: answer directly;
* rejected  — top-1 < reject_below: never guess, offer retry / text / interpreter;
* ambiguous — everything in between: show the Top-3 and let the citizen choose.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

# Probabilities come out of a softmax in float32; without a tolerance, a margin that is
# exactly at the threshold on paper (0.95 - 0.75) can land just below it.
FLOAT_TOLERANCE = 1e-9


class Decision(StrEnum):
    CONFIDENT = "confident"
    AMBIGUOUS = "ambiguous"
    REJECTED = "rejected"


@dataclass(frozen=True)
class Thresholds:
    confident_min: float
    margin_min: float
    reject_below: float


def decide(probabilities: Sequence[float], thresholds: Thresholds) -> Decision:
    if not probabilities or any(not 0.0 <= p <= 1.0 for p in probabilities):
        raise ValueError("probabilities must be a non-empty sequence of values in [0, 1]")
    top1, top2 = [*sorted(probabilities, reverse=True), 0.0][:2]
    if top1 < thresholds.reject_below - FLOAT_TOLERANCE:
        return Decision.REJECTED
    is_sure = top1 >= thresholds.confident_min - FLOAT_TOLERANCE
    is_clear = top1 - top2 >= thresholds.margin_min - FLOAT_TOLERANCE
    return Decision.CONFIDENT if is_sure and is_clear else Decision.AMBIGUOUS
