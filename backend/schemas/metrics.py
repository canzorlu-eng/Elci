"""Evaluation snapshots and the institutional dashboard (Roadmap Steps 5.1–5.2, FR-010).

`ml/eval_suite.py` writes the snapshot models into `eval_snapshots.metrics_json`, and
`GET /metrics/dashboard` reads them back through the same models, so the stored JSON and
the API share one validated contract. Nothing here can hold a person's identity, address,
words or images: only counts, rates and timings.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field

from backend.schemas.catalog import Frozen

Share = Annotated[float, Field(ge=0, le=1)]
Interval = tuple[Share, Share]
Count = Annotated[int, Field(ge=0)]
Millis = Annotated[float, Field(ge=0)]


class Rate(Frozen):
    """A proportion with its 95% Wilson interval."""

    value: Share
    ci: Interval
    n: Count


class Estimate(Frozen):
    """A statistic with its 95% percentile-bootstrap interval."""

    value: Share
    ci: Interval


class LatencySummary(Frozen):
    n: Count
    p50: Millis
    p95: Millis


class TierCounts(Frozen):
    confident: Count = 0
    ambiguous: Count = 0
    rejected: Count = 0


class ClassRecall(Frozen):
    label: str
    recall: Share
    n: Count


class Confusion(Frozen):
    labels: list[str]
    matrix: list[list[Count]]  # rows: true label, columns: predicted label


class CoveragePoint(Frozen):
    threshold: Share
    coverage: Share
    accuracy: Share | None  # None when nothing is answered


class OovResult(Frozen):
    clips: Count
    tiers: TierCounts
    false_accept: Rate  # answered `confident` although the sign is outside the vocabulary


class SlrSnapshot(Frozen):
    kind: Literal["slr"] = "slr"
    eval_set: str
    signers: list[str]
    classes: Count
    top1: Rate
    top5: Rate
    macro_f1: Estimate
    tiers: TierCounts
    confident_precision: Rate
    oov: OovResult
    per_class: list[ClassRecall]
    confusion: Confusion
    coverage: list[CoveragePoint]
    operating_point: CoveragePoint  # what the production policy answers, and how well
    slr_ms: LatencySummary


class ClassifierEval(Frozen):
    dataset: str
    accuracy: Rate
    macro_f1: Estimate
    confusion: Confusion


class ClassifierSnapshot(Frozen):
    kind: Literal["classifier"] = "classifier"
    category: ClassifierEval
    routing_accuracy: Rate  # the department the classifier's category routes to
    complaint: ClassifierEval


class RagSetting(Frozen):
    name: str
    recall_at_3: Rate
    mrr_at_3: Share
    rag_ms: LatencySummary


class RagSnapshot(Frozen):
    kind: Literal["rag"] = "rag"
    eval_set: str
    settings: list[RagSetting]


Snapshot = Annotated[SlrSnapshot | ClassifierSnapshot | RagSnapshot, Field(discriminator="kind")]


class EvalSnapshot(Frozen):
    model_name: str
    created_at: str
    metrics: Snapshot


class NamedCount(Frozen):
    name: str
    count: Count


class RequestStats(Frozen):
    by_status: dict[str, Count]
    approved_by_department: list[NamedCount]
    staff_edited: Rate  # share of approved requests that staff changed before saving


class StageLatency(Frozen):
    stage: Literal["mediapipe_ms", "slr_ms", "orchestrator_ms", "rag_ms", "llm_ms"]
    summary: LatencySummary | None  # None until the stage has been timed


class DashboardResponse(Frozen):
    generated_at: str
    requests: RequestStats
    recognition: TierCounts
    topics: list[NamedCount]  # drafted requests per category
    latency: list[StageLatency]
    snapshots: list[EvalSnapshot]  # the latest run of each evaluated model
