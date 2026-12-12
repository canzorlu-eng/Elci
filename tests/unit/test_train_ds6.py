"""Tests for the Dataset #6 and municipal category classifiers (Roadmap Step 3.3)."""

import csv
from pathlib import Path

import pytest

from ml.train_ds6 import (
    Scores,
    evaluate,
    fit,
    load_complaints,
    make_pipeline,
    render_report,
)

TEXTS = {
    "su_tesisat": ["su yok", "musluk bozuk", "su kesik", "boru patladı", "su akmıyor"],
    "kayip_esya": ["cüzdan kayıp", "telefon kayboldu", "çanta unuttum", "anahtar düştü"],
    "aydinlatma": ["lamba yanmıyor", "sokak karanlık", "ışık yok", "direk kırık"],
}
SAMPLES = [(text, label) for label, texts in TEXTS.items() for text in texts]


def _csv(tmp_path: Path, rows: list[tuple[str, str]]) -> Path:
    path = tmp_path / "Comments.csv"
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["Text", "Label"])
        writer.writerows(rows)
    return path


def test_complaints_are_validated_and_deduplicated(tmp_path: Path) -> None:
    path = _csv(
        tmp_path,
        [
            ("Ürün kırık geldi", "1.0"),
            ("ürün KIRIK geldi", "1.0"),  # duplicate after normalization
            ("Harika ürün", "0.0"),
            ("Fena değil", "1.0"),
            ("fena değil", "0.0"),  # same text, other label: both dropped
            ("  ", "1.0"),
            ("Bilinmeyen etiket", "2.0"),
        ],
    )

    loaded = load_complaints(path)

    assert loaded.samples == [("Ürün kırık geldi", 1), ("Harika ürün", 0)]
    assert loaded.dropped == {"duplicate": 1, "conflicting labels": 2, "empty": 1, "bad label": 1}


def test_wrong_columns_are_refused(tmp_path: Path) -> None:
    path = tmp_path / "bad.csv"
    path.write_text("comment,score\nx,1\n", encoding="utf-8")

    with pytest.raises(ValueError, match="Text, Label"):
        load_complaints(path)


@pytest.mark.parametrize("features", ["word", "union"])
def test_pipeline_learns_a_tiny_set_deterministically(features: str) -> None:
    model = fit(make_pipeline(features), SAMPLES)

    first = model.predict_proba(["sokakta lamba yanmıyor"])[0]
    again = fit(make_pipeline(features), SAMPLES).predict_proba(["sokakta lamba yanmıyor"])[0]

    assert list(model.classes_[first.argmax() : first.argmax() + 1]) == ["aydinlatma"]
    assert list(first) == list(again)
    assert all(0.0 <= p <= 1.0 for p in first)


def test_turkish_capitals_match_their_lowercase_training_text() -> None:
    model = fit(make_pipeline("union"), SAMPLES)

    assert model.predict(["IŞIK YOK"])[0] == "aydinlatma"


def test_evaluate_reports_macro_f1_and_confusions() -> None:
    model = fit(make_pipeline("union"), SAMPLES)

    scores = evaluate(model, [("su kesik", "su_tesisat"), ("ışık yok", "su_tesisat")])

    assert scores.n == 2
    assert scores.accuracy == pytest.approx(0.5)
    assert scores.confusions == [("su_tesisat", "aydinlatma", 1)]
    assert 0.0 <= scores.macro_f1 <= 1.0


def test_report_states_where_each_model_learned() -> None:
    scores = Scores(n=10, accuracy=0.9, macro_f1=0.88, per_class={"a": 0.9}, confusions=[])

    report = render_report(
        complaint={"word": scores, "union": scores},
        category={"word": scores, "union": scores},
        counts={
            "complaint_train": 8,
            "complaint_test": 2,
            "category_train": 259,
            "category_test": 63,
        },
        dropped={"duplicate": 3},
    )

    assert "Dataset #6" in report and "claude_synthetic_draft" in report
    assert "0.880" in report
    assert "3 rows (duplicate)" in report
