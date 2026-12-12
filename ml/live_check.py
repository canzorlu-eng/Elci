"""Live-camera diagnosis: where does accuracy go between AUTSL (95.9%) and the kiosk?

Four checks, each isolating one layer of camera → browser MediaPipe → backend → PoET:

``score``      Score sessions downloaded from the kiosk's ``?debug=1`` panel: per capture the
               frame rate and hand detection the browser saw, the vocabulary Top-3 the citizen
               was shown, and PoET's Top-5 over all 226 AUTSL classes (a sign outside the
               vocabulary, or a confusable variant, shows up there).
``compare``    The same video through the Python path (``ml/holistic_video.py``, as in the
               95.9% gate) and through the browser (``/kiosk?video=1&every=1`` session file).
               Same answer → the browser is fine and the gap is the camera or the signing.
``export``     Copy AUTSL test-signer videos of the vocabulary to a local folder, named
               ``<GLOSS>_<video>.mp4`` so the kiosk's ``?video=1`` mode labels them itself.
``simulate``   Re-score AUTSL test landmarks at a lower frame rate and with hands dropped in
               random frames: how much of the live gap fps and lost hands can explain.

Everything stays on this machine: sessions hold landmarks only (no video, KVKK), exported
videos go to gitignored ``data/live_check/``. AUTSL is licensed for research use only.

    uv run python -m ml.live_check score data/live_check/elci_capture_*.json
    uv run python -m ml.live_check export --per-sign 2
    uv run python -m ml.live_check compare --video data/live_check/videos/CUZDAN_x.mp4 \\
        --session data/live_check/elci_capture_x.json
    uv run python -m ml.live_check simulate
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import shutil
import subprocess
import tempfile
import zipfile
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from backend.config import get_settings
from backend.schemas.sign import LandmarkFrame
from backend.services.confidence_policy import Decision
from backend.services.municipal_catalog import load_catalog
from backend.services.preprocessing import HolisticClip
from backend.services.sign_recognition import RecognitionPolicy, clip_from_frames, has_hands
from backend.services.slr_poet import ARCHIVE_NAME, SlrService, load_slr
from ml.autsl import AUTSL_DIR, SPLIT_LABELS, load_labels

logger = logging.getLogger("live_check")
OUT_DIR = Path("data/live_check")  # under gitignored data/live_check/
SIGN_LIST = AUTSL_DIR / "SignList_ClassId_TR_EN.csv"
SESSION_KIND = "elci_capture_session"  # frontend/src/features/kiosk/debugEntries.ts
FULL_TOP = 5
SIM_STEPS = (1, 2, 3, 4)  # keep every n-th frame: 30, 15, 10, 7.5 fps
SIM_DROPS = (0.0, 0.1, 0.25)  # share of frames whose hands MediaPipe "missed"
REFERENCE_FPS = 30.0


# ---- pure helpers (unit tested) -------------------------------------------------------------


@dataclass(frozen=True)
class ClipStats:
    frames: int
    pose: float
    right_hand: float
    left_hand: float
    any_hand: float


def clip_stats(clip: HolisticClip) -> ClipStats:
    def share(part: NDArray[np.floating]) -> NDArray[np.bool_]:
        return np.asarray(part.reshape(len(part), -1).any(axis=1))

    right, left = share(clip.right_hand), share(clip.left_hand)
    return ClipStats(
        frames=len(clip.pose),
        pose=round(float(share(clip.pose).mean()), 3),
        right_hand=round(float(right.mean()), 3),
        left_hand=round(float(left.mean()), 3),
        any_hand=round(float((right | left).mean()), 3),
    )


def degrade(clip: HolisticClip, step: int, drop: float, rng: np.random.Generator) -> HolisticClip:
    """Keep every `step`-th frame and blank both hands in a `drop` share of the rest."""
    parts = {
        name: np.array(getattr(clip, name)[::step])
        for name in ("pose", "face", "right_hand", "left_hand")
    }
    if drop > 0:
        lost = rng.random(len(parts["pose"])) < drop
        parts["right_hand"][lost] = 0
        parts["left_hand"][lost] = 0
    return HolisticClip(**parts)


def load_session(path: Path) -> list[dict[str, Any]]:
    """Captures of one kiosk `?debug=1` download, each with its landmark frames."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("kind") != SESSION_KIND:
        raise ValueError(f"{path.name}: not a kiosk capture session ({SESSION_KIND})")
    captures: list[dict[str, Any]] = data["captures"]
    return captures


def frames_of(capture: Mapping[str, Any]) -> list[LandmarkFrame]:
    return [LandmarkFrame.model_validate(frame) for frame in capture["frames"]]


def sign_names(path: Path = SIGN_LIST) -> dict[int, str]:
    """AUTSL class id → Turkish name, for Top-5 over all classes; empty if not fetched."""
    if not path.exists():
        return {}
    with path.open(encoding="utf-8", newline="") as handle:
        return {int(row["ClassId"]): row["TR"] for row in csv.DictReader(handle)}


def _softmax(logits: NDArray[np.float64]) -> NDArray[np.float64]:
    shifted = np.exp(logits - logits.max())
    result: NDArray[np.float64] = shifted / shifted.sum()
    return result


@dataclass(frozen=True)
class Scored:
    decision: str
    shown: tuple[str, ...]  # vocabulary glosses the citizen saw, best first
    top1_prob: float
    vocab_mass: float
    full_top: tuple[tuple[str, float], ...]  # all 226 classes, unmasked


def score_clip(
    slr: SlrService,
    policy: RecognitionPolicy,
    gloss_of: Mapping[int, str],
    names: Mapping[int, str],
    clip: HolisticClip,
) -> Scored:
    result = slr.predict(clip)
    decision = policy.decide(result)
    count = {Decision.CONFIDENT: 1, Decision.AMBIGUOUS: 3, Decision.REJECTED: 0}[decision]
    probs = _softmax(slr.logits(clip))
    order = np.argsort(-probs)[:FULL_TOP]
    full = tuple(
        (gloss_of.get(int(c)) or names.get(int(c), f"#{c}"), round(float(probs[c]), 3))
        for c in order
    )
    return Scored(
        decision=decision.value,
        shown=tuple(gloss_of[p.class_id] for p in result.ranked[:count]),
        top1_prob=round(result.ranked[0].probability, 3),
        vocab_mass=round(result.vocab_mass, 3),
        full_top=full,
    )


def _pct(value: float) -> str:
    return f"{value * 100:.0f}%"


def _row(cells: Iterable[object]) -> str:
    return "| " + " | ".join(str(cell) for cell in cells) + " |"


# ---- commands -------------------------------------------------------------------------------


@dataclass(frozen=True)
class Model:
    slr: SlrService
    policy: RecognitionPolicy
    gloss_of: dict[int, str]
    names: dict[int, str]


def _model() -> Model:
    settings = get_settings()
    catalog = load_catalog(Path("data"))
    return Model(
        slr=load_slr(settings.models_dir / ARCHIVE_NAME, catalog.class_ids),
        policy=RecognitionPolicy.from_settings(settings),
        gloss_of={s.autsl_class_id: s.gloss for s in catalog.vocabulary},
        names=sign_names(),
    )


def score_sessions(paths: Sequence[Path], model: Model) -> str:
    lines = [
        "# Live captures, re-scored (ml/live_check.py score)",
        "",
        _row(
            ["file", "#", "expected", "fps", "hands", "R / L", "decision", "shown", "Top-5 of 226"]
        ),
        _row(["---"] * 9),
    ]
    labelled = top1 = top3 = in_full = 0
    for path in paths:
        for index, capture in enumerate(load_session(path), start=1):
            frames = frames_of(capture)
            stats = capture.get("stats", {})
            label = str(capture.get("label", ""))
            if not frames or not has_hands(frames):
                lines.append(_row([path.name, index, label, "-", "0%", "-", "no hands", "-", "-"]))
                continue
            scored = score_clip(
                model.slr, model.policy, model.gloss_of, model.names, clip_from_frames(frames)
            )
            if label:
                labelled += 1
                top1 += scored.shown[:1] == (label,)
                top3 += label in scored.shown
                in_full += label in {name for name, _ in scored.full_top}
            lines.append(
                _row(
                    [
                        path.name,
                        index,
                        label or "-",
                        stats.get("fps", "-"),
                        _pct(float(stats.get("anyHand", 0))),
                        f"{_pct(float(stats.get('rightHand', 0)))} / "
                        f"{_pct(float(stats.get('leftHand', 0)))}",
                        scored.decision,
                        ", ".join(scored.shown) or "-",
                        ", ".join(f"{name} {p:.2f}" for name, p in scored.full_top),
                    ]
                )
            )
    if labelled:
        lines += [
            "",
            f"Labelled captures: {labelled}. Top-1 {_pct(top1 / labelled)}, shown in Top-3 "
            f"{_pct(top3 / labelled)}, in PoET's unmasked Top-5 {_pct(in_full / labelled)}.",
            "",
            "Read it: if the right sign is often in the unmasked Top-5 but not shown, the sign "
            "is close but confused; if it is nowhere, the model does not recognise the signing "
            "(variant, framing, fps, or a bug — run `compare`).",
        ]
    return "\n".join(lines)


def compare(video: Path, session: Path, index: int, model: Model) -> str:
    from ml.holistic_video import extract_clip, open_landmarker  # heavy: MediaPipe

    with open_landmarker() as landmarker:
        python_clip = extract_clip(video, landmarker)
    capture = load_session(session)[index - 1]
    browser_clip = clip_from_frames(frames_of(capture))
    rows = []
    for name, clip in (("Python (gate path)", python_clip), ("Browser (kiosk)", browser_clip)):
        stats = clip_stats(clip)
        scored = score_clip(model.slr, model.policy, model.gloss_of, model.names, clip)
        rows.append(
            _row(
                [
                    name,
                    stats.frames,
                    _pct(stats.pose),
                    f"{_pct(stats.right_hand)} / {_pct(stats.left_hand)}",
                    scored.decision,
                    ", ".join(scored.shown) or "-",
                    ", ".join(f"{n} {p:.2f}" for n, p in scored.full_top[:3]),
                ]
            )
        )
    lines = [
        f"# Same video, two paths: {video.name}",
        "",
        _row(["path", "frames", "body", "R / L hand", "decision", "shown", "Top-3 of 226"]),
        _row(["---"] * 7),
        *rows,
    ]
    lines += ["", *_landmark_gap(python_clip, browser_clip)]
    return "\n".join(lines)


def part_gaps(a: HolisticClip, b: HolisticClip) -> dict[str, float | None]:
    """Mean point distance per part where both clips saw it in the same frame (None if never).

    `right_vs_left` pairs a's right hand with b's left: far below `right_hand` means swapped.
    Clips of different lengths cannot be paired frame by frame and give an empty dict.
    """
    if len(a.pose) != len(b.pose):
        return {}

    def gap(pa: NDArray[np.floating], pb: NDArray[np.floating]) -> float | None:
        pa, pb = pa[..., :2], pb[..., :2]
        both = pa.reshape(len(pa), -1).any(axis=1) & pb.reshape(len(pb), -1).any(axis=1)
        return float(np.linalg.norm(pa[both] - pb[both], axis=-1).mean()) if both.any() else None

    return {
        "pose": gap(a.pose, b.pose),
        "right_hand": gap(a.right_hand, b.right_hand),
        "left_hand": gap(a.left_hand, b.left_hand),
        "right_vs_left": gap(a.right_hand, b.left_hand),
    }


def _landmark_gap(a: HolisticClip, b: HolisticClip) -> list[str]:
    gaps = part_gaps(a, b)
    if not gaps:
        return [
            f"Frame counts differ ({len(a.pose)} vs {len(b.pose)}): use `/kiosk?video=1&every=1` "
            "for a frame-by-frame comparison."
        ]
    lines = [
        f"- {part}: " + ("never seen by both" if value is None else f"{value:.4f}")
        for part, value in gaps.items()
    ]
    lines.append(
        "  Mean point distance in image widths. Near 0 (< 0.01) means the browser sees what "
        "Python sees; right_vs_left far below right_hand would mean the hands are swapped."
    )
    return lines


def compare_folder(videos: Path, session: Path, model: Model) -> str:
    """Every video of a folder through Python, paired by sorted name with a browser session."""
    from ml.holistic_video import extract_clip, open_landmarker  # heavy: MediaPipe

    files = sorted(videos.glob("*.mp4"), key=lambda path: path.name)  # same order as Node
    captures = load_session(session)
    if len(files) != len(captures):
        raise ValueError(f"{len(files)} videos but {len(captures)} captures in {session.name}")
    lines = [
        f"# Same videos, two paths: {videos.name} vs {session.name}",
        "",
        _row(["video", "Python shows", "browser shows", "frames P/B", "pose gap", "hand gap"]),
        _row(["---"] * 6),
    ]
    right = {"python": 0, "browser": 0, "agree": 0}
    hand_gaps: list[float] = []
    for video, capture in zip(files, captures, strict=True):
        gloss = video.name.split("_")[0]
        if capture.get("label") and capture["label"] != gloss:
            raise ValueError(f"capture order does not match the videos at {video.name}")
        with open_landmarker() as landmarker:  # fresh per clip, like ml/extract_landmarks.py
            python_clip = extract_clip(video, landmarker)
        browser_clip = clip_from_frames(frames_of(capture))
        python = score_clip(model.slr, model.policy, model.gloss_of, model.names, python_clip)
        browser = score_clip(model.slr, model.policy, model.gloss_of, model.names, browser_clip)
        right["python"] += python.shown[:1] == (gloss,)
        right["browser"] += browser.shown[:1] == (gloss,)
        right["agree"] += python.shown[:1] == browser.shown[:1]
        gaps = part_gaps(python_clip, browser_clip)
        hands = [g for g in (gaps.get("right_hand"), gaps.get("left_hand")) if g is not None]
        hand_gaps += hands
        lines.append(
            _row(
                [
                    video.name,
                    ", ".join(python.shown) or "-",
                    ", ".join(browser.shown) or "-",
                    f"{len(python_clip.pose)}/{len(browser_clip.pose)}",
                    "-" if gaps.get("pose") is None else f"{gaps['pose']:.4f}",
                    f"{np.mean(hands):.4f}" if hands else "-",
                ]
            )
        )
    n = len(files)
    lines += [
        "",
        f"Top-1 over {n} videos: Python {_pct(right['python'] / n)}, browser "
        f"{_pct(right['browser'] / n)}; same first answer {_pct(right['agree'] / n)}.",
        f"Median hand point gap: {np.median(hand_gaps):.4f} image widths."
        if hand_gaps
        else "No frame where both paths saw a hand.",
    ]
    return "\n".join(lines)


def to_h264(data: bytes, target: Path, ffmpeg: str) -> None:
    """Write `data` as H.264: AUTSL ships MPEG-4 Part 2 (FMP4), which browsers cannot play."""
    with tempfile.TemporaryDirectory(prefix="elci_live_") as tmp:
        source = Path(tmp) / "clip.mp4"
        source.write_bytes(data)
        command = [ffmpeg, "-loglevel", "error", "-y", "-i", str(source), "-c:v", "libx264"]
        command += ["-crf", "12", "-pix_fmt", "yuv420p", "-an", str(target)]
        subprocess.run(command, check=True)  # noqa: S603 — fixed argv, our own paths


def export_videos(per_sign: int, out: Path) -> list[Path]:
    """Copy test-signer videos of each vocabulary sign out of the AUTSL test shards.

    With ffmpeg on PATH they are re-encoded to H.264 so the kiosk's `?video=1` can play them;
    `compare` must then read the same re-encoded file, so both paths see identical pixels.
    """
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        logger.warning("ffmpeg not found: videos stay MPEG-4 Part 2, which browsers cannot play")
    catalog = load_catalog(Path("data"))
    gloss_of = {s.autsl_class_id: s.gloss for s in catalog.vocabulary}
    labels = load_labels([AUTSL_DIR / SPLIT_LABELS["test"]])
    wanted = {gloss: per_sign for gloss in gloss_of.values()}
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for shard in sorted((AUTSL_DIR / "test").glob("*.zip")):
        with zipfile.ZipFile(shard) as archive:
            for member in archive.namelist():
                name = Path(member).name
                if not name.endswith("_color.mp4"):
                    continue
                video_id = name.removesuffix("_color.mp4")
                gloss = gloss_of.get(labels.get(video_id, -1))
                if gloss is None or wanted[gloss] == 0:
                    continue
                target = out / f"{gloss}_{video_id}.mp4"  # fixed name, never the member path
                if ffmpeg is None:
                    target.write_bytes(archive.read(member))
                else:
                    to_h264(archive.read(member), target, ffmpeg)
                wanted[gloss] -= 1
                written.append(target)
    missing = sorted(g for g, n in wanted.items() if n > 0)
    if missing:
        logger.warning("not enough test clips in the fetched shards for: %s", ", ".join(missing))
    return written


def simulate(model: Model, limit: int | None, seed: int = 0) -> str:
    from ml.extract_landmarks import LANDMARK_DIR, load_clip, output_path

    labels = load_labels([AUTSL_DIR / SPLIT_LABELS["test"]])
    clips = [
        (v, c)
        for v, c in sorted(labels.items())
        if c in model.gloss_of and output_path(LANDMARK_DIR, v).exists()
    ][:limit]
    if not clips:
        raise FileNotFoundError(
            f"no AUTSL test landmarks in {LANDMARK_DIR} (make extract-landmarks)"
        )
    loaded = [(load_clip(output_path(LANDMARK_DIR, v))[0], c) for v, c in clips]
    lines = [
        f"# Frame rate and lost hands, simulated on {len(loaded)} AUTSL test clips",
        "",
        _row(["fps", *(f"hands lost in {_pct(d)} of frames" for d in SIM_DROPS)]),
        _row(["---"] * (1 + len(SIM_DROPS))),
    ]
    for step in SIM_STEPS:
        cells = []
        for drop in SIM_DROPS:
            rng = np.random.default_rng(seed)
            correct = 0
            for clip, label in loaded:
                result = model.slr.predict(degrade(clip, step, drop, rng))
                correct += result.ranked[0].class_id == label
            cells.append(f"Top-1 {_pct(correct / len(loaded))}")
        lines.append(_row([f"{REFERENCE_FPS / step:.1f}", *cells]))
    lines += [
        "",
        "Compare the kiosk's fps and hand share (`?debug=1`) with this table: if the matching "
        "cell is still high, fps and lost hands do not explain the live accuracy.",
    ]
    return "\n".join(lines)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    score = sub.add_parser("score", help="re-score kiosk ?debug=1 session files")
    score.add_argument("sessions", nargs="+", type=Path)
    comp = sub.add_parser("compare", help="one video: Python path vs browser session")
    comp.add_argument("--video", type=Path, help="one video (with --index)")
    comp.add_argument("--videos", type=Path, help="a folder, paired by sorted name")
    comp.add_argument("--session", type=Path, required=True)
    comp.add_argument("--index", type=int, default=1, help="capture number in the session")
    exp = sub.add_parser("export", help="copy AUTSL test videos of the vocabulary")
    exp.add_argument("--per-sign", type=int, default=2)
    exp.add_argument("--out", type=Path, default=OUT_DIR / "videos")
    sim = sub.add_parser("simulate", help="accuracy at lower fps / with lost hands")
    sim.add_argument("--limit", type=int, default=None, help="score only the first N clips")
    for command in (score, comp, sim):
        command.add_argument("--out", type=Path, default=None, help="also write the report here")
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    if args.command == "export":
        written = export_videos(args.per_sign, args.out)
        logger.info("wrote %d videos to %s", len(written), args.out)
        return 0
    model = _model()
    if args.command == "score":
        report = score_sessions(args.sessions, model)
    elif args.command == "compare" and args.videos is not None:
        report = compare_folder(args.videos, args.session, model)
    elif args.command == "compare":
        if args.video is None:
            raise SystemExit("compare needs --video or --videos")
        report = compare(args.video, args.session, args.index, model)
    else:
        report = simulate(model, args.limit)
    print(report)
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(report + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
