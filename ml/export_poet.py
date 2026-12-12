"""Export PoET's AUTSL model to a self-contained `torch.export` archive (Roadmap D18, 2.4).

The backend loads only this archive. It needs neither PoET's unlicensed source nor
unpickling, and the file stays local in gitignored `models/`. Before saving, the exported
program is checked against the original model on random inputs that include all-zero
(padding-masked) frames.

    uv run python -m ml.export_poet        # → models/poet/poet_autsl.pt2
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
from pathlib import Path

import torch

from backend.services.poet_checkpoint import load_poet_checkpoint
from backend.services.slr_poet import META_FILE, SLR_ARCHIVE
from ml.poet_local import (
    POET_CHECKPOINT,
    POET_FINETUNED,
    PoetLogits,
    build_model,
    load_poet_module,
)

logger = logging.getLogger("export_poet")
MAX_BATCH = 64
TOLERANCE = 1e-4
CHECK_SEED = 0


def export(
    checkpoint_path: Path = POET_CHECKPOINT,
    target: Path = SLR_ARCHIVE,
    finetuned: Path | None = None,
) -> float:
    """Export PoET; with `finetuned`, its weights replace the pretrained ones (Step 2.7)."""
    checkpoint = load_poet_checkpoint(checkpoint_path)
    if finetuned is not None:
        tuned = torch.load(finetuned, map_location="cpu", weights_only=True)
        checkpoint = {**checkpoint, "model_state_dict": tuned["model_state_dict"]}
    prep = checkpoint["data_preprocessing"]
    wrapper = PoetLogits(build_model(load_poet_module(), checkpoint)).eval()
    shape = (prep["max_seq_length"], prep["keypoints"])
    batch = torch.export.Dim("batch", min=1, max=MAX_BATCH)
    program = torch.export.export(
        wrapper, (torch.zeros(2, *shape),), dynamic_shapes={"x": {0: batch}}
    )

    generator = torch.Generator().manual_seed(CHECK_SEED)
    sample = torch.randn(4, *shape, generator=generator)
    sample[1, shape[0] // 2 :] = 0  # padding-masked frames must behave the same
    with torch.no_grad():
        difference = float((program.module()(sample) - wrapper(sample)).abs().max())
    if difference > TOLERANCE:
        raise RuntimeError(f"exported model differs from PoET by {difference:.2e}")

    meta = {
        "num_classes": checkpoint["num_classes"],
        "data_preprocessing": prep,
        "source_sha256": hashlib.sha256(checkpoint_path.read_bytes()).hexdigest(),
        "finetuned": finetuned is not None,
        "torch": torch.__version__,
    }
    target.parent.mkdir(parents=True, exist_ok=True)
    torch.export.save(program, target, extra_files={META_FILE: json.dumps(meta)})
    return difference


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--finetuned", action="store_true", help=f"use {POET_FINETUNED}")
    args = parser.parse_args(argv)
    difference = export(finetuned=POET_FINETUNED if args.finetuned else None)
    logger.info("exported %s (max difference vs PoET %.1e)", SLR_ARCHIVE, difference)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
