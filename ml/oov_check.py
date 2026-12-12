"""How does the kiosk answer signs outside its vocabulary? (Roadmap risk register, D10)

The logits are masked to the 49 İBB signs before softmax, so an out-of-vocabulary (OOV)
sign is always mapped onto some vocabulary sign, possibly with high confidence. This
check scores held-out test clips of the other 177 AUTSL classes through the same SLR and
confidence policy as the endpoint and reports:

- how often an OOV sign is answered **confident** (a false accept), ambiguous or rejected;
- what a floor on `vocab_mass` (the unmasked probability inside the vocabulary) would
  catch, and what it would cost in-vocabulary signs.

It scores the 3-tier policy alone, without the floor, so the sweep shows what each floor
adds; production applies `slr_vocab_mass_min` (0.10, D19).

    make extract-landmarks ARGS="--split test --all-classes --limit 600"
    uv run python -m ml.oov_check
"""

from __future__ import annotations

import logging
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from backend.config import get_settings
from backend.services.confidence_policy import Decision, decide
from backend.services.municipal_catalog import load_catalog
from backend.services.sign_recognition import RecognitionPolicy
from backend.services.slr_poet import ARCHIVE_NAME, load_slr
from ml.autsl import AUTSL_DIR, SPLIT_LABELS, load_labels, signer_of
from ml.extract_landmarks import LANDMARK_DIR, load_clip, output_path

logger = logging.getLogger("oov_check")
REPORT = Path("ml/reports/oov_check.md")
MASS_FLOORS = (0.05, 0.1, 0.2, 0.3, 0.5)
TIERS = ("confident", "ambiguous", "rejected")


@dataclass(frozen=True)
class Row:
    decision: str
    vocab_mass: float
    in_vocab: bool
    correct: bool  # in-vocabulary clips only: top-1 is the true sign


@dataclass(frozen=True)
class SweepRow:
    threshold: float
    oov_confident_caught: float  # share of confident OOV answers the floor would reject
    oov_caught: float
    in_vocab_lost: float  # share of in-vocabulary clips the floor would reject
    in_vocab_correct_confident_lost: float


def _share(count: int, total: int) -> float:
    return count / total if total else 0.0


def decision_shares(rows: Sequence[Row]) -> dict[str, float]:
    return {tier: _share(sum(r.decision == tier for r in rows), len(rows)) for tier in TIERS}


def sweep(rows: Sequence[Row], floors: Iterable[float]) -> list[SweepRow]:
    oov = [r for r in rows if not r.in_vocab]
    oov_confident = [r for r in oov if r.decision == "confident"]
    vocab = [r for r in rows if r.in_vocab]
    good = [r for r in vocab if r.correct and r.decision == "confident"]

    def caught(group: Sequence[Row], floor: float) -> float:
        return _share(sum(r.vocab_mass < floor for r in group), len(group))

    return [
        SweepRow(
            threshold=floor,
            oov_confident_caught=caught(oov_confident, floor),
            oov_caught=caught(oov, floor),
            in_vocab_lost=caught(vocab, floor),
            in_vocab_correct_confident_lost=caught(good, floor),
        )
        for floor in floors
    ]


def render_report(rows: Sequence[Row], sweep_rows: Sequence[SweepRow], note: str) -> str:
    oov, vocab = [r for r in rows if not r.in_vocab], [r for r in rows if r.in_vocab]
    oov_shares, vocab_shares = decision_shares(oov), decision_shares(vocab)
    lines = [
        "# Out-of-vocabulary check (held-out AUTSL test signers)",
        "",
        f"Sample: {note}",
        "",
        "| | value |",
        "|---|---|",
        f"| in-vocabulary clips | {len(vocab)} |",
        f"| out-of-vocabulary clips | {len(oov)} |",
        f"| OOV answered **confident** (false accept) | {oov_shares['confident']:.1%} |",
        f"| OOV answered ambiguous (Top-3 of wrong signs) | {oov_shares['ambiguous']:.1%} |",
        f"| OOV rejected | {oov_shares['rejected']:.1%} |",
        f"| in-vocabulary confident / ambiguous / rejected | {vocab_shares['confident']:.1%} / "
        f"{vocab_shares['ambiguous']:.1%} / {vocab_shares['rejected']:.1%} |",
        "",
        "## What a `vocab_mass` floor adds (production: `slr_vocab_mass_min`, 0.10)",
        "",
        "| floor | confident OOV caught | all OOV caught | in-vocab rejected | "
        "correct confident in-vocab rejected |",
        "|---|---|---|---|---|",
    ]
    lines += [
        f"| {s.threshold:.2f} | {s.oov_confident_caught:.1%} | {s.oov_caught:.1%} | "
        f"{s.in_vocab_lost:.1%} | {s.in_vocab_correct_confident_lost:.1%} |"
        for s in sweep_rows
    ]
    return "\n".join(lines) + "\n"


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    settings = get_settings()
    catalog = load_catalog(settings.data_dir)
    vocab = set(catalog.class_ids)
    thresholds = RecognitionPolicy.from_settings(settings).thresholds
    slr = load_slr(settings.models_dir / ARCHIVE_NAME, catalog.class_ids)
    rows, signers = [], set()
    for video_id, class_id in sorted(load_labels([AUTSL_DIR / SPLIT_LABELS["test"]]).items()):
        path = output_path(LANDMARK_DIR, video_id)
        if not path.exists():
            continue
        result = slr.predict(load_clip(path)[0])
        decision = decide([p.probability for p in result.ranked], thresholds)
        in_vocab = class_id in vocab
        if not in_vocab:
            signers.add(signer_of(video_id))
        rows.append(
            Row(
                decision=Decision(decision).value,
                vocab_mass=result.vocab_mass,
                in_vocab=in_vocab,
                correct=in_vocab and result.ranked[0].class_id == class_id,
            )
        )
    note = (
        f"OOV clips come from {len(signers)} of the 6 held-out test signers "
        "(the first ones in shard order); in-vocabulary clips cover all 6"
    )
    REPORT.write_text(render_report(rows, sweep(rows, MASS_FLOORS), note))
    logger.info("%s", REPORT.read_text())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
