"""Tests for the 3-tier confidence policy (FR-004, AC-002, CLAUDE.md rule 4)."""

import pytest

from backend.services.confidence_policy import Decision, Thresholds, decide

DEFAULT = Thresholds(confident_min=0.75, margin_min=0.20, reject_below=0.25)


@pytest.mark.parametrize(
    ("probabilities", "expected"),
    [
        ([0.91, 0.05, 0.04], Decision.CONFIDENT),
        ([0.35, 0.30, 0.18], Decision.AMBIGUOUS),  # the CLAUDE.md example
        ([0.80, 0.65, 0.01], Decision.AMBIGUOUS),  # high top-1 but no clear margin
        ([0.60, 0.20, 0.20], Decision.AMBIGUOUS),  # clear margin but top-1 not high enough
        ([0.20, 0.15, 0.10], Decision.REJECTED),
    ],
)
def test_policy_tiers(probabilities: list[float], expected: Decision) -> None:
    assert decide(probabilities, DEFAULT) is expected


def test_thresholds_are_inclusive_at_the_boundaries() -> None:
    assert decide([0.75, 0.55], DEFAULT) is Decision.CONFIDENT
    assert decide([0.25, 0.20], DEFAULT) is Decision.AMBIGUOUS


def test_margin_boundary_survives_float_rounding() -> None:
    # 0.95 - 0.75 == 0.19999999999999996 in binary floating point
    assert decide([0.95, 0.75], DEFAULT) is Decision.CONFIDENT


def test_order_of_probabilities_does_not_matter() -> None:
    assert decide([0.04, 0.91, 0.05], DEFAULT) is Decision.CONFIDENT


def test_single_candidate_has_full_margin() -> None:
    assert decide([0.80], DEFAULT) is Decision.CONFIDENT


@pytest.mark.parametrize("bad", [[], [1.2, 0.1], [-0.1, 0.5]])
def test_invalid_probabilities_are_rejected(bad: list[float]) -> None:
    with pytest.raises(ValueError, match="probabilit"):
        decide(bad, DEFAULT)
