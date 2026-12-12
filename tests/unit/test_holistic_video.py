"""Tests for the video → Holistic landmarks adapter (Roadmap Step 0.6, D17)."""

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pytest

from ml.holistic_video import HOLISTIC_MODEL, extract_clip, landmarks_to_array, open_landmarker


@dataclass(frozen=True)
class _Landmark:
    x: float
    y: float
    z: float


def test_detected_landmarks_become_xyz_rows() -> None:
    points = [_Landmark(0.1, 0.2, -0.3), _Landmark(0.4, 0.5, 0.6)]

    array = landmarks_to_array(points, expected=2)

    np.testing.assert_allclose(array, [[0.1, 0.2, -0.3], [0.4, 0.5, 0.6]])


def test_undetected_part_becomes_zeros() -> None:
    assert not landmarks_to_array([], expected=21).any()
    assert landmarks_to_array([], expected=21).shape == (21, 3)


def test_unexpected_point_count_is_an_error() -> None:
    with pytest.raises(ValueError, match="expected 21"):
        landmarks_to_array([_Landmark(0, 0, 0)] * 20, expected=21)


@pytest.mark.slow
@pytest.mark.skipif(not HOLISTIC_MODEL.exists(), reason="run `make fetch-models` first")
def test_real_model_on_an_empty_scene_gives_zero_landmarks(tmp_path: Path) -> None:
    cv2 = pytest.importorskip("cv2")
    video = tmp_path / "blank.mp4"
    writer = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"mp4v"), 30, (128, 128))
    for _ in range(5):
        writer.write(np.full((128, 128, 3), 200, dtype=np.uint8))
    writer.release()

    with open_landmarker() as landmarker:
        clip = extract_clip(video, landmarker)

    assert clip.pose.shape == (5, 33, 3)
    assert clip.face.shape == (5, 478, 3)
    assert not clip.right_hand.any()
