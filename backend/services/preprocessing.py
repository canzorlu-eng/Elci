"""PoET-compatible landmark features (Roadmap Step 2.2, FR-003, D17).

Turns one Push-to-Sign clip of MediaPipe Holistic landmarks into the 188-dim
per-frame features PoET was trained on (x, y only). PoET's docstring says 194;
its code and its AUTSL checkpoint (`keypoints: 188`) both use 188:

* arms  — pose 11..22 split into right (odd offsets) / left (even offsets),
          centred on the shoulder midpoint, scaled by the max shoulder distance;
* face  — 43 selected mesh points centred on the nose, scaled by the max face
          width, nose dropped (42 points);
* hands — 21 points each, centred on the wrist, scaled by the max mid-finger
          length over both hands, wrist dropped (20 points each).

Scale factors are maxima over the whole clip, so the clip is normalised as a
unit. Missing landmarks arrive as zeros and stay zero. Layout order follows
PoET: right arm, left arm, face, right hand, left hand.
"""

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

FloatArray = NDArray[np.floating]

POSE_POINTS = 33
FACE_POINTS = 468  # the browser's Tasks Vision mesh has 478 (+10 iris); extras are ignored
HAND_POINTS = 21

UPPER_BODY = slice(11, 23)
NOSE = [1]
HEAD = [93, 323, 152, 10]
LIPS = [12, 15, 271, 41, 407, 306, 403, 179, 96, 183, 76, 325]
LEFT_EYE = [33, 161, 159, 157, 133, 154, 145, 163]
RIGHT_EYE = [362, 384, 386, 388, 263, 390, 374, 381]
EYEBROWS = [46, 53, 52, 65, 55, 285, 295, 282, 283, 300]
FACE_INDICES = NOSE + HEAD + LIPS + LEFT_EYE + RIGHT_EYE + EYEBROWS
WRIST, MIDDLE_FINGER_MCP = 0, 9

FEATURE_DIM = 2 * (6 + 6 + (len(FACE_INDICES) - 1) + (HAND_POINTS - 1) * 2)  # 188


@dataclass(frozen=True)
class HolisticClip:
    """One clip of landmarks, each part shaped (frames, points, 2 or 3)."""

    pose: FloatArray
    face: FloatArray
    right_hand: FloatArray
    left_hand: FloatArray

    def __post_init__(self) -> None:
        frames = self.pose.shape[0] if self.pose.ndim == 3 else -1
        if frames < 1:
            raise ValueError("clip must contain at least one frame")
        _check_part("pose", self.pose, frames, POSE_POINTS, exact=True)
        _check_part("face", self.face, frames, FACE_POINTS, exact=False)
        _check_part("right_hand", self.right_hand, frames, HAND_POINTS, exact=True)
        _check_part("left_hand", self.left_hand, frames, HAND_POINTS, exact=True)


def _check_part(name: str, part: FloatArray, frames: int, points: int, *, exact: bool) -> None:
    has_points = part.ndim == 3 and (part.shape[1] == points if exact else part.shape[1] >= points)
    if not has_points or part.shape[0] != frames or part.shape[2] < 2:
        want = f"({frames}, {points}{'' if exact else '+'}, 2|3)"
        raise ValueError(f"{name} must have shape {want}, got {part.shape}")


@dataclass(frozen=True)
class PoetPoints:
    """The raw image x, y of the points PoET reads: about 4% of a clip's landmarks.

    Training augments these (ml/augment_tid.py) before `points_features` normalizes them.
    """

    upper_body: FloatArray  # (frames, 12, 2): pose 11-22, shoulders to hands
    face: FloatArray  # (frames, 43, 2): FACE_INDICES
    right_hand: FloatArray  # (frames, 21, 2)
    left_hand: FloatArray  # (frames, 21, 2)

    @property
    def frames(self) -> int:
        return int(self.upper_body.shape[0])

    def __post_init__(self) -> None:
        parts = (self.upper_body, self.face, self.right_hand, self.left_hand)
        if len({part.shape[0] for part in parts}) != 1:
            raise ValueError(
                f"all parts need the same number of frames, got {[p.shape for p in parts]}"
            )


def poet_points(clip: HolisticClip) -> PoetPoints:
    return PoetPoints(
        upper_body=np.array(clip.pose[:, UPPER_BODY, :2]),
        face=np.array(clip.face[:, FACE_INDICES, :2]),
        right_hand=np.array(clip.right_hand[..., :2]),
        left_hand=np.array(clip.left_hand[..., :2]),
    )


def points_features(points: PoetPoints) -> NDArray[np.float32]:
    """Return a new (frames, 188) float32 array; the points are never modified."""
    right_arm, left_arm = _arms(points.upper_body)
    face = _face(points.face)
    right_hand, left_hand = _hands(points.right_hand, points.left_hand)
    parts = (right_arm, left_arm, face, right_hand, left_hand)
    rows = [part.reshape(points.frames, -1) for part in parts]
    return np.concatenate(rows, axis=1).astype(np.float32)


def poet_features(clip: HolisticClip) -> NDArray[np.float32]:
    """Return a new (frames, 188) float32 array; the clip is never modified."""
    return points_features(poet_points(clip))


def _arms(body: FloatArray) -> tuple[FloatArray, FloatArray]:
    right, left = body[:, 1::2, :], body[:, ::2, :]
    right_shoulder, left_shoulder = right[:, 0, :], left[:, 0, :]
    origin = ((right_shoulder + left_shoulder) / 2)[:, None, :]
    scale = _clip_max(np.linalg.norm(right_shoulder - left_shoulder, axis=1))
    return (right - origin) / scale, (left - origin) / scale


def _face(mesh: FloatArray) -> FloatArray:
    centred = mesh - mesh[:, :1, :]
    scale = _clip_max(np.linalg.norm(centred[:, 2, :] - centred[:, 1, :], axis=1))
    return (centred / scale)[:, 1:, :]


def _hands(right: FloatArray, left: FloatArray) -> tuple[FloatArray, FloatArray]:
    right_centred = right - right[:, WRIST : WRIST + 1, :]
    left_centred = left - left[:, WRIST : WRIST + 1, :]
    finger_lengths = np.concatenate(
        [
            np.linalg.norm(right_centred[:, MIDDLE_FINGER_MCP, :], axis=1),
            np.linalg.norm(left_centred[:, MIDDLE_FINGER_MCP, :], axis=1),
        ]
    )
    scale = _clip_max(finger_lengths)
    return (right_centred / scale)[:, 1:, :], (left_centred / scale)[:, 1:, :]


def _clip_max(distances: FloatArray) -> float:
    """Clip-level scale; 1.0 when every distance is zero (part missing in all frames)."""
    largest = float(distances.max())
    return largest if largest > 0 else 1.0
