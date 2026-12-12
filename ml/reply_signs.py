"""Write the word signs the kiosk uses to play a staff reply back in TİD (sahne screen).

For every sign in the Beyaz Masa vocabulary it keeps one recording from AUTSL's held-out test
signers: the clip the model recognises correctly with the highest confidence, so the sign is
a clear, real performance. Only the arms (pose 0 and 11-16) and both hands are kept, never the
face mesh, trimmed to the frames where a hand is visible.

The output goes to gitignored `frontend/public/replay/signs.json`. It holds real signers'
landmarks, so it stays local and is never committed (same rule as `ml.replay_fixtures`).

    uv run python -m ml.reply_signs
"""

from __future__ import annotations

import json
import logging
from typing import Any

import numpy as np

from backend.config import get_settings
from backend.services.municipal_catalog import load_catalog
from backend.services.sign_recognition import RecognitionPolicy, SignRecognizer
from backend.services.slr_poet import ARCHIVE_NAME, load_slr
from ml.extract_landmarks import LANDMARK_DIR, load_clip, output_path
from ml.replay_fixtures import REPLAY_DIR, TEST_MANIFEST, Scored, _score, clip_to_frames

logger = logging.getLogger("reply_signs")
BODY = (0, 11, 12, 13, 14, 15, 16)  # nose, shoulders, elbows, wrists
DECIMALS = 3


def _points(points: list[list[float]], keep: tuple[int, ...] | None = None) -> list[list[float]]:
    chosen = [points[i] for i in keep] if keep and points else points
    return [[round(x, DECIMALS), round(y, DECIMALS)] for x, y in chosen]


def _compact(frames: list[dict[str, Any]]) -> list[dict[str, Any]]:
    with_hands = [i for i, f in enumerate(frames) if f["left_hand"] or f["right_hand"]]
    if not with_hands:
        return []
    kept = frames[with_hands[0] : with_hands[-1] + 1]
    return [
        {
            "b": _points(f["pose"], BODY),
            "l": _points(f["left_hand"]),
            "r": _points(f["right_hand"]),
        }
        for f in kept
    ]


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    settings = get_settings()
    catalog = load_catalog(settings.data_dir)
    by_class = {sign.autsl_class_id: sign for sign in catalog.vocabulary}
    slr = load_slr(settings.models_dir / ARCHIVE_NAME, catalog.class_ids)
    recognizer = SignRecognizer(slr, by_class, RecognitionPolicy.from_settings(settings))

    best: dict[str, tuple[Scored, list[dict[str, Any]]]] = {}
    for sample in json.loads(TEST_MANIFEST.read_text())["samples"]:
        path = output_path(LANDMARK_DIR, sample["video_id"])
        sign = by_class.get(sample["class_id"])
        if sign is None or not path.exists():
            continue
        frames = clip_to_frames(load_clip(path)[0])
        scored = _score(recognizer, frames, sample["video_id"], sign.gloss)
        if scored.glosses[:1] != (sign.gloss,):
            continue  # the model did not read this performance as the sign: not a clear example
        if sign.gloss not in best or scored.top1 > best[sign.gloss][0].top1:
            best[sign.gloss] = (scored, frames)

    signs = {}
    for sign in catalog.vocabulary:
        if sign.gloss not in best:
            logger.warning("no clear test clip for %s", sign.gloss)
            continue
        scored, frames = best[sign.gloss]
        signs[sign.gloss] = {
            "label_tr": sign.label_tr,
            "video_id": scored.video_id,
            "frames": _compact(frames),
        }

    REPLAY_DIR.mkdir(parents=True, exist_ok=True)
    out = REPLAY_DIR / "signs.json"
    out.write_text(json.dumps({"signs": signs}, ensure_ascii=False, separators=(",", ":")), "utf-8")
    sizes = np.array([len(s["frames"]) for s in signs.values()])
    logger.info(
        "wrote %s: %d/%d signs, %d-%d frames",
        out,
        len(signs),
        len(catalog.vocabulary),
        sizes.min(),
        sizes.max(),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
