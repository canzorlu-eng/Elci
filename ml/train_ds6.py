"""Train the two text classifiers of Roadmap Step 3.3: `make train-ds6`.

Both use one pipeline (D12): Turkish-aware normalization, word (1–2) + character (2–5)
TF-IDF, and a LinearSVC calibrated into probabilities. A word-only baseline is reported
beside each; the union is what ships, fixed in advance rather than picked on test scores.

1. **Complaint vs praise on the real Dataset #6** (6,914 Trendyol/Şikayetvar reviews):
   validated, deduplicated, then a stratified 80/20 split. This is the real-data result;
   it is reported, not served.
2. **Municipal category** for requests the routing table cannot place: trained on the
   curated Claude-written texts (`data/ds6/synthetic.jsonl`) and tested on the KB windows +
   RAG eval queries, which it never saw. Saved to `models/ds6/category.joblib`, a locally
   built file that is the only one the backend loads (joblib is pickle).
"""

from __future__ import annotations

import csv
import json
import logging
from collections import Counter
from collections.abc import Hashable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import joblib
from sklearn.calibration import CalibratedClassifierCV
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.svm import LinearSVC

from backend.services.classifier_ds6 import MODEL_FILE
from backend.services.text_tr import normalize_tr
from ml.synth_municipal import CURATED_FILE, held_out_category_texts

logger = logging.getLogger("elci.train_ds6")

DS6_CSV = Path("data/raw/ds6/Comments.csv")
REPORT = Path("ml/reports/ds6_classifier.md")
METRICS = Path("ml/reports/ds6_metrics.json")
LABELS = {"0": 0, "0.0": 0, "1": 1, "1.0": 1}
TEST_SIZE = 0.2
SEED = 0
CALIBRATION_FOLDS = 3

Sample = tuple[str, Hashable]


@dataclass(frozen=True)
class Loaded:
    samples: list[tuple[str, int]]
    dropped: dict[str, int]


@dataclass(frozen=True)
class Scores:
    n: int
    accuracy: float
    macro_f1: float
    per_class: dict[str, float]
    confusions: list[tuple[str, str, int]]  # (true, predicted, count), most frequent first


def load_complaints(path: Path) -> Loaded:
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None or not {"Text", "Label"} <= set(reader.fieldnames):
            raise ValueError(f"{path}: expected columns Text, Label")
        rows = list(reader)
    dropped: Counter[str] = Counter()
    grouped: dict[str, list[tuple[str, int]]] = {}  # normalized text → its rows, in order
    for row in rows:
        text, label = (row["Text"] or "").strip(), LABELS.get((row["Label"] or "").strip())
        if not text or label is None:
            dropped["empty" if not text else "bad label"] += 1
            continue
        grouped.setdefault(normalize_tr(text), []).append((text, label))
    samples: list[tuple[str, int]] = []
    for occurrences in grouped.values():
        if len({label for _, label in occurrences}) > 1:
            dropped["conflicting labels"] += len(occurrences)
            continue
        samples.append(occurrences[0])
        dropped["duplicate"] += len(occurrences) - 1
    return Loaded(samples, {k: v for k, v in dropped.items() if v})


def make_pipeline(features: str) -> Pipeline:
    def tfidf(**options: Any) -> TfidfVectorizer:
        return TfidfVectorizer(preprocessor=normalize_tr, sublinear_tf=True, **options)

    word = tfidf(ngram_range=(1, 2))
    vectors = (
        word
        if features == "word"
        else FeatureUnion([("word", word), ("char", tfidf(analyzer="char_wb", ngram_range=(2, 5)))])
    )
    classifier = CalibratedClassifierCV(
        LinearSVC(class_weight="balanced", random_state=SEED), cv=CALIBRATION_FOLDS
    )
    return Pipeline([("features", vectors), ("classifier", classifier)])


def fit(pipeline: Pipeline, samples: Sequence[Sample]) -> Pipeline:
    texts, labels = zip(*samples, strict=True)
    return pipeline.fit(list(texts), list(labels))


def evaluate(model: Pipeline, samples: Sequence[Sample]) -> Scores:
    texts, truth = zip(*samples, strict=True)
    predicted = list(model.predict(list(texts)))
    classes = sorted({str(label) for label in truth} | {str(label) for label in predicted})
    per_class = f1_score(
        [str(t) for t in truth],
        [str(p) for p in predicted],
        labels=classes,
        average=None,
        zero_division=0,
    )
    wrong = Counter((str(t), str(p)) for t, p in zip(truth, predicted, strict=True) if t != p)
    return Scores(
        n=len(truth),
        accuracy=float(accuracy_score(truth, predicted)),
        macro_f1=float(f1_score(truth, predicted, average="macro", zero_division=0)),
        per_class=dict(zip(classes, (float(score) for score in per_class), strict=True)),
        confusions=[(t, p, n) for (t, p), n in wrong.most_common()],
    )


def _compare(train: Sequence[Sample], test: Sequence[Sample]) -> tuple[dict[str, Scores], Pipeline]:
    scores: dict[str, Scores] = {}
    model = make_pipeline("union")
    for features in ("word", "union"):
        model = fit(make_pipeline(features), train)
        scores[features] = evaluate(model, test)
    return scores, model  # the union model, trained last


def _table(scores: dict[str, Scores]) -> str:
    rows = "\n".join(
        f"| {name} | {s.n} | {s.accuracy:.3f} | {s.macro_f1:.3f} |" for name, s in scores.items()
    )
    return "| features | test n | accuracy | macro-F1 |\n|---|---|---|---|\n" + rows


def _dropped_text(dropped: dict[str, int]) -> str:
    if not dropped:
        return "nothing"
    return ", ".join(f"{count} rows ({reason})" for reason, count in sorted(dropped.items()))


def render_report(
    complaint: dict[str, Scores],
    category: dict[str, Scores],
    counts: dict[str, int],
    dropped: dict[str, int],
) -> str:
    union = category["union"]
    per_class = "\n".join(f"| {name} | {f1:.3f} |" for name, f1 in sorted(union.per_class.items()))
    confusions = "\n".join(f"- {t} → {p}: {n}" for t, p, n in union.confusions[:8]) or "- none"
    return f"""# Dataset #6 and municipal category classifiers (Roadmap Step 3.3)

Generated by `make train-ds6`. Pipeline: Turkish-aware normalization → TF-IDF word (1–2)
+ char_wb (2–5) → LinearSVC calibrated with {CALIBRATION_FOLDS}-fold sigmoid. The
word-only row is the baseline; the union ships (decided before any test score was seen).

## 1. Complaint vs praise — real Dataset #6

`nanelimon/complaint-classification-dataset`: Trendyol/Şikayetvar e-commerce reviews,
label 1 = complaint, 0 = praise. **It has no municipal categories**, so this model shows the
text pipeline on real Turkish complaints; it does not route requests. Train
{counts["complaint_train"]} / test {counts["complaint_test"]} (stratified, seed {SEED}),
after dropping {_dropped_text(dropped)}.

{_table(complaint)}

## 2. Municipal category — for requests the routing table cannot place

Trained on {counts["category_train"]} curated texts written by Claude Code
(`claude_synthetic_draft`, not yet reviewed by a person); tested on {counts["category_test"]}
texts it never saw: the knowledge-base example windows and the RAG eval queries. **Both sets
are Claude-written**, so these scores show the classifier works, not how it would do on real
citizens' requests.

{_table(category)}

Per-category F1 (union):

| category | F1 |
|---|---|
{per_class}

Most frequent confusions (true → predicted):

{confusions}
"""


def _category_data(data_dir: Path) -> tuple[list[Sample], list[Sample]]:
    lines = (data_dir / CURATED_FILE).read_text(encoding="utf-8").splitlines()
    train = [(row["text"], row["category"]) for row in map(json.loads, filter(None, lines))]
    return train, list(held_out_category_texts(data_dir))


def _summary(scores: Scores) -> dict[str, float]:
    return {"n": scores.n, "accuracy": scores.accuracy, "macro_f1": scores.macro_f1}


def _metrics(complaint: Scores, category: Scores) -> dict[str, Any]:
    return {"complaint_ds6": _summary(complaint), "category_synthetic": _summary(category)}


def complaint_split(data_dir: Path) -> tuple[list[Sample], list[Sample], Loaded]:
    """Dataset #6's fixed stratified train/test split (also used by `ml/eval_ds6.py`)."""
    loaded = load_complaints(data_dir / DS6_CSV.relative_to("data"))
    texts, labels = zip(*loaded.samples, strict=True)
    x_train, x_test, y_train, y_test = train_test_split(
        texts, labels, test_size=TEST_SIZE, stratify=labels, random_state=SEED
    )
    return list(zip(x_train, y_train, strict=True)), list(zip(x_test, y_test, strict=True)), loaded


def main(data_dir: Path = Path("data"), models_dir: Path = Path("models")) -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    train, test, loaded = complaint_split(data_dir)
    complaint, _ = _compare(train, test)
    cat_train, cat_test = _category_data(data_dir)
    category, model = _compare(cat_train, cat_test)
    (models_dir / MODEL_FILE).parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, models_dir / MODEL_FILE)
    counts = {
        "complaint_train": len(train),
        "complaint_test": len(test),
        "category_train": len(cat_train),
        "category_test": len(cat_test),
    }
    REPORT.write_text(render_report(complaint, category, counts, loaded.dropped), encoding="utf-8")
    METRICS.write_text(json.dumps(_metrics(complaint["union"], category["union"]), indent=2) + "\n")
    logger.info(
        "complaint macro-F1 %.3f; category macro-F1 %.3f",
        complaint["union"].macro_f1,
        category["union"].macro_f1,
    )


if __name__ == "__main__":
    main()
