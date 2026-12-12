"""Tests for the out-of-vocabulary check (Roadmap risk: OOV signs answered as confident)."""

import pytest

from ml.oov_check import Row, decision_shares, render_report, sweep


def _row(decision: str, mass: float, *, in_vocab: bool, correct: bool = False) -> Row:
    return Row(decision=decision, vocab_mass=mass, in_vocab=in_vocab, correct=correct)


ROWS = (
    _row("confident", 0.99, in_vocab=True, correct=True),
    _row("confident", 0.95, in_vocab=True, correct=True),
    _row("ambiguous", 0.40, in_vocab=True, correct=False),
    _row("confident", 0.08, in_vocab=False),
    _row("ambiguous", 0.30, in_vocab=False),
    _row("rejected", 0.02, in_vocab=False),
    _row("confident", 0.60, in_vocab=False),
)


def test_decision_shares_count_each_tier() -> None:
    shares = decision_shares([r for r in ROWS if not r.in_vocab])

    assert shares == {"confident": 0.5, "ambiguous": 0.25, "rejected": 0.25}


def test_sweep_reports_what_a_vocab_mass_floor_would_catch_and_cost() -> None:
    [loose, strict] = sweep(ROWS, (0.1, 0.5))

    assert loose.threshold == 0.1
    assert loose.oov_confident_caught == pytest.approx(0.5)  # 1 of 2 confident OOV
    assert loose.in_vocab_lost == pytest.approx(0.0)
    assert strict.oov_confident_caught == pytest.approx(0.5)
    assert strict.in_vocab_lost == pytest.approx(1 / 3)
    assert strict.in_vocab_correct_confident_lost == pytest.approx(0.0)


def test_report_states_sample_sizes_and_false_accept_rate() -> None:
    report = render_report(ROWS, sweep(ROWS, (0.1,)), note="2 signers")

    assert "in-vocabulary clips | 3" in report
    assert "out-of-vocabulary clips | 4" in report
    assert "OOV answered **confident** (false accept) | 50.0%" in report
    assert "2 signers" in report


def test_empty_groups_do_not_divide_by_zero() -> None:
    assert decision_shares([]) == {"confident": 0.0, "ambiguous": 0.0, "rejected": 0.0}
    assert sweep([], (0.1,))[0].in_vocab_lost == 0.0
