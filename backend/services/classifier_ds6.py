"""Municipal category classifier for requests the routing table cannot place (Step 3.3).

Loads `models/ds6/category.joblib`, built locally by `make train-ds6`. joblib is pickle, so
only that locally built file is ever loaded, never a downloaded one. Its suggestion is
used only for `other` requests and only above `DS6_MIN_CONFIDENCE` (router_dept.py).
"""

from __future__ import annotations

import logging
from collections.abc import Collection
from pathlib import Path

import joblib
from sklearn.pipeline import Pipeline

from backend.schemas.health import ComponentState
from backend.services.router_dept import Suggestion

logger = logging.getLogger("elci.classifier")

MODEL_FILE = Path("ds6/category.joblib")


class CategoryClassifier:
    def __init__(self, pipeline: Pipeline) -> None:
        self._pipeline = pipeline

    def suggest(self, text: str) -> Suggestion:
        probabilities = self._pipeline.predict_proba([text])[0]
        best = int(probabilities.argmax())
        return Suggestion(str(self._pipeline.classes_[best]), float(probabilities[best]))


def load_classifier(models_dir: Path, categories: Collection[str]) -> CategoryClassifier:
    path = models_dir / MODEL_FILE
    if not path.exists():
        raise FileNotFoundError(f"{path} missing (run `make train-ds6`)")
    pipeline = joblib.load(path)
    if not isinstance(pipeline, Pipeline) or not hasattr(pipeline, "classes_"):
        raise TypeError(f"{path} is not a trained scikit-learn pipeline")
    unknown = {str(label) for label in pipeline.classes_} - set(categories)
    if unknown:
        raise ValueError(f"{path} predicts unrouted categories: {sorted(unknown)}")
    return CategoryClassifier(pipeline)


def setup_classifier(
    models_dir: Path, categories: Collection[str]
) -> tuple[CategoryClassifier | None, ComponentState]:
    """Load for the app: a missing model is `not_loaded`, a bad one an `error`."""
    try:
        return load_classifier(models_dir, categories), ComponentState.READY
    except FileNotFoundError as missing:
        logger.warning("category classifier not loaded: %s", missing)
        return None, ComponentState.NOT_LOADED
    except (OSError, TypeError, ValueError, AttributeError, ImportError):
        logger.exception("category classifier failed to load")
        return None, ComponentState.ERROR
