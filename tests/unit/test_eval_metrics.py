"""Metric helpers of the evaluation suite (Roadmap Step 5.1), checked on hand-computed cases."""

import numpy as np
import pytest

from backend.services.stats import summarize_latency, wilson
from ml.eval_metrics import (
    bootstrap_ci,
    confusion,
    coverage_curve,
    macro_f1,
    mrr_at_k,
    per_class_recall,
    recall_at_k,
    top_k_accuracy,
)


@pytest.mark.parametrize(
    ("successes", "n", "expected"),
    [
        (8, 10, (0.8, 0.4902, 0.9433)),  # the textbook Wilson example
        (0, 10, (0.0, 0.0, 0.2775)),
        (10, 10, (1.0, 0.7225, 1.0)),
    ],
)
def test_wilson_interval_matches_known_values(
    successes: int, n: int, expected: tuple[float, float, float]
) -> None:
    rate = wilson(successes, n)

    assert (rate.value, *rate.ci) == pytest.approx(expected, abs=1e-4)


def test_wilson_of_nothing_is_total_uncertainty() -> None:
    rate = wilson(0, 0)

    assert (rate.value, rate.ci) == (0.0, (0.0, 1.0))


def test_top_k_accuracy_counts_a_label_anywhere_in_the_first_k() -> None:
    ranked = np.array([[3, 1, 2], [1, 2, 3], [2, 3, 1]])
    labels = np.array([3, 2, 1])

    assert top_k_accuracy(ranked, labels, 1) == pytest.approx(1 / 3)
    assert top_k_accuracy(ranked, labels, 2) == pytest.approx(2 / 3)
    assert top_k_accuracy(ranked, labels, 3) == 1.0


def test_recall_and_mrr_at_3_on_a_hand_computed_case() -> None:
    rankings = [["a", "b", "c"], ["b", "c", "a"], ["x", "y", "z"], ["b", "a"]]
    expected = ["a", "a", "a", "a"]  # ranks 1, 3, missing, 2

    assert recall_at_k(rankings, expected, 3) == pytest.approx(3 / 4)
    assert mrr_at_k(rankings, expected, 3) == pytest.approx((1 + 1 / 3 + 0 + 1 / 2) / 4)
    assert recall_at_k(rankings, expected, 1) == pytest.approx(1 / 4)


def test_confusion_and_per_class_recall_follow_the_given_label_order() -> None:
    truth = ["a", "a", "b", "b", "b"]
    predicted = ["a", "b", "b", "b", "a"]

    matrix = confusion(truth, predicted, ["b", "a"])

    assert matrix == [[2, 1], [1, 1]]  # rows: true b, true a
    assert per_class_recall(matrix) == pytest.approx([2 / 3, 1 / 2])


def test_per_class_recall_of_a_class_never_seen_is_zero() -> None:
    assert per_class_recall([[0, 0], [1, 1]]) == [0.0, 0.5]


def test_macro_f1_averages_the_classes_equally() -> None:
    truth = ["a", "a", "a", "b"]
    predicted = ["a", "a", "a", "a"]

    # a: precision 3/4, recall 1 → F1 6/7; b: never predicted → F1 0
    assert macro_f1(truth, predicted) == pytest.approx((6 / 7 + 0) / 2)


def test_coverage_curve_trades_answered_share_for_accuracy() -> None:
    confidence = [0.9, 0.6, 0.3]
    correct = [True, False, True]

    points = coverage_curve(confidence, correct, [0.0, 0.5, 0.8, 1.0])

    assert [p.threshold for p in points] == [0.0, 0.5, 0.8, 1.0]
    assert [p.coverage for p in points] == pytest.approx([1.0, 2 / 3, 1 / 3, 0.0])
    assert [p.accuracy for p in points] == [pytest.approx(2 / 3), 0.5, 1.0, None]


def test_bootstrap_ci_brackets_the_estimate_and_is_reproducible() -> None:
    rng_values = np.random.default_rng(0).random(200) < 0.7

    first = bootstrap_ci(lambda idx: float(rng_values[idx].mean()), len(rng_values), seed=1)
    second = bootstrap_ci(lambda idx: float(rng_values[idx].mean()), len(rng_values), seed=1)

    assert first == second
    assert first[0] < float(rng_values.mean()) < first[1]
    assert first[0] >= 0.0 and first[1] <= 1.0


def test_bootstrap_ci_of_a_single_observation_is_a_point() -> None:
    assert bootstrap_ci(lambda idx: float(len(idx)), 1, seed=0) == (1.0, 1.0)


def test_bootstrap_ci_of_a_constant_statistic_is_a_point() -> None:
    assert bootstrap_ci(lambda idx: 1.0, 50, seed=0) == (1.0, 1.0)


def test_latency_summary_reports_median_and_p95() -> None:
    summary = summarize_latency([float(v) for v in range(1, 101)])

    assert summary is not None
    assert summary.n == 100
    assert (summary.p50, summary.p95) == pytest.approx((50.5, 95.05), abs=0.05)  # 0.1 ms steps


def test_latency_summary_of_no_values_is_none() -> None:
    assert summarize_latency([]) is None
