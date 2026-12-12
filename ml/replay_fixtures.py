"""Write landmark fixtures for the kiosk's `?replay=<name>` demo backup (Roadmap Step 2.6).

Fixtures come from AUTSL's held-out test signers, whom the model never saw in training.
Each one is scored through the real endpoint path (`RecognizeRequest` → `SignRecognizer`),
so the replay behaves as the live kiosk would:

- `<gloss>.json` for each demo-phrase sign: its most confident, correct clip;
- `ambiguous.json`: a clip answered with Top-3 that includes the right sign;
- `no_hands.json`: a demo clip with the hands removed (must be rejected).

The output goes to gitignored `frontend/public/replay/`. The files hold real signers' landmarks,
including the face mesh, so they stay local and are never committed.

    uv run python -m ml.replay_fixtures
"""

from __future__ import annotations

import json
import logging
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from backend.config import get_settings
from backend.schemas.sign import COORD_MAX, COORD_MIN, RecognizeRequest
from backend.services.confidence_policy import Thresholds
from backend.services.municipal_catalog import load_catalog
from backend.services.preprocessing import HolisticClip
from backend.services.sign_recognition import SignRecognizer
from backend.services.slr_poet import ARCHIVE_NAME, load_slr
from ml.extract_landmarks import LANDMARK_DIR, load_clip, output_path

logger = logging.getLogger("replay_fixtures")
REPLAY_DIR = Path("frontend/public/replay")
TEST_MANIFEST = Path("ml/manifests/test.json")
DEMO_GLOSSES = ("CUZDAN", "KIMLIK", "YOK", "DUN")  # demo phrase, Roadmap D15
DECIMALS = 4  # same rounding as the browser (landmarkFrames.ts)
PARTS = ("pose", "face", "left_hand", "right_hand")

Frame = dict[str, list[list[float]]]


@dataclass(frozen=True)
class Scored:
    video_id: str
    gloss: str  # the true sign
    decision: str
    top1: float
    glosses: tuple[str, ...]  # what the citizen is shown, best first


def _points(part: NDArray[np.floating]) -> list[list[float]]:
    if not part.any():
        return []
    xy = np.clip(part[:, :2], COORD_MIN, COORD_MAX).round(DECIMALS)
    return [[float(x), float(y)] for x, y in xy]


def clip_to_frames(clip: HolisticClip) -> list[Frame]:
    """API-shaped frames, exactly as the browser would send them."""
    return [
        {part: _points(getattr(clip, part)[index]) for part in PARTS}
        for index in range(len(clip.pose))
    ]


def strip_hands(frames: Sequence[Frame]) -> list[Frame]:
    return [{**frame, "left_hand": [], "right_hand": []} for frame in frames]


def pick_confident(scored: Iterable[Scored]) -> Scored | None:
    correct = [s for s in scored if s.decision == "confident" and s.glosses[:1] == (s.gloss,)]
    return max(correct, key=lambda s: s.top1, default=None)


def pick_ambiguous(scored: Iterable[Scored]) -> Scored | None:
    offered = [s for s in scored if s.decision == "ambiguous" and s.gloss in s.glosses]
    return max(offered, key=lambda s: s.top1, default=None)


def _score(recognizer: SignRecognizer, frames: list[Frame], video_id: str, gloss: str) -> Scored:
    request = RecognizeRequest.model_validate(
        {"session_id": "replay", "kiosk_point": "replay", "frames": frames}
    )
    response = recognizer.recognize(request).response
    shown = [response.selected] if response.selected else list(response.candidates)
    return Scored(
        video_id=video_id,
        gloss=gloss,
        decision=response.decision,
        top1=shown[0].confidence if shown else 0.0,
        glosses=tuple(sign.gloss for sign in shown),
    )


def _write(name: str, frames: list[Frame], source: dict[str, Any]) -> None:
    REPLAY_DIR.mkdir(parents=True, exist_ok=True)
    payload = {"name": name, "source": source, "frames": frames}
    (REPLAY_DIR / f"{name}.json").write_text(json.dumps(payload, separators=(",", ":")))
    logger.info("wrote %s (%d frames; %s)", name, len(frames), source)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    settings = get_settings()
    catalog = load_catalog(settings.data_dir)
    by_class = {sign.autsl_class_id: sign for sign in catalog.vocabulary}
    thresholds = Thresholds(
        settings.slr_confident_min, settings.slr_margin_min, settings.slr_reject_below
    )
    slr = load_slr(settings.models_dir / ARCHIVE_NAME, catalog.class_ids)
    recognizer = SignRecognizer(slr, by_class, thresholds)

    scored: list[tuple[Scored, list[Frame]]] = []
    for sample in json.loads(TEST_MANIFEST.read_text())["samples"]:
        path = output_path(LANDMARK_DIR, sample["video_id"])
        if path.exists():
            frames = clip_to_frames(load_clip(path)[0])
            gloss = by_class[sample["class_id"]].gloss
            scored.append((_score(recognizer, frames, sample["video_id"], gloss), frames))

    frames_of = {s.video_id: frames for s, frames in scored}
    results = [s for s, _ in scored]
    for gloss in DEMO_GLOSSES:
        best = pick_confident(s for s in results if s.gloss == gloss)
        if best is None:
            logger.warning("no confident, correct test clip for %s", gloss)
            continue
        source = {"video_id": best.video_id, "gloss": gloss, "expected": "confident"}
        _write(gloss.lower(), frames_of[best.video_id], source)
        if gloss == DEMO_GLOSSES[0]:
            no_hands = {**source, "expected": "rejected (hands removed)"}
            _write("no_hands", strip_hands(frames_of[best.video_id]), no_hands)

    ambiguous = pick_ambiguous(results)
    if ambiguous is not None:
        source = {"video_id": ambiguous.video_id, "gloss": ambiguous.gloss, "expected": "ambiguous"}
        _write("ambiguous", frames_of[ambiguous.video_id], source)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
