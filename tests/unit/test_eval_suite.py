"""The evaluation suite's scoring and report, on fake models (Roadmap Step 5.1)."""

from pathlib import Path

import pytest

from backend.db.metrics_repository import insert_snapshot, latest_snapshots
from backend.db.sqlite import init_db
from backend.schemas.metrics import ClassifierSnapshot, RagSnapshot, SlrSnapshot
from backend.services.confidence_policy import Decision, Thresholds
from backend.services.municipal_catalog import load_catalog
from backend.services.sign_recognition import RecognitionPolicy
from backend.services.slr_poet import Prediction, SlrResult
from ml.eval_ds6 import classifier_eval, routing_accuracy
from ml.eval_rag import Query, score_setting
from ml.eval_report import render_report, top_confusions
from ml.eval_slr import ClipScore, score_clips, summarize

CATALOG = load_catalog(Path("data"))
POLICY = RecognitionPolicy(Thresholds(0.75, 0.20, 0.25), vocab_mass_min=0.10)
GLOSS_OF = {0: "A", 1: "B", 2: "C"}


def _clip(label: int, ranked: tuple[int, ...], prob: float, decision: Decision) -> ClipScore:
    return ClipScore(label=label, ranked=ranked, top1_prob=prob, decision=decision, slr_ms=10.0)


class FakeSlr:
    def __init__(self, results: list[SlrResult]) -> None:
        self._results = iter(results)

    def predict(self, clip: object) -> SlrResult:
        return next(self._results)


def test_clips_are_decided_by_the_production_policy_including_the_oov_floor() -> None:
    confident = SlrResult((Prediction(1, 0.9), Prediction(2, 0.05)), vocab_mass=0.8, slr_ms=5)
    outside = SlrResult((Prediction(1, 0.9), Prediction(2, 0.05)), vocab_mass=0.05, slr_ms=5)

    scores = score_clips(FakeSlr([confident, outside]), POLICY, [(None, 1), (None, 7)])  # type: ignore[list-item]

    assert [s.decision for s in scores] == [Decision.CONFIDENT, Decision.REJECTED]
    assert scores[0].correct and not scores[1].correct


def _snapshot() -> SlrSnapshot:
    in_vocab = [
        _clip(0, (0, 1, 2), 0.9, Decision.CONFIDENT),
        _clip(1, (1, 0, 2), 0.8, Decision.CONFIDENT),
        _clip(1, (0, 1, 2), 0.5, Decision.AMBIGUOUS),  # wrong top-1, right in top-2
        _clip(2, (2, 1, 0), 0.2, Decision.REJECTED),
    ]
    oov = [
        _clip(9, (0, 1, 2), 0.95, Decision.CONFIDENT),
        _clip(9, (1, 0, 2), 0.3, Decision.REJECTED),
    ]
    return summarize(in_vocab, oov, GLOSS_OF, ["signer6"], POLICY)


def test_slr_summary_counts_accuracy_tiers_and_false_accepts() -> None:
    snap = _snapshot()

    assert (snap.top1.value, snap.top5.value) == (0.75, 1.0)
    assert (snap.tiers.confident, snap.tiers.ambiguous, snap.tiers.rejected) == (2, 1, 1)
    assert snap.confident_precision.value == 1.0
    assert (snap.oov.clips, snap.oov.false_accept.value) == (2, 0.5)
    assert snap.operating_point.coverage == 0.75  # the policy answers 3 of 4
    assert snap.operating_point.accuracy == pytest.approx(2 / 3)


def test_slr_summary_lists_the_weakest_class_first_and_keeps_the_confusion() -> None:
    snap = _snapshot()

    assert [(c.label, c.recall, c.n) for c in snap.per_class] == [
        ("B", 0.5, 2),
        ("A", 1.0, 1),
        ("C", 1.0, 1),
    ]
    assert snap.confusion.labels == ["A", "B", "C"]
    assert snap.confusion.matrix == [[1, 0, 0], [1, 1, 0], [0, 0, 1]]
    assert top_confusions(snap.confusion, 5) == [("B", "A", 1)]


def test_slr_summary_needs_vocabulary_clips() -> None:
    with pytest.raises(ValueError, match="no in-vocabulary clips"):
        summarize([], [], GLOSS_OF, [], POLICY)


def test_classifier_eval_scores_and_routes_through_the_production_floor() -> None:
    result = classifier_eval("toy", ["su_tesisat", "aydinlatma"], ["su_tesisat", "su_tesisat"])

    routing = routing_accuracy(
        CATALOG, ["su_tesisat", "aydinlatma"], [("su_tesisat", 0.9), ("aydinlatma", 0.3)]
    )

    assert result.accuracy.value == 0.5
    assert result.confusion.matrix == [[0, 1], [0, 1]]  # labels: aydinlatma, su_tesisat
    assert routing.value == 0.5  # the unsure one goes to Beyaz Masa, not its office


def test_rag_setting_scores_recall_mrr_and_time_after_a_warm_up() -> None:
    queries = [Query("q1", None, "a"), Query("q2", None, "b")]
    calls: list[str] = []

    def retrieve(query: str, _category: str | None) -> list[str]:
        calls.append(query)
        return ["a", "b"] if query == "q1" else ["x", "y", "b"]

    setting = score_setting("toy", retrieve, queries)

    assert calls == ["q1", "q1", "q2"]  # warm-up first
    assert setting.recall_at_3.value == 1.0
    assert setting.mrr_at_3 == pytest.approx((1 + 1 / 3) / 2)
    assert setting.rag_ms.n == 2


def test_snapshots_round_trip_and_the_report_shows_every_part(tmp_path: Path) -> None:
    database = tmp_path / "elci.db"
    init_db(database)
    classifier = ClassifierSnapshot(
        category=classifier_eval("toy", ["a", "b"], ["a", "b"]),
        routing_accuracy=routing_accuracy(CATALOG, ["su_tesisat"], [("su_tesisat", 0.9)]),
        complaint=classifier_eval("toy", ["şikâyet", "övgü"], ["şikâyet", "övgü"]),
    )
    rag = RagSnapshot(
        eval_set="toy",
        settings=[score_setting("full", lambda q, c: ["a"], [Query("q", None, "a")])],
    )
    insert_snapshot(database, "slr", _snapshot())
    insert_snapshot(database, "ds6", classifier)
    insert_snapshot(database, "rag", rag)

    report = render_report(latest_snapshots(database))

    assert "## Sign recognition — `slr`" in report
    assert "Top-1 (3 signs, vocabulary-masked) | 75.0%" in report
    assert "## Text classifiers — `ds6`" in report
    assert "## Retrieval — `rag`" in report
