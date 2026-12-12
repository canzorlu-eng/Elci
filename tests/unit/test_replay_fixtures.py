"""Tests for the kiosk replay fixture writer (Roadmap Step 2.6)."""

import numpy as np

from backend.schemas.sign import COORD_MAX, RecognizeRequest
from backend.services.preprocessing import HolisticClip
from ml.replay_fixtures import Scored, clip_to_frames, pick_ambiguous, pick_confident, strip_hands


def _clip(frames: int = 3) -> HolisticClip:
    rng = np.random.default_rng(0)
    right = rng.random((frames, 21, 3))
    right[1] = 0  # hand lost in the middle frame
    pose = rng.random((frames, 33, 3))
    pose[0, 32, 1] = 2.7  # an off-screen extrapolation
    return HolisticClip(
        pose=pose,
        face=rng.random((frames, 478, 3)),
        right_hand=right,
        left_hand=np.zeros((frames, 21, 3)),
    )


def test_clip_frames_are_a_valid_api_request() -> None:
    frames = clip_to_frames(_clip())

    request = RecognizeRequest.model_validate(
        {"session_id": "replay", "kiosk_point": "demo", "frames": frames}
    )

    assert len(request.frames) == 3
    assert frames[0]["pose"][32][1] == COORD_MAX
    assert all(len(point) == 2 for point in frames[0]["face"])


def test_undetected_parts_become_empty_lists() -> None:
    frames = clip_to_frames(_clip())

    assert frames[1]["right_hand"] == []
    assert all(frame["left_hand"] == [] for frame in frames)
    assert len(frames[0]["right_hand"]) == 21


def test_strip_hands_returns_new_frames_without_hands() -> None:
    frames = clip_to_frames(_clip())

    stripped = strip_hands(frames)

    assert all(not f["left_hand"] and not f["right_hand"] for f in stripped)
    assert len(frames[0]["right_hand"]) == 21  # input untouched


def _scored(video: str, decision: str, top1: float, glosses: tuple[str, ...]) -> Scored:
    return Scored(video_id=video, gloss="CUZDAN", decision=decision, top1=top1, glosses=glosses)


def test_confident_pick_is_the_most_confident_correct_clip() -> None:
    clips = [
        _scored("a", "confident", 0.81, ("CUZDAN",)),
        _scored("b", "confident", 0.97, ("KIMLIK",)),  # wrong sign: never picked
        _scored("c", "confident", 0.93, ("CUZDAN",)),
        _scored("d", "ambiguous", 0.60, ("CUZDAN", "PARA", "YOK")),
    ]

    picked = pick_confident(clips)

    assert picked is not None
    assert picked.video_id == "c"


def test_ambiguous_pick_offers_the_right_sign_among_the_three() -> None:
    clips = [
        _scored("a", "ambiguous", 0.50, ("PARA", "YOK", "DUN")),
        _scored("b", "ambiguous", 0.45, ("PARA", "CUZDAN", "YOK")),
    ]

    picked = pick_ambiguous(clips)

    assert picked is not None
    assert picked.video_id == "b"


def test_no_pick_when_nothing_qualifies() -> None:
    assert pick_confident([_scored("a", "rejected", 0.1, ())]) is None
    assert pick_ambiguous([]) is None
