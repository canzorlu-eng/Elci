"""Tests for PoET-compatible landmark features (Roadmap Step 2.2, FR-003, D17)."""

import importlib.util
import sys
import types
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from backend.services.preprocessing import (
    FEATURE_DIM,
    FloatArray,
    HolisticClip,
    PoetPoints,
    poet_features,
    poet_points,
    points_features,
)

POET_SRC = Path("models/poet/src")
RNG_SEED = 7


def _random_clip(frames: int = 12, face_points: int = 468, seed: int = RNG_SEED) -> HolisticClip:
    rng = np.random.default_rng(seed)
    return HolisticClip(
        pose=rng.uniform(0.2, 0.8, (frames, 33, 3)),
        face=rng.uniform(0.3, 0.6, (frames, face_points, 3)),
        right_hand=rng.uniform(0.1, 0.9, (frames, 21, 3)),
        left_hand=rng.uniform(0.1, 0.9, (frames, 21, 3)),
    )


def _transform(clip: HolisticClip, scale: float, shift: float) -> HolisticClip:
    def move(points: FloatArray) -> FloatArray:
        moved = points.copy()
        moved[..., :2] = moved[..., :2] * scale + shift
        return moved

    return HolisticClip(
        pose=move(clip.pose),
        face=move(clip.face),
        right_hand=move(clip.right_hand),
        left_hand=move(clip.left_hand),
    )


def test_output_has_one_188_dim_row_per_frame() -> None:
    features = poet_features(_random_clip(frames=9))

    assert features.shape == (9, FEATURE_DIM)
    assert features.dtype == np.float32


def test_features_are_computed_from_the_selected_points_alone() -> None:
    clip = _random_clip()

    points = poet_points(clip)

    assert points.upper_body.shape == (12, 12, 2)
    assert points.face.shape == (12, 43, 2)
    assert points.frames == 12
    np.testing.assert_array_equal(points_features(points), poet_features(clip))


def test_selected_points_reject_mismatched_frame_counts() -> None:
    points = poet_points(_random_clip())

    with pytest.raises(ValueError, match="frames"):
        PoetPoints(points.upper_body[:5], points.face, points.right_hand, points.left_hand)


def test_features_ignore_camera_distance_and_position() -> None:
    clip = _random_clip()

    original = poet_features(clip)
    moved = poet_features(_transform(clip, scale=2.5, shift=0.13))

    np.testing.assert_allclose(original, moved, atol=1e-5)


def test_shoulder_midpoint_is_the_arm_origin() -> None:
    clip = _random_clip(frames=1)
    right_shoulder, left_shoulder = clip.pose[0, 12, :2], clip.pose[0, 11, :2]

    features = poet_features(clip)

    shoulder_distance = np.linalg.norm(right_shoulder - left_shoulder)
    expected = (right_shoulder - (right_shoulder + left_shoulder) / 2) / shoulder_distance
    np.testing.assert_allclose(features[0, :2], expected, atol=1e-6)


def test_missing_hands_produce_zero_hand_features() -> None:
    clip = _random_clip()
    no_hands = HolisticClip(
        pose=clip.pose,
        face=clip.face,
        right_hand=np.zeros_like(clip.right_hand),
        left_hand=np.zeros_like(clip.left_hand),
    )

    features = poet_features(no_hands)

    assert not features[:, -80:].any()
    assert features[:, :-80].any()


def test_browser_478_point_face_mesh_matches_468_point_mesh() -> None:
    clip_478 = _random_clip(face_points=478)
    clip_468 = HolisticClip(
        pose=clip_478.pose,
        face=clip_478.face[:, :468],
        right_hand=clip_478.right_hand,
        left_hand=clip_478.left_hand,
    )

    np.testing.assert_array_equal(poet_features(clip_478), poet_features(clip_468))


def test_inputs_are_not_mutated() -> None:
    clip = _random_clip()
    before = [part.copy() for part in (clip.pose, clip.face, clip.right_hand, clip.left_hand)]

    poet_features(clip)

    for original, part in zip(
        before, (clip.pose, clip.face, clip.right_hand, clip.left_hand), strict=True
    ):
        np.testing.assert_array_equal(original, part)


@pytest.mark.parametrize(
    ("field", "shape"),
    [
        ("pose", (4, 32, 3)),
        ("face", (4, 400, 3)),
        ("right_hand", (4, 20, 3)),
        ("left_hand", (3, 21, 3)),
    ],
)
def test_malformed_shapes_are_rejected(field: str, shape: tuple[int, ...]) -> None:
    parts = {
        "pose": np.zeros((4, 33, 3)),
        "face": np.zeros((4, 468, 3)),
        "right_hand": np.zeros((4, 21, 3)),
        "left_hand": np.zeros((4, 21, 3)),
    }
    parts[field] = np.zeros(shape)

    with pytest.raises(ValueError, match=field):
        HolisticClip(**parts)


def test_empty_clip_is_rejected() -> None:
    with pytest.raises(ValueError, match="at least one frame"):
        HolisticClip(
            pose=np.zeros((0, 33, 3)),
            face=np.zeros((0, 468, 3)),
            right_hand=np.zeros((0, 21, 3)),
            left_hand=np.zeros((0, 21, 3)),
        )


def _load_poet_reference(monkeypatch: pytest.MonkeyPatch) -> Any:
    """Load PoET's extraction module without its import-time dependencies.

    `articulators_to_array` is pure numpy, but the module imports mediapipe (legacy API, gone in
    1.x), cv2 and protobuf at the top. Those are stubbed, and the module is loaded under a private
    name, so nothing leaks into later tests.
    """
    for name in ("mediapipe", "cv2", "protobuf_to_dict"):
        monkeypatch.setitem(sys.modules, name, types.ModuleType(name))
    spec = importlib.util.spec_from_file_location(
        "_poet_reference", POET_SRC / "mediapipe_extraction.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.skipif(not POET_SRC.exists(), reason="PoET source not fetched (models/poet/src)")
def test_numerically_equivalent_to_poet_reference(monkeypatch: pytest.MonkeyPatch) -> None:
    poet = _load_poet_reference(monkeypatch)
    clip = _random_clip(frames=20)

    reference = poet.articulators_to_array((clip.pose, clip.face, clip.right_hand, clip.left_hand))

    np.testing.assert_allclose(poet_features(clip), reference, rtol=1e-5, atol=1e-6)


@pytest.mark.skipif(not POET_SRC.exists(), reason="PoET source not fetched (models/poet/src)")
def test_equivalent_to_poet_when_a_hand_is_missing_all_clip(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    poet = _load_poet_reference(monkeypatch)
    clip = _random_clip(frames=6)
    one_handed = HolisticClip(
        pose=clip.pose, face=clip.face, right_hand=clip.right_hand, left_hand=np.zeros((6, 21, 3))
    )

    reference = poet.articulators_to_array(
        (one_handed.pose, one_handed.face, one_handed.right_hand, one_handed.left_hand)
    )

    np.testing.assert_allclose(poet_features(one_handed), reference, rtol=1e-5, atol=1e-6)
