"""Locked, signer-independent split manifests (Roadmap Step 1.2, FR-005, AC-004).

The split is AUTSL's official one, verified rather than re-drawn. PoET was pre-trained on
AUTSL's train signers, so any re-split would leak those signers into our val/test sets and
inflate every metric. Manifests list raw sample ids only. Augmentation happens later and
only on train, and any non-raw id here is refused.

    uv run python -m ml.split_signers            # vocabulary classes only (default)
    uv run python -m ml.split_signers --all-classes
"""

from __future__ import annotations

import argparse
import json
import logging
from dataclasses import dataclass
from pathlib import Path

from backend.services.municipal_catalog import load_catalog
from ml.autsl import AUTSL_DIR, SPLIT_LABELS, load_labels, signer_of

logger = logging.getLogger("split_signers")
MANIFEST_DIR = Path("ml/manifests")
SOURCE = "AUTSL official signer-independent split (verified, not re-drawn)"


@dataclass(frozen=True)
class Sample:
    video_id: str
    signer_id: str
    class_id: int


@dataclass(frozen=True)
class Manifest:
    split: str
    classes: str
    samples: tuple[Sample, ...]

    @property
    def signers(self) -> tuple[str, ...]:
        return tuple(sorted({sample.signer_id for sample in self.samples}))


def _samples(labels: dict[str, int], classes: set[int] | None) -> tuple[Sample, ...]:
    samples = []
    for video_id, class_id in sorted(labels.items()):
        signer = signer_of(video_id)
        if signer is None:
            raise ValueError(f"not a raw AUTSL sample id (augmented or malformed): {video_id!r}")
        if classes is None or class_id in classes:
            samples.append(Sample(video_id, signer, class_id))
    return tuple(samples)


def _require_disjoint_signers(signers: dict[str, set[str]]) -> None:
    names = sorted(signers)
    for i, first in enumerate(names):
        for second in names[i + 1 :]:
            shared = signers[first] & signers[second]
            if shared:
                raise ValueError(f"signers in both {first} and {second}: {sorted(shared)}")


def build_manifests(label_csvs: dict[str, Path], classes: set[int] | None) -> dict[str, Manifest]:
    """One manifest per split; refuses signer overlap even outside the class filter."""
    labels = {split: load_labels([path]) for split, path in label_csvs.items()}
    all_signers = {
        split: {signer_of(video_id) or video_id for video_id in split_labels}
        for split, split_labels in labels.items()
    }
    _require_disjoint_signers(all_signers)
    scope = "all" if classes is None else "vocab_ibb"
    return {
        split: Manifest(split, scope, _samples(split_labels, classes))
        for split, split_labels in labels.items()
    }


def render_manifest(manifest: Manifest) -> str:
    """Byte-stable JSON: same labels in, same bytes out, whatever the input row order."""
    document = {
        "meta": {
            "source": SOURCE,
            "split": manifest.split,
            "classes": manifest.classes,
            "clips": len(manifest.samples),
            "signers": list(manifest.signers),
        },
        "samples": [
            {"video_id": s.video_id, "signer_id": s.signer_id, "class_id": s.class_id}
            for s in manifest.samples
        ],
    }
    return json.dumps(document, ensure_ascii=False, indent=1) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--all-classes", action="store_true", help="keep all 226 AUTSL classes")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    classes = None if args.all_classes else set(load_catalog(Path("data")).class_ids)
    csvs = {split: AUTSL_DIR / name for split, name in SPLIT_LABELS.items()}
    MANIFEST_DIR.mkdir(parents=True, exist_ok=True)
    for split, manifest in build_manifests(csvs, classes).items():
        (MANIFEST_DIR / f"{split}.json").write_text(render_manifest(manifest), encoding="utf-8")
        logger.info("%s: %d clips, %d signers", split, len(manifest.samples), len(manifest.signers))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
