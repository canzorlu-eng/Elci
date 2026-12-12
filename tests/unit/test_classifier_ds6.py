"""Tests for loading and using the municipal category classifier (Roadmap Step 3.3)."""

from pathlib import Path

import joblib
import pytest

from backend.schemas.health import ComponentState
from backend.services.classifier_ds6 import MODEL_FILE, load_classifier, setup_classifier
from ml.train_ds6 import fit, make_pipeline

SAMPLES = [
    *[(t, "su_tesisat") for t in ("su yok", "musluk bozuk", "su kesik", "boru patladı")],
    *[(t, "aydinlatma") for t in ("lamba yanmıyor", "sokak karanlık", "ışık yok", "direk")],
    *[(t, "genel") for t in ("bilgi almak", "tercüman lazım", "randevu", "başvuru durumu")],
]
ROUTED = {"su_tesisat", "aydinlatma", "genel", "kayip_esya"}


def _save(models_dir: Path, model: object) -> Path:
    (models_dir / MODEL_FILE).parent.mkdir(parents=True)
    joblib.dump(model, models_dir / MODEL_FILE)
    return models_dir


def test_a_trained_model_suggests_a_category_with_a_probability(tmp_path: Path) -> None:
    classifier = load_classifier(_save(tmp_path, fit(make_pipeline("union"), SAMPLES)), ROUTED)

    suggestion = classifier.suggest("lamba yanmıyor")

    assert suggestion.category == "aydinlatma"
    assert 0.0 <= suggestion.confidence <= 1.0
    assert classifier.suggest("lamba yanmıyor") == suggestion


def test_missing_model_is_not_loaded(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="make train-ds6"):
        load_classifier(tmp_path, ROUTED)

    assert setup_classifier(tmp_path, ROUTED) == (None, ComponentState.NOT_LOADED)


def test_model_predicting_unrouted_categories_is_refused(tmp_path: Path) -> None:
    models_dir = _save(tmp_path, fit(make_pipeline("word"), SAMPLES))

    with pytest.raises(ValueError, match="unrouted"):
        load_classifier(models_dir, {"genel"})

    assert setup_classifier(models_dir, {"genel"}) == (None, ComponentState.ERROR)


def test_something_other_than_a_pipeline_is_refused(tmp_path: Path) -> None:
    models_dir = _save(tmp_path, {"not": "a model"})

    with pytest.raises(TypeError, match="pipeline"):
        load_classifier(models_dir, ROUTED)
