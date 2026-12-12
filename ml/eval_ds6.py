"""Text classifiers and routing (Roadmap Step 5.1, D20).

- **Category** (what the backend uses when the signs give no clear intent): the shipped
  `models/ds6/category.joblib` on its held-out texts. Routing accuracy asks whether
  `route_request` sends each text to the right office, including the production rule that
  a suggestion under 0.5 confidence goes to Beyaz Masa instead.
- **Complaint vs praise** (Dataset #6 as published): that model is not shipped (D20), so it
  is refit on `train_ds6`'s fixed stratified split and scored on the same test fold.
"""

from __future__ import annotations

from collections.abc import Sequence

from backend.config import Settings
from backend.schemas.metrics import ClassifierEval, ClassifierSnapshot, Confusion, Estimate, Rate
from backend.services.classifier_ds6 import load_classifier
from backend.services.municipal_catalog import MunicipalCatalog
from backend.services.router_dept import Suggestion, route_request
from backend.services.stats import wilson
from ml.eval_metrics import bootstrap_ci, confusion, macro_f1
from ml.synth_municipal import held_out_category_texts
from ml.train_ds6 import complaint_split, fit, make_pipeline

MODEL_NAME = "ds6_linearsvc"
UNCLEAR_INTENT = "other"  # the intent under which the backend asks the classifier
COMPLAINT_LABELS = {"0": "övgü", "1": "şikâyet"}


def classifier_eval(dataset: str, truth: Sequence[str], predicted: Sequence[str]) -> ClassifierEval:
    labels = sorted(set(truth) | set(predicted))
    hits = sum(t == p for t, p in zip(truth, predicted, strict=True))
    f1_ci = bootstrap_ci(
        lambda idx: macro_f1([truth[i] for i in idx], [predicted[i] for i in idx]), len(truth)
    )
    return ClassifierEval(
        dataset=dataset,
        accuracy=wilson(hits, len(truth)),
        macro_f1=Estimate(value=macro_f1(truth, predicted), ci=f1_ci),
        confusion=Confusion(labels=labels, matrix=confusion(truth, predicted, labels)),
    )


def routing_accuracy(
    catalog: MunicipalCatalog, truth: Sequence[str], suggestions: Sequence[tuple[str, float]]
) -> Rate:
    right = 0
    for category, (suggested, confidence) in zip(truth, suggestions, strict=True):
        routing = route_request(UNCLEAR_INTENT, catalog, Suggestion(suggested, confidence))
        right += routing.department == catalog.route(category).department
    return wilson(right, len(truth))


def evaluate(settings: Settings, catalog: MunicipalCatalog) -> ClassifierSnapshot:
    classifier = load_classifier(settings.models_dir, catalog.routes)
    samples = held_out_category_texts(settings.data_dir)
    truth = [category for _, category in samples]
    suggestions = [classifier.suggest(text) for text, _ in samples]
    train, test, _ = complaint_split(settings.data_dir)
    complaint_model = fit(make_pipeline("union"), train)
    complaint_truth = [COMPLAINT_LABELS[str(label)] for _, label in test]
    complaint_predicted = [
        COMPLAINT_LABELS[str(label)] for label in complaint_model.predict([t for t, _ in test])
    ]
    return ClassifierSnapshot(
        category=classifier_eval(
            f"{len(samples)} held-out municipal texts (Claude-written, KB windows + RAG queries)",
            truth,
            [s.category for s in suggestions],
        ),
        routing_accuracy=routing_accuracy(
            catalog, truth, [(s.category, s.confidence) for s in suggestions]
        ),
        complaint=classifier_eval(
            f"Dataset #6 test fold, {len(test)} reviews (complaint vs praise)",
            complaint_truth,
            complaint_predicted,
        ),
    )
