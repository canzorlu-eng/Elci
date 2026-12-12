"""Tests for Push-to-Sign request validation (Roadmap Step 2.1, API_SPEC §2)."""

import math
from typing import Any

import pytest
from pydantic import ValidationError

from backend.schemas.sign import MAX_FRAMES, RecognizeRequest


def _frame(**overrides: Any) -> dict[str, Any]:
    frame: dict[str, Any] = {
        "pose": [[0.5, 0.4]] * 33,
        "face": [[0.5, 0.3, -0.01]] * 478,
        "left_hand": [],
        "right_hand": [[0.6, 0.5]] * 21,
    }
    return {**frame, **overrides}


def _request(frames: list[dict[str, Any]], **overrides: Any) -> dict[str, Any]:
    return {
        "session_id": "sess_01",
        "kiosk_point": "beyaz_masa_pilot_1",
        "mediapipe_ms": 120.5,
        "frames": frames,
        **overrides,
    }


def test_valid_request_with_undetected_parts_is_accepted() -> None:
    request = RecognizeRequest.model_validate(_request([_frame(), _frame(face=[], pose=[])]))

    assert len(request.frames) == 2
    assert request.frames[1].face == []


def test_empty_frames_list_is_rejected() -> None:
    with pytest.raises(ValidationError, match="frames"):
        RecognizeRequest.model_validate(_request([]))


def test_more_than_max_frames_is_rejected() -> None:
    with pytest.raises(ValidationError, match="frames"):
        RecognizeRequest.model_validate(_request([_frame()] * (MAX_FRAMES + 1)))


@pytest.mark.parametrize("bad", [math.nan, math.inf, 5.0, -3.0])
def test_non_finite_or_out_of_range_coordinates_are_rejected(bad: float) -> None:
    with pytest.raises(ValidationError):
        RecognizeRequest.model_validate(_request([_frame(right_hand=[[bad, 0.5]] * 21)]))


def test_missing_landmark_group_is_rejected() -> None:
    frame = _frame()
    del frame["face"]

    with pytest.raises(ValidationError, match="face"):
        RecognizeRequest.model_validate(_request([frame]))


@pytest.mark.parametrize(
    ("group", "points"),
    [("pose", 32), ("face", 467), ("right_hand", 20), ("left_hand", 22)],
)
def test_wrong_point_count_is_rejected(group: str, points: int) -> None:
    with pytest.raises(ValidationError, match=group):
        RecognizeRequest.model_validate(_request([_frame(**{group: [[0.5, 0.5]] * points})]))


def test_points_need_two_or_three_coordinates() -> None:
    with pytest.raises(ValidationError):
        RecognizeRequest.model_validate(_request([_frame(right_hand=[[0.5]] * 21)]))


@pytest.mark.parametrize("field", ["session_id", "kiosk_point"])
def test_identifiers_are_short_and_plain(field: str) -> None:
    with pytest.raises(ValidationError, match=field):
        RecognizeRequest.model_validate(_request([_frame()], **{field: "x" * 65}))
    with pytest.raises(ValidationError, match=field):
        RecognizeRequest.model_validate(_request([_frame()], **{field: "a b/c"}))


def test_unknown_fields_are_rejected() -> None:
    with pytest.raises(ValidationError, match="video"):
        RecognizeRequest.model_validate({**_request([_frame()]), "video": "base64..."})
