"""Domain-gap probe: PoET on AUTSL test clips under simulated kiosk capture conditions.

Run from the repo root:  PYTHONPATH=. <venv>/bin/python <this file> <landmark_dir>
Each condition perturbs the raw landmarks (x, y in normalized image space) before the exact
production feature path (poet_features -> PoET preprocess -> Transformer_CLS -> vocab mask
-> RecognitionPolicy with the D19 vocab-mass floor).
"""

from __future__ import annotations

import pickle
import sys
import types
from collections.abc import Callable
from pathlib import Path

import numpy as np
import torch

from backend.config import get_settings
from backend.services.confidence_policy import Decision, decide
from backend.services.municipal_catalog import load_catalog
from backend.services.preprocessing import HolisticClip, poet_features
from backend.services.sign_recognition import RecognitionPolicy
from ml.extract_landmarks import load_clip
from ml.poet_local import POET_CHECKPOINT, build_model, load_poet_module

PARTS = ("pose", "face", "right_hand", "left_hand")
ALLOWED = {
    ("torch._utils", "_rebuild_tensor_v2"),
    ("torch._utils", "_rebuild_parameter"),
    ("collections", "OrderedDict"),
    ("numpy.core.multiarray", "scalar"),
    ("numpy", "dtype"),
    ("_codecs", "encode"),  # bytes payload of the numpy scalar (in torch's own allowlist)
}


class _SafeUnpickler(pickle.Unpickler):
    def find_class(self, module: str, name: str):  # type: ignore[override]
        if (module, name) not in ALLOWED:
            raise pickle.UnpicklingError(f"blocked global {module}.{name}")
        return super().find_class(module, name)


safe_pickle = types.ModuleType("safe_pickle")
safe_pickle.Unpickler = _SafeUnpickler  # type: ignore[attr-defined]
safe_pickle.load = pickle.load  # type: ignore[attr-defined]


def load_checkpoint(path: Path) -> dict:
    return torch.load(path, map_location="cpu", pickle_module=safe_pickle, weights_only=False)


# ---------------------------------------------------------------- perturbations
Perturb = Callable[[HolisticClip, np.random.Generator], HolisticClip]


def _map(clip: HolisticClip, fn: Callable[[np.ndarray], np.ndarray]) -> HolisticClip:
    return HolisticClip(**{p: fn(getattr(clip, p).copy()) for p in PARTS})


def aspect(k: float) -> Perturb:
    """Same scene in a wider frame: normalized x shrinks by k relative to y (4:3 -> 0.75)."""

    def f(c: HolisticClip, _: np.random.Generator) -> HolisticClip:
        def g(a: np.ndarray) -> np.ndarray:
            a[..., 0] *= k  # zeros (missing parts) stay zero
            return a

        return _map(c, g)

    return f


def fps(step: int) -> Perturb:
    return lambda c, _: _map(c, lambda a: a[::step])


def idle(n: int) -> Perturb:
    """Signer holds still n frames before and after (push-to-sign slack)."""

    def g(a: np.ndarray) -> np.ndarray:
        return np.concatenate([np.repeat(a[:1], n, 0), a, np.repeat(a[-1:], n, 0)])

    return lambda c, _: _map(c, g)


def hand_dropout(p: float) -> Perturb:
    def f(c: HolisticClip, rng: np.random.Generator) -> HolisticClip:
        out = {k: getattr(c, k).copy() for k in PARTS}
        for hand in ("right_hand", "left_hand"):
            drop = rng.random(len(out[hand])) < p
            out[hand][drop] = 0.0
        return HolisticClip(**out)

    return f


def jitter(sigma: float) -> Perturb:
    def f(c: HolisticClip, rng: np.random.Generator) -> HolisticClip:
        def g(a: np.ndarray) -> np.ndarray:
            present = np.any(a != 0, axis=-1, keepdims=True)
            noise = rng.normal(0.0, sigma, a.shape)
            noise[..., 2:] = 0.0
            return np.where(present, a + noise, a)

        return _map(c, g)

    return f


def chain(*fs: Perturb) -> Perturb:
    def f(c: HolisticClip, rng: np.random.Generator) -> HolisticClip:
        for step in fs:
            c = step(c, rng)
        return c

    return f


def close_framing(z: float, cx: float = 0.5, cy: float = 0.45) -> Perturb:
    """Camera z× closer: the signer fills more of the frame; a hand whose points are mostly
    outside the image is not detected (zeros). Pose/face are extrapolated, as MediaPipe does."""

    def f(c: HolisticClip, _: np.random.Generator) -> HolisticClip:
        out = {}
        for p in PARTS:
            a = getattr(c, p).copy()
            present = np.any(a[..., :2] != 0, axis=-1)
            a[..., 0] = np.where(present, (a[..., 0] - cx) * z + cx, 0.0)
            a[..., 1] = np.where(present, (a[..., 1] - cy) * z + cy, 0.0)
            if p.endswith("hand"):
                inside = (
                    (a[..., 0] >= 0) & (a[..., 0] <= 1) & (a[..., 1] >= 0) & (a[..., 1] <= 1)
                ).mean(axis=1)
                a[inside < 0.5] = 0.0
            out[p] = a
        return HolisticClip(**out)

    return f


CONDITIONS: dict[str, Perturb] = {
    "close framing x1.3": close_framing(1.3),
    "close framing x1.6": close_framing(1.6),
    "close framing x2.0": close_framing(2.0),
    "kiosk realistic + close x1.6": chain(
        close_framing(1.6), aspect(0.75), fps(2), idle(8), hand_dropout(0.10), jitter(0.003)
    ),
    "baseline (AUTSL 512x512, 30 fps)": lambda c, _: c,
    "aspect 0.90": aspect(0.90),
    "aspect 4:3 (640x480)": aspect(0.75),
    "aspect 16:9 (1280x720)": aspect(9 / 16),
    "fps 15": fps(2),
    "fps 10": fps(3),
    "idle 0.5 s each side": idle(15),
    "idle 1 s each side": idle(30),
    "hand dropout 10%": hand_dropout(0.10),
    "hand dropout 25%": hand_dropout(0.25),
    "jitter s=0.003": jitter(0.003),
    "jitter s=0.006": jitter(0.006),
    "kiosk mild: 4:3 + 15fps + idle0.5s": chain(aspect(0.75), fps(2), idle(8)),
    "kiosk realistic: 4:3 + 15fps + idle0.5s + drop10% + jit.003": chain(
        aspect(0.75), fps(2), idle(8), hand_dropout(0.10), jitter(0.003)
    ),
    "kiosk realistic w/o aspect (fixed)": chain(fps(2), idle(8), hand_dropout(0.10), jitter(0.003)),
}


def softmax(x: np.ndarray) -> np.ndarray:
    e = np.exp(x - x.max(axis=1, keepdims=True))
    return e / e.sum(axis=1, keepdims=True)


def main() -> None:
    landmark_dir = Path(sys.argv[1])
    checkpoint = load_checkpoint(POET_CHECKPOINT)
    poet = load_poet_module()
    model = build_model(poet, checkpoint)
    prep = types.SimpleNamespace(**checkpoint["data_preprocessing"])
    vocab = np.array(list(load_catalog(Path("data")).class_ids))
    policy = RecognitionPolicy.from_settings(get_settings())

    clips, labels = [], []
    for path in sorted(landmark_dir.glob("*.npz")):
        clip, meta = load_clip(path)
        if meta["class_id"] in set(vocab.tolist()):
            clips.append(clip)
            labels.append(meta["class_id"])
    labels_arr = np.array(labels)
    print(
        f"clips={len(clips)} "
        f"signers={sorted({p.name.split('_')[0] for p in landmark_dir.glob('*.npz')})}"
    )
    print(
        "| Condition | Top-1 | Top-3 | confident / ambiguous / rejected "
        "| confident precision | wrong & confident | mean vocab_mass |"
    )
    print("|---|---:|---:|---|---:|---:|---:|")
    for name, perturb in CONDITIONS.items():
        rng = np.random.default_rng(0)
        tensors = [
            poet.preprocess(prep, mediapipeFeature=poet_features(perturb(c, rng))) for c in clips
        ]
        with torch.no_grad():
            logits = torch.cat(
                [model(torch.stack(tensors[i : i + 64]), "cpu") for i in range(0, len(tensors), 64)]
            ).numpy()
        full = softmax(logits)
        mass = full[:, vocab].sum(axis=1)
        vp = softmax(logits[:, vocab])
        ranked = vocab[np.argsort(-vp, axis=1)]
        correct = ranked[:, 0] == labels_arr
        top3 = (ranked[:, :3] == labels_arr[:, None]).any(axis=1)
        decisions = []
        for row, m in zip(vp, mass, strict=True):
            if m < policy.vocab_mass_min:
                decisions.append(Decision.REJECTED)
            else:
                decisions.append(decide(sorted(row.tolist(), reverse=True)[:3], policy.thresholds))
        conf = np.array([d is Decision.CONFIDENT for d in decisions])
        amb = sum(d is Decision.AMBIGUOUS for d in decisions)
        rej = sum(d is Decision.REJECTED for d in decisions)
        prec = correct[conf].mean() if conf.any() else float("nan")
        print(
            f"| {name} | {correct.mean():.1%} | {top3.mean():.1%} | {conf.sum()} / {amb} / {rej} | "
            f"{prec:.1%} | {int((conf & ~correct).sum())} | {mass.mean():.2f} |"
        )


if __name__ == "__main__":
    main()
