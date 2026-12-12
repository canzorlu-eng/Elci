"""Markdown report of the latest evaluation snapshots (Roadmap Step 5.1)."""

from __future__ import annotations

from collections.abc import Sequence

from backend.schemas.metrics import (
    ClassifierEval,
    ClassifierSnapshot,
    Confusion,
    Estimate,
    EvalSnapshot,
    RagSnapshot,
    Rate,
    SlrSnapshot,
)

WORST_CLASSES = 10
TOP_CONFUSIONS = 10
CURVE_STEP = 0.1
KIND_ORDER = {"slr": 0, "classifier": 1, "rag": 2}  # the order of the pipeline


def pct(value: Rate | Estimate) -> str:
    low, high = value.ci
    return f"{value.value:.1%} (95% CI {low:.1%}–{high:.1%})"


def top_confusions(table: Confusion, limit: int) -> list[tuple[str, str, int]]:
    pairs = [
        (table.labels[i], table.labels[j], count)
        for i, row in enumerate(table.matrix)
        for j, count in enumerate(row)
        if i != j and count
    ]
    return sorted(pairs, key=lambda pair: (-pair[2], pair[0], pair[1]))[:limit]


def _slr(name: str, snap: SlrSnapshot) -> list[str]:
    tiers, oov = snap.tiers, snap.oov
    op = snap.operating_point
    lines = [
        f"## Sign recognition — `{name}`",
        "",
        f"{snap.eval_set}. Signers {', '.join(snap.signers)} were never seen in training.",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Top-1 ({snap.classes} signs, vocabulary-masked) | {pct(snap.top1)} |",
        f"| Top-5 | {pct(snap.top5)} |",
        f"| Macro-F1 (bootstrap CI) | {pct(snap.macro_f1)} |",
        f"| Tiers: confident / ambiguous / rejected | {tiers.confident} / {tiers.ambiguous}"
        f" / {tiers.rejected} |",
        f"| Precision of `confident` answers | {pct(snap.confident_precision)} |",
        f"| Policy answers (coverage) / Top-1 of those | {op.coverage:.1%} / "
        f"{(op.accuracy or 0):.1%} |",
        f"| Other signs answered `confident` (false accept) | {pct(oov.false_accept)} |",
        f"| Other signs: confident / ambiguous / rejected | {oov.tiers.confident} / "
        f"{oov.tiers.ambiguous} / {oov.tiers.rejected} |",
        f"| `slr_ms` p50 / p95 (CPU, one clip) | {snap.slr_ms.p50:.0f} / {snap.slr_ms.p95:.0f} |",
        "",
        "Lowest recall: "
        + ", ".join(f"{c.label} {c.recall:.0%} (n={c.n})" for c in snap.per_class[:WORST_CLASSES])
        + ".",
        "",
        "Most frequent confusions (true → predicted): "
        + ", ".join(f"{t} → {p} ×{n}" for t, p, n in top_confusions(snap.confusion, TOP_CONFUSIONS))
        + ".",
        "",
        "Reject-coverage curve (answer only when top-1 ≥ threshold):",
        "",
        "| Threshold | Answered | Top-1 of answered |",
        "|---:|---:|---:|",
    ]
    lines += [
        f"| {p.threshold:.2f} | {p.coverage:.1%} | "
        + (f"{p.accuracy:.1%}" if p.accuracy is not None else "—")
        + " |"
        for p in snap.coverage
        if round(p.threshold / CURVE_STEP, 6).is_integer()
    ]
    return lines


def _classifier_rows(title: str, result: ClassifierEval) -> list[str]:
    confusions = top_confusions(result.confusion, TOP_CONFUSIONS)
    return [
        f"| {title} | {result.dataset} | {pct(result.accuracy)} | {pct(result.macro_f1)} | "
        + (", ".join(f"{t} → {p} ×{n}" for t, p, n in confusions) or "none")
        + " |"
    ]


def _classifier(name: str, snap: ClassifierSnapshot) -> list[str]:
    return [
        f"## Text classifiers — `{name}`",
        "",
        "| Model | Test set | Accuracy | Macro-F1 (bootstrap CI) | Confusions |",
        "|---|---|---|---|---|",
        *_classifier_rows("Municipal category", snap.category),
        *_classifier_rows("Complaint vs praise", snap.complaint),
        "",
        f"Routing accuracy (the office the category routes to, with the 0.5 confidence floor): "
        f"{pct(snap.routing_accuracy)}.",
    ]


def _rag(name: str, snap: RagSnapshot) -> list[str]:
    return [
        f"## Retrieval — `{name}`",
        "",
        f"{snap.eval_set}.",
        "",
        "| Setting | Recall@3 | MRR@3 | `rag_ms` p50 / p95 |",
        "|---|---|---|---|",
        *(
            f"| {s.name} | {pct(s.recall_at_3)} | {s.mrr_at_3:.3f} | "
            f"{s.rag_ms.p50:.0f} / {s.rag_ms.p95:.0f} |"
            for s in snap.settings
        ),
    ]


def render_report(snapshots: Sequence[EvalSnapshot]) -> str:
    lines = [
        "# Evaluation suite (Roadmap Step 5.1)",
        "",
        "Written by `make eval` from the latest snapshot of each model in `eval_snapshots`, which",
        "the institutional dashboard also shows. Intervals are 95%: Wilson for proportions,",
        "percentile bootstrap (1000 resamples) for Macro-F1. Timings are on this machine's CPU.",
    ]
    for snapshot in sorted(snapshots, key=lambda s: (KIND_ORDER[s.metrics.kind], s.model_name)):
        metrics = snapshot.metrics
        if isinstance(metrics, SlrSnapshot):
            section = _slr(snapshot.model_name, metrics)
        elif isinstance(metrics, ClassifierSnapshot):
            section = _classifier(snapshot.model_name, metrics)
        else:
            section = _rag(snapshot.model_name, metrics)
        lines += ["", section[0], "", f"_Run {snapshot.created_at}._", *section[1:]]
    return "\n".join(lines) + "\n"
