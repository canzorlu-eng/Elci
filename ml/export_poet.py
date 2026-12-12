"""Export PoET's AUTSL model to a self-contained `torch.export` archive (Roadmap D18, 2.4).

The backend loads only this archive. It needs neither PoET's unlicensed source nor
unpickling, and the file stays local in gitignored `models/`. Before saving, the exported
program is checked against the original model on random inputs that include all-zero
(padding-masked) frames.

    uv run python -m ml.export_poet        # → models/poet/poet_autsl.pt2
"""

from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path
from typing import Any

import torch

from backend.services.poet_checkpoint import load_poet_checkpoint
from backend.services.slr_poet import META_FILE, SLR_ARCHIVE
from ml.poet_local import POET_CHECKPOINT, build_model, load_poet_module

logger = logging.getLogger("export_poet")
MAX_BATCH = 64
TOLERANCE = 1e-4
CHECK_SEED = 0


class _Logits(torch.nn.Module):
    """PoET's forward takes a device argument; export a plain `x → logits` module."""

    def __init__(self, model: Any) -> None:
        super().__init__()
        self.model = model

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        logits: torch.Tensor = self.model(x, "cpu")
        return logits


def export(checkpoint_path: Path = POET_CHECKPOINT, target: Path = SLR_ARCHIVE) -> float:
    checkpoint = load_poet_checkpoint(checkpoint_path)
    prep = checkpoint["data_preprocessing"]
    wrapper = _Logits(build_model(load_poet_module(), checkpoint)).eval()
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
        "torch": torch.__version__,
    }
    target.parent.mkdir(parents=True, exist_ok=True)
    torch.export.save(program, target, extra_files={META_FILE: json.dumps(meta)})
    return difference


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    difference = export()
    logger.info("exported %s (max difference vs PoET %.1e)", SLR_ARCHIVE, difference)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
