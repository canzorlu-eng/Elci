"""Extract AUTSL test-shard clips (49-sign vocabulary only) with legacy mp.solutions.holistic,
PoET's own training extractor settings (static_image_mode=True, model_complexity=2).

Usage (repo root): PYTHONPATH=. venv/bin/python extract_legacy.py <shard.zip> <out_dir>
Writes the same .npz layout as ml/extract_landmarks.py so load_clip() reads it.
"""

from __future__ import annotations

import sys
import tempfile
import zipfile
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

import numpy as np

from backend.services.municipal_catalog import load_catalog
from ml.autsl import load_labels  # noqa: F401  (signature checked below)
from ml.extract_landmarks import VIDEO_NAME

PARTS = {"pose": 33, "face": 468, "right_hand": 21, "left_hand": 21}


def _arr(lms, n: int) -> np.ndarray:
    if lms is None:
        return np.zeros((n, 3), np.float32)
    pts = lms.landmark[:n]
    return np.array([[p.x, p.y, p.z] for p in pts], np.float32)


def extract(job: tuple[str, str, str, int, str]) -> str:
    import cv2
    import mediapipe as mp

    shard, member, video_id, class_id, out_dir = job
    target = Path(out_dir) / f"{video_id}.npz"
    if target.exists():
        return video_id
    rows: dict[str, list[np.ndarray]] = {k: [] for k in PARTS}
    with tempfile.TemporaryDirectory() as tmp:
        video = Path(tmp) / "clip.mp4"
        with zipfile.ZipFile(shard) as z:
            video.write_bytes(z.read(member))
        cap = cv2.VideoCapture(str(video))
        with mp.solutions.holistic.Holistic(
            static_image_mode=True, model_complexity=2, min_detection_confidence=0.5
        ) as holistic:
            while True:
                ok, bgr = cap.read()
                if not ok:
                    break
                r = holistic.process(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
                rows["pose"].append(_arr(r.pose_landmarks, 33))
                rows["face"].append(_arr(r.face_landmarks, 468))
                rows["right_hand"].append(_arr(r.right_hand_landmarks, 21))
                rows["left_hand"].append(_arr(r.left_hand_landmarks, 21))
        cap.release()
    np.savez_compressed(
        target,
        video_id=np.str_(video_id),
        signer_id=np.str_(video_id.split("_")[0]),
        class_id=np.int64(class_id),
        **{k: np.stack(v) for k, v in rows.items()},
    )
    return video_id


def main() -> None:
    shard, out_dir = Path(sys.argv[1]), Path(sys.argv[2])
    out_dir.mkdir(parents=True, exist_ok=True)
    vocab = set(load_catalog(Path("data")).class_ids)
    labels: dict[str, int] = {}
    for line in Path("data/raw/autsl/test_labels.csv").read_text().splitlines():
        vid, cls = line.split(",")[:2]
        if cls.strip().isdigit():
            labels[vid.strip()] = int(cls)
    with zipfile.ZipFile(shard) as z:
        names = z.namelist()
    jobs = []
    for name in names:
        m = VIDEO_NAME.match(name)
        if m and labels.get(m["video"]) in vocab:
            jobs.append((str(shard), name, m["video"], labels[m["video"]], str(out_dir)))
    print(f"{len(jobs)} vocabulary clips", flush=True)
    with ProcessPoolExecutor(
        max_workers=int(__import__("os").environ.get("WORKERS", "2")),
        mp_context=get_context("spawn"),
    ) as pool:
        for i, vid in enumerate(pool.map(extract, jobs), 1):
            if i % 20 == 0:
                print(f"{i}/{len(jobs)} {vid}", flush=True)
    print("done", flush=True)


if __name__ == "__main__":
    main()
