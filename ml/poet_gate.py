"""PoET smoke test and keypoint-layout gate (Roadmap Steps 0.4 + 1.3, D6, D17).

Runs PoET's AUTSL checkpoint on our own landmarks of AUTSL's official **test** signers, who
were never seen in training. It uses the exact kiosk path: Tasks `HolisticLandmarker` →
`poet_features` → PoET's own `preprocess` → `Transformer_CLS`. It reports Top-1/Top-5 over
all 226 classes, Top-1/Top-3 over the İBB vocabulary (logits masked to the vocabulary
before softmax), and the confidence-policy tier mix.

    uv run python -m ml.poet_gate            # writes ml/reports/poet_gate.md
"""

from __future__ import annotations

import importlib.util
import json
import logging
import sys
import types
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import torch
from numpy.typing import NDArray

from backend.config import get_settings
from backend.services.confidence_policy import Decision, Thresholds, decide
from backend.services.municipal_catalog import load_catalog
from backend.services.poet_checkpoint import load_poet_checkpoint
from backend.services.preprocessing import poet_features
from ml.extract_landmarks import LANDMARK_DIR, load_clip, output_path

logger = logging.getLogger("poet_gate")
POET_SRC = Path("models/poet/src")
POET_CHECKPOINT = Path("models/poet/AUTSL/AUTSL_PoET.pth")
TEST_MANIFEST = Path("ml/manifests/test.json")
REPORT = Path("ml/reports/poet_gate.md")
BATCH = 64
TOP_K = 5
VOCAB_TOP_K = 3


@dataclass(frozen=True)
class GateResult:
    clips: int
    top1: float
    top5: float
    vocab_clips: int
    vocab_top1: float
    vocab_top3: float
    tiers: dict[str, int]
    confident_precision: float


def _softmax(logits: NDArray[np.floating]) -> NDArray[np.float64]:
    shifted = np.exp(logits - logits.max(axis=1, keepdims=True))
    result: NDArray[np.float64] = shifted / shifted.sum(axis=1, keepdims=True)
    return result


def _rate(hits: NDArray[np.bool_]) -> float:
    return float(hits.mean()) if hits.size else 0.0


def score(
    logits: NDArray[np.floating],
    labels: NDArray[np.integer],
    vocab: list[int],
    thresholds: Thresholds,
) -> GateResult:
    """Accuracy over all classes, then over vocabulary clips with logits masked to the vocab."""
    ranked = np.argsort(-logits, axis=1)
    in_vocab = np.isin(labels, vocab)
    vocab_ids = np.array(vocab)
    vocab_probs = _softmax(logits[in_vocab][:, vocab_ids])
    vocab_labels = labels[in_vocab]
    vocab_ranked = vocab_ids[np.argsort(-vocab_probs, axis=1)]
    decisions = [decide(row.tolist(), thresholds) for row in vocab_probs]
    confident = np.array([d is Decision.CONFIDENT for d in decisions], dtype=bool)
    correct = vocab_ranked[:, 0] == vocab_labels if vocab_labels.size else np.array([], bool)
    return GateResult(
        clips=len(labels),
        top1=_rate(ranked[:, 0] == labels),
        top5=_rate((ranked[:, :TOP_K] == labels[:, None]).any(axis=1)),
        vocab_clips=int(in_vocab.sum()),
        vocab_top1=_rate(correct),
        vocab_top3=_rate((vocab_ranked[:, :VOCAB_TOP_K] == vocab_labels[:, None]).any(axis=1)),
        tiers={tier.value: sum(d is tier for d in decisions) for tier in Decision},
        confident_precision=_rate(correct[confident]) if confident.any() else 0.0,
    )


def _load_poet_module() -> Any:
    """PoET's model.py, imported from the local, never-committed clone (D18).

    Its extraction module imports protobuf at the top for the legacy mediapipe path, which
    we don't use. That one import is stubbed.
    """
    sys.modules.setdefault("protobuf_to_dict", types.ModuleType("protobuf_to_dict"))
    sys.path.insert(0, str(POET_SRC))
    try:
        spec = importlib.util.spec_from_file_location("poet_model", POET_SRC / "model.py")
        if spec is None or spec.loader is None:
            raise RuntimeError("PoET model.py not found; run `make fetch-models`")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        sys.path.remove(str(POET_SRC))
    return module


def _build_model(poet: Any, checkpoint: dict[str, Any]) -> Any:
    params, prep = checkpoint["model_parameters"], checkpoint["data_preprocessing"]
    model = poet.Transformer_CLS(
        input_size=prep["keypoints"],
        num_classes=checkpoint["num_classes"],
        max_seq_length=prep["max_seq_length"],
        num_encoder_layers=params["num_encoder_layers"],
        num_attention_heads=params["num_attention_heads"],
        hidden_dropout_prob=checkpoint["training_parameters"]["hidden_dropout_prob"],
        hidden_size=params["transformer_hidden_size"],
        mlp_classifier=params["mlp_classifier"],
        mlp_hidden_size=params["mlp_hidden_size"],
    )
    model.load_state_dict(checkpoint["model_state_dict"])
    return model.eval()


def run_gate() -> tuple[GateResult, int, int]:
    checkpoint = load_poet_checkpoint(POET_CHECKPOINT)
    poet = _load_poet_module()
    model = _build_model(poet, checkpoint)
    prep = types.SimpleNamespace(**checkpoint["data_preprocessing"])
    samples = json.loads(TEST_MANIFEST.read_text(encoding="utf-8"))["samples"]
    ready = [s for s in samples if output_path(LANDMARK_DIR, s["video_id"]).exists()]
    logits, labels = [], []
    for start in range(0, len(ready), BATCH):
        batch = ready[start : start + BATCH]
        tensors = []
        for sample in batch:
            clip, _ = load_clip(output_path(LANDMARK_DIR, sample["video_id"]))
            tensors.append(poet.preprocess(prep, mediapipeFeature=poet_features(clip)))
        with torch.no_grad():
            logits.append(model(torch.stack(tensors), "cpu").numpy())
        labels += [s["class_id"] for s in batch]
    settings = get_settings()
    thresholds = Thresholds(
        settings.slr_confident_min, settings.slr_margin_min, settings.slr_reject_below
    )
    vocab = list(load_catalog(Path("data")).class_ids)
    result = score(np.concatenate(logits), np.array(labels), vocab, thresholds)
    return result, len(samples), len(vocab)


def render_report(result: GateResult, manifest_clips: int, vocab_signs: int) -> str:
    tiers = ", ".join(f"{name} {count}" for name, count in result.tiers.items())
    return f"""# PoET gate — AUTSL test signers (Roadmap Steps 0.4 + 1.3)

Path under test: Tasks `HolisticLandmarker` (same `.task` as the browser) → `poet_features`
(188-dim, numerically equal to PoET's `articulators_to_array`) → PoET `preprocess`
(cut, copy-pad / downsample to 128) → `Transformer_CLS` (AUTSL checkpoint, loaded with
`weights_only=True`). Test signers are AUTSL's official held-out signers.

| Metric | Value |
| --- | --- |
| Clips scored (vocabulary manifest) | {result.clips} of {manifest_clips} |
| Top-1, all 226 classes | {result.top1:.1%} |
| Top-5, all 226 classes | {result.top5:.1%} |
| Top-1, {vocab_signs}-sign İBB vocabulary ({result.vocab_clips} clips) | {result.vocab_top1:.1%} |
| Top-3, vocabulary-masked | {result.vocab_top3:.1%} |
| Confidence tiers (vocabulary-masked) | {tiers} |
| Precision of `confident` answers | {result.confident_precision:.1%} |

Gate rule (D6): pass if vocabulary Top-1 is close to PoET's published AUTSL accuracy
(about 93%); a collapse to near chance would mean a keypoint-layout mismatch.
"""


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    result, manifest_clips, vocab_signs = run_gate()
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(render_report(result, manifest_clips, vocab_signs), encoding="utf-8")
    logger.info("%s", result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
