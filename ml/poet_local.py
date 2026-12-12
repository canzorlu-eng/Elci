"""Access to the local, never-committed PoET clone (Roadmap D18).

Only offline tools use this (the gate and the exporter). The backend runs the exported
archive and never imports PoET's code.
"""

from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path
from typing import Any

import torch

POET_SRC = Path("models/poet/src")
POET_CHECKPOINT = Path("models/poet/AUTSL/AUTSL_PoET.pth")
POET_FINETUNED = Path("models/poet/finetuned.pt")  # written by ml/train_poet.py


def load_poet_module() -> Any:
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


def build_model(poet: Any, checkpoint: dict[str, Any]) -> Any:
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


class PoetLogits(torch.nn.Module):
    """PoET's forward takes a device argument; this is a plain `x → logits` module."""

    def __init__(self, model: Any) -> None:
        super().__init__()
        self.model = model

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        logits: torch.Tensor = self.model(x, "cpu")
        return logits
