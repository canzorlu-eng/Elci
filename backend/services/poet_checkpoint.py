"""Safe loading of the PoET AUTSL checkpoint (Roadmap D18).

PoET's own `inference.py` calls `torch.load` without `weights_only`, which would unpickle
arbitrary objects. Here the checkpoint loads with `weights_only=True`. Its only non-tensor
globals, found with `torch.serialization.get_unsafe_globals_in_checkpoint`, are a numpy
scalar (a stored hyper-parameter) and its dtype. Both are plain data constructors and are
allowlisted by exact name. Anything else in the file is refused.
"""

from __future__ import annotations

import importlib
from pathlib import Path
from typing import Any

import numpy as np
import torch

_NUMPY_SCALAR = importlib.import_module("numpy._core.multiarray").scalar
SAFE_GLOBALS: list[Any] = [
    (_NUMPY_SCALAR, "numpy.core.multiarray.scalar"),  # name used by numpy 1.x (the PoET file)
    _NUMPY_SCALAR,  # numpy 2.x name for the same function
    np.dtype,
    type(np.dtype("float64")),
]
REQUIRED_KEYS = frozenset(
    {"num_classes", "data_preprocessing", "model_parameters", "model_state_dict"}
)


def load_poet_checkpoint(path: Path) -> dict[str, Any]:
    with torch.serialization.safe_globals(SAFE_GLOBALS):
        checkpoint = torch.load(path, map_location="cpu", weights_only=True)
    if not isinstance(checkpoint, dict) or not checkpoint.keys() >= REQUIRED_KEYS:
        raise ValueError(f"not a PoET checkpoint: {path.name}")
    return checkpoint
