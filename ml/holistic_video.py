"""Video file → MediaPipe Holistic landmarks (Roadmap Step 0.6, D17).

Uses the Tasks `HolisticLandmarker` with the same `holistic_landmarker.task` file the kiosk
loads in the browser, so training-time and kiosk-time landmarks come from one model. The
legacy `mp.solutions.holistic` that PoET used is gone in mediapipe 1.x.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any, Protocol

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks.python import BaseOptions, vision
from numpy.typing import NDArray

from backend.services.preprocessing import HAND_POINTS, POSE_POINTS, HolisticClip

HOLISTIC_MODEL = Path("frontend/public/mediapipe/holistic_landmarker.task")
FACE_MESH_POINTS = 478  # Tasks face mesh: 468 + 10 iris points
MS_PER_SECOND = 1000


class _Point(Protocol):
    @property
    def x(self) -> float: ...
    @property
    def y(self) -> float: ...
    @property
    def z(self) -> float: ...


def landmarks_to_array(points: Sequence[_Point], expected: int) -> NDArray[np.float64]:
    """(expected, 3) array of x, y, z; all zeros when the part was not detected."""
    if not points:
        return np.zeros((expected, 3))
    if len(points) != expected:
        raise ValueError(f"expected {expected} landmarks, got {len(points)}")
    return np.array([[p.x, p.y, p.z] for p in points], dtype=np.float64)


def open_landmarker(model: Path = HOLISTIC_MODEL) -> Any:
    """A VIDEO-mode landmarker; use it as a context manager and only for one video at a time."""
    options = vision.HolisticLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=str(model)),
        running_mode=vision.RunningMode.VIDEO,
    )
    return vision.HolisticLandmarker.create_from_options(options)


def extract_clip(video: Path, landmarker: Any) -> HolisticClip:
    """Run every frame of `video` through `landmarker`. Frames never leave this process."""
    capture = cv2.VideoCapture(str(video))
    if not capture.isOpened():
        raise ValueError(f"cannot open video: {video.name}")
    fps = capture.get(cv2.CAP_PROP_FPS) or 30.0
    parts: dict[str, list[NDArray[np.float64]]] = {"pose": [], "face": [], "right": [], "left": []}
    try:
        index = 0
        while True:
            ok, bgr = capture.read()
            if not ok:
                break
            rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
            image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            result = landmarker.detect_for_video(image, int(index * MS_PER_SECOND / fps))
            parts["pose"].append(landmarks_to_array(result.pose_landmarks, POSE_POINTS))
            parts["face"].append(landmarks_to_array(result.face_landmarks, FACE_MESH_POINTS))
            parts["right"].append(landmarks_to_array(result.right_hand_landmarks, HAND_POINTS))
            parts["left"].append(landmarks_to_array(result.left_hand_landmarks, HAND_POINTS))
            index += 1
    finally:
        capture.release()
    if index == 0:
        raise ValueError(f"no frames decoded: {video.name}")
    return HolisticClip(
        pose=np.stack(parts["pose"]),
        face=np.stack(parts["face"]),
        right_hand=np.stack(parts["right"]),
        left_hand=np.stack(parts["left"]),
    )
