"""Signer-independent sign recognition, scored through the production path (Step 5.1).

Each held-out AUTSL test clip goes through the exported PoET archive (`load_slr`, logits
masked to the İBB vocabulary) and `RecognitionPolicy.decide`, which is exactly what
`POST /sign/recognize` runs, including the out-of-vocabulary floor (D19). In-vocabulary
clips give accuracy, F1, per-class recall, the confusion matrix and the reject-coverage
curve; clips of the other AUTSL classes show how often an unknown sign is answered anyway.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from backend.config import Settings
from backend.schemas.metrics import (
    ClassRecall,
    Confusion,
    CoveragePoint,
    Estimate,
    LatencySummary,
    OovResult,
    SlrSnapshot,
    TierCounts,
)
from backend.services.confidence_policy import Decision
from backend.services.municipal_catalog import MunicipalCatalog
from backend.services.preprocessing import HolisticClip
from backend.services.sign_recognition import RecognitionPolicy, SlrPredictor
from backend.services.slr_poet import ARCHIVE_NAME, load_slr
from backend.services.stats import summarize_latency, wilson
from ml.autsl import AUTSL_DIR, SPLIT_LABELS, load_labels, signer_of
from ml.eval_metrics import (
    bootstrap_ci,
    confusion,
    coverage_curve,
    macro_f1,
    per_class_recall,
    top_k_accuracy,
)
from ml.extract_landmarks import LANDMARK_DIR, load_clip, output_path

logger = logging.getLogger("elci.eval.slr")
MODEL_NAME = "slr_poet_autsl_vocab49"
CURVE_THRESHOLDS = tuple(round(0.05 * step, 2) for step in range(21))
TOP_K = 5
PROGRESS_EVERY = 200


@dataclass(frozen=True)
class ClipScore:
    label: int  # true AUTSL class id
    ranked: tuple[int, ...]  # vocabulary class ids, most probable first
    top1_prob: float
    decision: Decision
    slr_ms: float

    @property
    def correct(self) -> bool:
        return self.ranked[0] == self.label


def score_clips(
    slr: SlrPredictor, policy: RecognitionPolicy, clips: Iterable[tuple[HolisticClip, int]]
) -> list[ClipScore]:
    scores = []
    for count, (clip, label) in enumerate(clips, start=1):
        result = slr.predict(clip)
        scores.append(
            ClipScore(
                label=label,
                ranked=tuple(p.class_id for p in result.ranked),
                top1_prob=result.ranked[0].probability,
                decision=policy.decide(result),
                slr_ms=result.slr_ms,
            )
        )
        if count % PROGRESS_EVERY == 0:
            logger.info("scored %d clips", count)
    return scores


def _tiers(scores: Sequence[ClipScore]) -> TierCounts:
    return TierCounts(**{tier.value: sum(s.decision is tier for s in scores) for tier in Decision})


def _operating_point(scores: Sequence[ClipScore], reject_below: float) -> CoveragePoint:
    answered = [s for s in scores if s.decision is not Decision.REJECTED]
    accuracy = sum(s.correct for s in answered) / len(answered) if answered else None
    return CoveragePoint(
        threshold=reject_below, coverage=len(answered) / len(scores), accuracy=accuracy
    )


def summarize(
    in_vocab: Sequence[ClipScore],
    oov: Sequence[ClipScore],
    gloss_of: Mapping[int, str],
    signers: Sequence[str],
    policy: RecognitionPolicy,
) -> SlrSnapshot:
    if not in_vocab:
        raise ValueError("no in-vocabulary clips to score")
    labels = np.array([s.label for s in in_vocab])
    ranked = np.array([s.ranked for s in in_vocab])
    truth = [gloss_of[s.label] for s in in_vocab]
    predicted = [gloss_of[s.ranked[0]] for s in in_vocab]
    order = sorted(gloss_of.values())
    matrix = confusion(truth, predicted, order)
    confident = [s for s in in_vocab if s.decision is Decision.CONFIDENT]
    oov_confident = sum(s.decision is Decision.CONFIDENT for s in oov)
    f1 = macro_f1(truth, predicted)
    f1_ci = bootstrap_ci(
        lambda idx: macro_f1([truth[i] for i in idx], [predicted[i] for i in idx]), len(truth)
    )
    return SlrSnapshot(
        eval_set=(
            f"AUTSL official test signers, {len(in_vocab)} clips of the {len(gloss_of)} "
            f"vocabulary signs + {len(oov)} clips of other signs"
        ),
        signers=list(signers),
        classes=len(gloss_of),
        top1=wilson(int((ranked[:, 0] == labels).sum()), len(labels)),
        top5=wilson(round(top_k_accuracy(ranked, labels, TOP_K) * len(labels)), len(labels)),
        macro_f1=Estimate(value=f1, ci=f1_ci),
        tiers=_tiers(in_vocab),
        confident_precision=wilson(sum(s.correct for s in confident), len(confident)),
        oov=OovResult(
            clips=len(oov), tiers=_tiers(oov), false_accept=wilson(oov_confident, len(oov))
        ),
        per_class=sorted(
            (
                ClassRecall(label=gloss, recall=recall, n=sum(row))
                for gloss, recall, row in zip(order, per_class_recall(matrix), matrix, strict=True)
            ),
            key=lambda item: (item.recall, item.label),
        ),
        confusion=Confusion(labels=order, matrix=matrix),
        coverage=coverage_curve(
            [s.top1_prob for s in in_vocab], [s.correct for s in in_vocab], CURVE_THRESHOLDS
        ),
        operating_point=_operating_point(in_vocab, policy.thresholds.reject_below),
        slr_ms=summarize_latency([s.slr_ms for s in [*in_vocab, *oov]])
        or LatencySummary(n=0, p50=0, p95=0),
    )


def _test_clips(landmarks: Path) -> list[tuple[str, int]]:
    labels = load_labels([AUTSL_DIR / SPLIT_LABELS["test"]])
    return [(v, c) for v, c in sorted(labels.items()) if output_path(landmarks, v).exists()]


def evaluate(settings: Settings, catalog: MunicipalCatalog) -> SlrSnapshot:
    slr = load_slr(settings.models_dir / ARCHIVE_NAME, catalog.class_ids)
    policy = RecognitionPolicy.from_settings(settings)
    gloss_of = {sign.autsl_class_id: sign.gloss for sign in catalog.vocabulary}
    clips = _test_clips(LANDMARK_DIR)
    if not clips:
        raise FileNotFoundError(
            f"no AUTSL test landmarks in {LANDMARK_DIR} (make extract-landmarks)"
        )
    inside = [(v, c) for v, c in clips if c in gloss_of]
    outside = [(v, c) for v, c in clips if c not in gloss_of]

    def load(pairs: list[tuple[str, int]]) -> Iterable[tuple[HolisticClip, int]]:
        return ((load_clip(output_path(LANDMARK_DIR, v))[0], c) for v, c in pairs)

    logger.info("scoring %d vocabulary + %d other test clips", len(inside), len(outside))
    signers = sorted({s for v, _ in clips if (s := signer_of(v)) is not None})
    return summarize(
        score_clips(slr, policy, load(inside)),
        score_clips(slr, policy, load(outside)),
        gloss_of,
        signers,
        policy,
    )
