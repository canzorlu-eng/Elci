"""Evaluate PoET on İşaretçe dictionary GIFs (one unseen signer, dictionary-standard variants).

Evaluation only: the GIFs are "all rights reserved" and stay in gitignored data/raw/isaretce/.
Each GIF is run as-is and horizontally mirrored (to detect a mirrored or left-dominant
recording). Landmarks come from legacy mp.solutions.holistic with PoET's own settings.

    PYTHONPATH=. python ml/diagnostics/isaretce_eval.py data/raw/isaretce <cache_dir> <report.md>
"""

from __future__ import annotations

import json
import os
import sys
import types
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

PARTS = ("pose", "face", "right_hand", "left_hand")
SIZES = {"pose": 33, "face": 468, "right_hand": 21, "left_hand": 21}


def _frames(gif: Path) -> list[np.ndarray]:
    from PIL import Image, ImageSequence

    frames = []
    with Image.open(gif) as im:
        for frame in ImageSequence.Iterator(im):
            rgba = frame.convert("RGBA")
            white = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
            frames.append(np.array(Image.alpha_composite(white, rgba).convert("RGB")))
    return frames


def _arr(lms, n: int) -> np.ndarray:
    if lms is None:
        return np.zeros((n, 3), np.float32)
    return np.array([[p.x, p.y, p.z] for p in lms.landmark[:n]], np.float32)


def extract(job: tuple[str, str, bool]) -> str:
    import mediapipe as mp

    gif, target, mirror = job
    if Path(target).exists():
        return target
    rows: dict[str, list[np.ndarray]] = {k: [] for k in PARTS}
    with mp.solutions.holistic.Holistic(
        static_image_mode=True, model_complexity=2, min_detection_confidence=0.5
    ) as holistic:
        for rgb in _frames(Path(gif)):
            image = np.ascontiguousarray(rgb[:, ::-1]) if mirror else rgb
            r = holistic.process(image)
            rows["pose"].append(_arr(r.pose_landmarks, 33))
            rows["face"].append(_arr(r.face_landmarks, 468))
            rows["right_hand"].append(_arr(r.right_hand_landmarks, 21))
            rows["left_hand"].append(_arr(r.left_hand_landmarks, 21))
    np.savez_compressed(target, **{k: np.stack(v) for k, v in rows.items()})
    return target


def main() -> None:
    import torch
    from domain_gap_probe import load_checkpoint, softmax

    from backend.config import get_settings
    from backend.services.confidence_policy import Decision, decide
    from backend.services.preprocessing import HolisticClip, poet_features
    from backend.services.sign_recognition import RecognitionPolicy
    from ml.poet_local import POET_CHECKPOINT, build_model, load_poet_module

    gif_dir, cache, report = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    cache.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((gif_dir / "manifest.json").read_text(encoding="utf-8"))
    vocab_rows = json.loads(Path("data/vocab_ibb.json").read_text(encoding="utf-8"))
    vocab_rows = vocab_rows["signs"] if isinstance(vocab_rows, dict) else vocab_rows
    word_to_id = {r["label_tr"]: int(r["autsl_class_id"]) for r in vocab_rows}
    id_to_word = {v: k for k, v in word_to_id.items()}
    en = json.loads(Path("models/poet/AUTSL/labels.json").read_text(encoding="utf-8"))

    jobs = []
    for item in manifest:
        for mirror in (False, True):
            tag = "mirror" if mirror else "orig"
            jobs.append(
                (
                    str(gif_dir / item["file"]),
                    str(cache / f"{Path(item['file']).stem}.{tag}.npz"),
                    mirror,
                )
            )
    with ProcessPoolExecutor(
        int(os.environ.get("WORKERS", "2")), mp_context=get_context("spawn")
    ) as pool:
        for i, _ in enumerate(pool.map(extract, jobs), 1):
            if i % 20 == 0:
                print(f"extracted {i}/{len(jobs)}", flush=True)

    checkpoint = load_checkpoint(POET_CHECKPOINT)
    poet = load_poet_module()
    model = build_model(poet, checkpoint)
    prep = types.SimpleNamespace(**checkpoint["data_preprocessing"])
    vocab = np.array(sorted(word_to_id.values()))
    policy = RecognitionPolicy.from_settings(get_settings())

    rows, stats = [], {"orig": [], "mirror": []}
    for item in manifest:
        true_id = word_to_id[item["word"]]
        cells = []
        for tag in ("orig", "mirror"):
            with np.load(cache / f"{Path(item['file']).stem}.{tag}.npz") as d:
                clip = HolisticClip(**{p: d[p] for p in PARTS})
            hands = float(
                (clip.right_hand.any(axis=(1, 2)) | clip.left_hand.any(axis=(1, 2))).mean()
            )
            x = poet.preprocess(prep, mediapipeFeature=poet_features(clip))
            with torch.no_grad():
                logits = model(x[None], "cpu").numpy()
            full = softmax(logits)[0]
            vp = softmax(logits[:, vocab])[0]
            order = np.argsort(-vp)
            ranked = vocab[order]
            rank = int(np.where(ranked == true_id)[0][0]) + 1
            mass = float(full[vocab].sum())
            if mass < policy.vocab_mass_min:
                decision = Decision.REJECTED
            else:
                decision = decide(sorted(vp.tolist(), reverse=True)[:3], policy.thresholds)
            top226 = int(np.argmax(full))
            stats[tag].append((rank, decision, ranked[0] == true_id))
            cells.append(
                f"{id_to_word[int(ranked[0])]} {vp[order[0]]:.0%} | {rank} | {mass:.2f} | "
                f"{decision.value} | "
                f"{en.get(str(top226), top226)} | {hands:.0%}"
            )
        rows.append(f"| {item['title']} | " + " | ".join(cells) + " |")

    def summary(tag: str) -> str:
        s = stats[tag]
        n = len(s)
        top1 = sum(r == 1 for r, _, _ in s)
        top3 = sum(r <= 3 for r, _, _ in s)
        conf = [ok for _, d, ok in s if d is Decision.CONFIDENT]
        wrong_conf = sum(not ok for ok in conf)
        rej = sum(d is Decision.REJECTED for _, d, _ in s)
        return (
            f"| {tag} | {n} | {top1} ({top1 / n:.0%}) | {top3} ({top3 / n:.0%}) | "
            f"{len(conf)} | {wrong_conf} | {rej} |"
        )

    header = (
        "| Variant | ORIG top-1 | rank | vocab_mass | decision | 226-class top-1 | hand frames "
        "| MIRROR top-1 | rank | vocab_mass | decision | 226-class top-1 | hand frames |\n"
        "|---|---|---:|---:|---|---|---:|---|---:|---:|---|---|---:|"
    )
    text = "\n".join(
        [
            "# PoET on İşaretçe dictionary GIFs (evaluation only)",
            "",
            "| Input | Variants | Top-1 | Top-3 | confident | wrong & confident | rejected |",
            "|---|---:|---:|---:|---:|---:|---:|",
            summary("orig"),
            summary("mirror"),
            "",
            header,
            *rows,
            "",
        ]
    )
    report.write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
