"""Resumable MediaPipe landmark extraction for AUTSL (Roadmap Step 0.6, D17).

Colour videos are read straight from the shard zips. Each video exists on disk only as a
private temp file while it is processed. One `{video_id}.npz` is stored per clip: raw
Holistic landmarks (x, y, z) plus signer, class and frame-count metadata. Finished clips are
skipped and every file is written atomically, so the job can be killed and restarted freely.

    make extract-landmarks          # vocabulary classes, test → val → train
    uv run python -m ml.extract_landmarks --split test --limit 40 --workers 8
"""

from __future__ import annotations

import argparse
import logging
import os
import re
import tempfile
import time
import zipfile
from collections.abc import Iterable
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from backend.services.municipal_catalog import load_catalog
from backend.services.preprocessing import HolisticClip
from ml.autsl import AUTSL_DIR, SPLIT_LABELS, load_labels

VIDEO_NAME = re.compile(r"^(?P<video>(?P<signer>signer\d+)_sample\d+)_color\.mp4$")
PARTS = ("pose", "face", "right_hand", "left_hand")
LANDMARK_DIR = Path("data/landmarks")
PROGRESS_EVERY = 100
logger = logging.getLogger("extract_landmarks")


@dataclass(frozen=True)
class Job:
    shard: Path
    member: str
    video_id: str
    signer_id: str
    class_id: int


def parse_video_name(name: str) -> tuple[str, str] | None:
    """Return (video_id, signer_id) for an AUTSL colour video, None for anything else."""
    match = VIDEO_NAME.match(name)
    return (match["video"], match["signer"]) if match else None


def output_path(out_dir: Path, video_id: str) -> Path:
    return out_dir / f"{video_id}.npz"


def plan_jobs(
    shards: Iterable[Path], labels: dict[str, int], classes: set[int] | None, out_dir: Path
) -> list[Job]:
    """Labelled colour videos of the wanted classes that have no output yet, in shard order."""
    jobs = []
    for shard in shards:
        with zipfile.ZipFile(shard) as archive:
            members = archive.namelist()
        for member in members:
            parsed = parse_video_name(member)
            if parsed is None:
                continue
            video_id, signer_id = parsed
            class_id = labels.get(video_id)
            if class_id is None or (classes is not None and class_id not in classes):
                continue
            if output_path(out_dir, video_id).exists():
                continue
            jobs.append(Job(shard, member, video_id, signer_id, class_id))
    return jobs


def save_clip(out_dir: Path, job: Job, clip: HolisticClip) -> Path:
    """Write atomically: a killed run never leaves a half-written file that would be skipped."""
    out_dir.mkdir(parents=True, exist_ok=True)
    target = output_path(out_dir, job.video_id)
    arrays: dict[str, Any] = {part: getattr(clip, part).astype(np.float32) for part in PARTS}
    with tempfile.NamedTemporaryFile(dir=out_dir, suffix=".tmp", delete=False) as handle:
        np.savez_compressed(
            handle,
            video_id=np.str_(job.video_id),
            signer_id=np.str_(job.signer_id),
            class_id=np.int64(job.class_id),
            **arrays,
        )
    os.replace(handle.name, target)
    return target


def load_clip(path: Path) -> tuple[HolisticClip, dict[str, Any]]:
    with np.load(path, allow_pickle=False) as data:
        clip = HolisticClip(**{part: data[part] for part in PARTS})
        meta = {
            "video_id": str(data["video_id"]),
            "signer_id": str(data["signer_id"]),
            "class_id": int(data["class_id"]),
            "frames": int(clip.pose.shape[0]),
        }
    return clip, meta


def run_job(job: Job, out_dir: Path) -> int:
    """Extract one clip in this process; returns its frame count.

    The video is copied under a fixed name into a private temp dir (the zip member name is
    never used as a path), and a fresh landmarker is opened per clip so tracking state from
    one signer's clip can't leak into the next.
    """
    from ml.holistic_video import extract_clip, open_landmarker  # heavy: only in workers

    with tempfile.TemporaryDirectory(prefix="elci_clip_") as tmp:
        video = Path(tmp) / "clip.mp4"
        with zipfile.ZipFile(job.shard) as archive:
            video.write_bytes(archive.read(job.member))
        with open_landmarker() as landmarker:
            clip = extract_clip(video, landmarker)
    save_clip(out_dir, job, clip)
    return int(clip.pose.shape[0])


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--split", choices=sorted(SPLIT_LABELS), action="append")
    parser.add_argument("--all-classes", action="store_true", help="all 226 AUTSL classes")
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 4))
    parser.add_argument("--limit", type=int, help="stop after this many clips (quick probes)")
    parser.add_argument("--out", type=Path, default=LANDMARK_DIR)
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    splits = args.split or ["test", "val", "train"]  # eval splits first: the layout gate needs them
    classes = None if args.all_classes else set(load_catalog(Path("data")).class_ids)
    labels = load_labels(AUTSL_DIR / SPLIT_LABELS[split] for split in splits)
    shards = [shard for split in splits for shard in sorted((AUTSL_DIR / split).glob("*.zip"))]
    jobs = plan_jobs(shards, labels, classes, args.out)[: args.limit]
    logger.info(
        "%d clips to extract from %d shards with %d workers", len(jobs), len(shards), args.workers
    )

    failures, started = 0, time.monotonic()
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(run_job, job, args.out): job for job in jobs}
        for done, future in enumerate(as_completed(futures), start=1):
            try:
                future.result()
            except Exception as error:  # one bad video must not stop a multi-hour job
                failures += 1
                logger.warning("failed %s: %s", futures[future].video_id, error)
            if done % PROGRESS_EVERY == 0 or done == len(jobs):
                rate = done / (time.monotonic() - started)
                logger.info(
                    "%d/%d clips (%.1f clips/s, %d failed)", done, len(jobs), rate, failures
                )
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
