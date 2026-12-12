"""Tests for the locked, signer-independent split manifests (Roadmap Step 1.2, FR-005, AC-004)."""

import json
from pathlib import Path

import pytest

from ml.split_signers import build_manifests, render_manifest

ROWS = {
    "train": "signer1_sample1,46\nsigner1_sample2,112\nsigner2_sample1,46\nsigner2_sample2,7\n",
    "val": "signer3_sample1,46\nsigner3_sample2,55\n",
    "test": "signer4_sample1,112\n",
}


def _csvs(tmp_path: Path, rows: dict[str, str]) -> dict[str, Path]:
    paths = {}
    for split, text in rows.items():
        paths[split] = tmp_path / f"{split}.csv"
        paths[split].write_text(text, encoding="utf-8")
    return paths


def test_signer_sets_are_pairwise_disjoint(tmp_path: Path) -> None:
    manifests = build_manifests(_csvs(tmp_path, ROWS), classes=None)

    signers = {split: set(m.signers) for split, m in manifests.items()}
    assert signers == {"train": {"signer1", "signer2"}, "val": {"signer3"}, "test": {"signer4"}}


def test_a_signer_in_two_splits_is_refused(tmp_path: Path) -> None:
    leaking = {**ROWS, "test": "signer1_sample9,112\n"}

    with pytest.raises(ValueError, match="signer1"):
        build_manifests(_csvs(tmp_path, leaking), classes=None)


def test_augmented_or_malformed_ids_are_refused(tmp_path: Path) -> None:
    augmented = {**ROWS, "train": ROWS["train"] + "signer1_sample1_aug3,46\n"}

    with pytest.raises(ValueError, match="signer1_sample1_aug3"):
        build_manifests(_csvs(tmp_path, augmented), classes=None)


def test_class_filter_keeps_only_vocabulary_signs(tmp_path: Path) -> None:
    manifests = build_manifests(_csvs(tmp_path, ROWS), classes={46, 112})

    train_ids = [sample.video_id for sample in manifests["train"].samples]
    assert train_ids == ["signer1_sample1", "signer1_sample2", "signer2_sample1"]
    assert [s.video_id for s in manifests["val"].samples] == ["signer3_sample1"]


def test_rendering_is_deterministic_and_sorted(tmp_path: Path) -> None:
    shuffled = {**ROWS, "train": "".join(reversed(ROWS["train"].splitlines(keepends=True)))}

    first = render_manifest(build_manifests(_csvs(tmp_path, ROWS), classes=None)["train"])
    second = render_manifest(build_manifests(_csvs(tmp_path, shuffled), classes=None)["train"])

    assert first == second
    document = json.loads(first)
    assert document["meta"]["clips"] == 4
    assert [s["video_id"] for s in document["samples"]][:2] == [
        "signer1_sample1",
        "signer1_sample2",
    ]
