"""The live-camera diagnosis helpers, on synthetic clips and a fixed-logit model."""

import json
from pathlib import Path

import numpy as np
import pytest
import torch

from backend.services.confidence_policy import Thresholds
from backend.services.preprocessing import HolisticClip
from backend.services.sequence import SequenceConfig
from backend.services.sign_recognition import RecognitionPolicy
from backend.services.slr_poet import SlrService
from ml.live_check import (
    SESSION_KIND,
    Model,
    clip_stats,
    degrade,
    load_session,
    part_gaps,
    score_clip,
    score_sessions,
)

POLICY = RecognitionPolicy(Thresholds(0.75, 0.20, 0.25), vocab_mass_min=0.10)
GLOSS_OF = {1: "CUZDAN", 3: "KIMLIK", 4: "PARA"}
NAMES = {0: "abla", 2: "acele", 5: "zaman"}


def _clip(frames: int = 10, hands_from: int = 0) -> HolisticClip:
    rng = np.random.default_rng(1)
    hands = rng.random((frames, 21, 2))
    hands[:hands_from] = 0
    return HolisticClip(
        pose=rng.random((frames, 33, 2)),
        face=rng.random((frames, 478, 2)),
        right_hand=hands,
        left_hand=np.zeros((frames, 21, 2)),
    )


def _service(logits: list[float]) -> SlrService:
    return SlrService(
        lambda x: torch.tensor([logits]), SequenceConfig(8, cut=True), sorted(GLOSS_OF), 6
    )


def test_clip_stats_count_detected_parts() -> None:
    stats = clip_stats(_clip(frames=10, hands_from=4))
    assert stats.frames == 10
    assert stats.pose == 1.0
    assert stats.right_hand == 0.6
    assert stats.left_hand == 0.0
    assert stats.any_hand == 0.6


def test_degrade_keeps_every_nth_frame_and_blanks_hands() -> None:
    clip = _clip(frames=12)
    half = degrade(clip, step=2, drop=0.0, rng=np.random.default_rng(0))
    assert half.pose.shape[0] == 6
    np.testing.assert_array_equal(half.pose, clip.pose[::2])

    lossy = degrade(clip, step=1, drop=1.0, rng=np.random.default_rng(0))
    assert not lossy.right_hand.any()
    np.testing.assert_array_equal(lossy.pose, clip.pose)  # the body is untouched
    assert clip.right_hand.any()  # the input clip is never modified


def test_score_clip_shows_the_policy_answer_and_the_unmasked_top5() -> None:
    # Class 5 (outside the vocabulary) wins overall; inside it, KIMLIK is far ahead.
    service = _service([0.0, 1.0, 0.0, 6.0, 1.0, 8.0])
    scored = score_clip(service, POLICY, GLOSS_OF, NAMES, _clip())
    assert scored.decision == "confident"
    assert scored.shown == ("KIMLIK",)
    assert [name for name, _ in scored.full_top[:2]] == ["zaman", "KIMLIK"]
    assert 0.10 < scored.vocab_mass < 0.15


def test_load_session_refuses_other_json(tmp_path: Path) -> None:
    other = tmp_path / "other.json"
    other.write_text(json.dumps({"frames": []}), encoding="utf-8")
    with pytest.raises(ValueError, match="not a kiosk capture session"):
        load_session(other)


def _frame(with_hand: bool) -> dict[str, list[list[float]]]:
    return {
        "pose": [[0.5, 0.5]] * 33,
        "face": [],
        "right_hand": [[0.4, 0.4]] * 21 if with_hand else [],
        "left_hand": [],
    }


def test_score_sessions_counts_labelled_accuracy(tmp_path: Path) -> None:
    session = tmp_path / "s.json"
    captures = [
        {"label": "KIMLIK", "stats": {"fps": 12.5, "anyHand": 1}, "frames": [_frame(True)] * 6},
        {"label": "PARA", "stats": {"fps": 12.5, "anyHand": 1}, "frames": [_frame(True)] * 6},
        {"label": "CUZDAN", "stats": {}, "frames": [_frame(False)] * 6},
    ]
    session.write_text(json.dumps({"kind": SESSION_KIND, "captures": captures}), encoding="utf-8")
    model = Model(_service([0.0, 1.0, 0.0, 6.0, 1.0, 2.0]), POLICY, GLOSS_OF, NAMES)

    report = score_sessions([session], model)

    assert "Labelled captures: 2. Top-1 50%" in report
    assert "no hands" in report
    assert "| 12.5 |" in report


def test_part_gaps_spot_swapped_hands() -> None:
    clip = _clip(frames=6)
    swapped = HolisticClip(
        pose=clip.pose, face=clip.face, right_hand=clip.left_hand, left_hand=clip.right_hand
    )
    assert part_gaps(clip, clip)["pose"] == 0.0
    gaps = part_gaps(clip, swapped)
    assert gaps["right_hand"] is None  # swapped's right hand is never seen
    assert gaps["right_vs_left"] == 0.0
    assert part_gaps(clip, _clip(frames=5)) == {}
