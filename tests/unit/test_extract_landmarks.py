"""Tests for the resumable landmark extraction job (Roadmap Step 0.6)."""

import zipfile
from pathlib import Path

import numpy as np
import pytest

from backend.services.preprocessing import HolisticClip
from ml.autsl import load_labels
from ml.extract_landmarks import (
    Job,
    load_clip,
    parse_video_name,
    plan_jobs,
    run_job,
    save_clip,
)


def _clip(frames: int = 5) -> HolisticClip:
    rng = np.random.default_rng(3)
    return HolisticClip(
        pose=rng.random((frames, 33, 3)),
        face=rng.random((frames, 478, 3)),
        right_hand=rng.random((frames, 21, 3)),
        left_hand=np.zeros((frames, 21, 3)),
    )


def _shard(tmp_path: Path, names: list[str]) -> Path:
    path = tmp_path / "shard_001.zip"
    with zipfile.ZipFile(path, "w") as archive:
        for name in names:
            archive.writestr(name, b"video")
    return path


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("signer14_sample100_color.mp4", ("signer14_sample100", "signer14")),
        ("signer3_sample7_color.mp4", ("signer3_sample7", "signer3")),
        ("signer14_sample100_depth.mp4", None),
        ("../signer14_sample100_color.mp4", None),
        ("notes.txt", None),
    ],
)
def test_parse_video_name(name: str, expected: tuple[str, str] | None) -> None:
    assert parse_video_name(name) == expected


def test_load_labels_merges_headerless_csvs(tmp_path: Path) -> None:
    (tmp_path / "a.csv").write_text("signer1_sample1,46\nsigner1_sample2,112\n", encoding="utf-8")
    (tmp_path / "b.csv").write_text("signer2_sample9,55\n", encoding="utf-8")

    labels = load_labels([tmp_path / "a.csv", tmp_path / "b.csv"])

    assert labels == {"signer1_sample1": 46, "signer1_sample2": 112, "signer2_sample9": 55}


def test_load_labels_rejects_conflicting_duplicates(tmp_path: Path) -> None:
    (tmp_path / "a.csv").write_text("signer1_sample1,46\nsigner1_sample1,47\n", encoding="utf-8")

    with pytest.raises(ValueError, match="signer1_sample1"):
        load_labels([tmp_path / "a.csv"])


def test_plan_keeps_labelled_colour_videos_of_wanted_classes(tmp_path: Path) -> None:
    shard = _shard(
        tmp_path,
        [
            "signer1_sample1_color.mp4",  # wanted class
            "signer1_sample1_depth.mp4",  # depth stream: never used
            "signer1_sample2_color.mp4",  # class not in the vocabulary
            "signer1_sample3_color.mp4",  # no label at all
        ],
    )
    labels = {"signer1_sample1": 46, "signer1_sample2": 99}

    jobs = plan_jobs([shard], labels, classes={46}, out_dir=tmp_path / "out")

    assert jobs == [Job(shard, "signer1_sample1_color.mp4", "signer1_sample1", "signer1", 46)]


def test_plan_without_class_filter_keeps_every_labelled_video(tmp_path: Path) -> None:
    shard = _shard(tmp_path, ["signer1_sample1_color.mp4", "signer1_sample2_color.mp4"])

    jobs = plan_jobs([shard], {"signer1_sample1": 46, "signer1_sample2": 99}, None, tmp_path)

    assert [job.video_id for job in jobs] == ["signer1_sample1", "signer1_sample2"]


def test_plan_skips_videos_already_extracted(tmp_path: Path) -> None:
    shard = _shard(tmp_path, ["signer1_sample1_color.mp4", "signer1_sample2_color.mp4"])
    out_dir = tmp_path / "out"
    save_clip(out_dir, Job(shard, "x", "signer1_sample1", "signer1", 46), _clip())

    jobs = plan_jobs([shard], {"signer1_sample1": 46, "signer1_sample2": 46}, {46}, out_dir)

    assert [job.video_id for job in jobs] == ["signer1_sample2"]


def test_saved_clip_round_trips_with_metadata(tmp_path: Path) -> None:
    clip = _clip(frames=7)
    job = Job(tmp_path / "s.zip", "signer4_sample2_color.mp4", "signer4_sample2", "signer4", 112)

    path = save_clip(tmp_path, job, clip)
    loaded, meta = load_clip(path)

    np.testing.assert_allclose(loaded.pose, clip.pose, atol=1e-6)
    np.testing.assert_allclose(loaded.face, clip.face, atol=1e-6)
    assert meta == {
        "video_id": "signer4_sample2",
        "signer_id": "signer4",
        "class_id": 112,
        "frames": 7,
    }
    assert [p.name for p in tmp_path.iterdir()] == ["signer4_sample2.npz"]  # no temp leftovers


@pytest.mark.slow
@pytest.mark.skipif(
    not Path("frontend/public/mediapipe/holistic_landmarker.task").exists(),
    reason="run `make fetch-models` first",
)
def test_run_job_extracts_a_zipped_video_into_a_landmark_file(tmp_path: Path) -> None:
    cv2 = pytest.importorskip("cv2")
    video = tmp_path / "source.mp4"
    writer = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"mp4v"), 30, (96, 96))
    for _ in range(4):
        writer.write(np.full((96, 96, 3), 128, dtype=np.uint8))
    writer.release()
    shard = tmp_path / "shard.zip"
    with zipfile.ZipFile(shard, "w") as archive:
        archive.write(video, "signer9_sample1_color.mp4")
    job = Job(shard, "signer9_sample1_color.mp4", "signer9_sample1", "signer9", 46)

    frames = run_job(job, tmp_path / "out")

    _, meta = load_clip(tmp_path / "out" / "signer9_sample1.npz")
    assert frames == 4
    assert meta["class_id"] == 46
