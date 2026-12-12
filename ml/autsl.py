"""AUTSL layout shared by the data tools: label files, sample ids, raw-data location."""

from __future__ import annotations

import csv
import re
from collections.abc import Iterable
from pathlib import Path

AUTSL_DIR = Path("data/raw/autsl")
SPLIT_LABELS = {
    "train": "train_labels.csv",
    "val": "validation_labels.csv",
    "test": "test_labels.csv",
}
SAMPLE_ID = re.compile(r"^(?P<signer>signer\d+)_sample\d+$")


def signer_of(video_id: str) -> str | None:
    """Signer of a raw AUTSL sample id; None for anything else (e.g. augmented copies)."""
    match = SAMPLE_ID.match(video_id)
    return match["signer"] if match else None


def load_labels(paths: Iterable[Path]) -> dict[str, int]:
    """Merge headerless `video_id,class_id` CSVs; a video with two different labels is an error."""
    labels: dict[str, int] = {}
    for path in paths:
        with path.open(encoding="utf-8", newline="") as handle:
            for video_id, class_id in csv.reader(handle):
                label = int(class_id)
                if labels.setdefault(video_id, label) != label:
                    raise ValueError(
                        f"conflicting labels for {video_id}: {labels[video_id]}, {label}"
                    )
    return labels
