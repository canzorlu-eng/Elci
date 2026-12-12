"""Push-to-Sign API schemas (Roadmap Step 2.1, API_SPEC §2).

Only landmark coordinates are accepted, never images: `extra="forbid"` refuses anything
else (KVKK, CLAUDE.md rule 2). Each group is either empty (not detected in that frame) or
has exactly the MediaPipe Holistic point count.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.services.preprocessing import FACE_POINTS, HAND_POINTS, POSE_POINTS

MAX_FRAMES = 300  # ~10 s at 30 fps; the browser subsamples longer captures (landmarkFrames.ts)
FACE_MESH_MAX = 478  # Tasks Vision mesh incl. iris; legacy mesh has 468
# Normalized landmarks may sit slightly outside the image; anything beyond this is garbage.
COORD_MIN, COORD_MAX = -1.0, 2.0

Coordinate = Annotated[float, Field(ge=COORD_MIN, le=COORD_MAX, allow_inf_nan=False)]
Point = Annotated[list[Coordinate], Field(min_length=2, max_length=3)]
PlainId = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")]
Probability = Annotated[float, Field(ge=0.0, le=1.0)]


class _Strict(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


def _require_count(points: list[list[float]], low: int, high: int, group: str) -> None:
    if points and not low <= len(points) <= high:
        expected = str(low) if low == high else f"{low}-{high}"
        raise ValueError(f"{group} must be empty or have {expected} points, got {len(points)}")


class LandmarkFrame(_Strict):
    pose: list[Point]
    face: list[Point]
    left_hand: list[Point]
    right_hand: list[Point]

    @field_validator("pose")
    @classmethod
    def _pose(cls, points: list[list[float]]) -> list[list[float]]:
        _require_count(points, POSE_POINTS, POSE_POINTS, "pose")
        return points

    @field_validator("face")
    @classmethod
    def _face(cls, points: list[list[float]]) -> list[list[float]]:
        _require_count(points, FACE_POINTS, FACE_MESH_MAX, "face")
        return points

    @field_validator("left_hand", "right_hand")
    @classmethod
    def _hand(cls, points: list[list[float]]) -> list[list[float]]:
        _require_count(points, HAND_POINTS, HAND_POINTS, "hand")
        return points


class RecognizeRequest(_Strict):
    session_id: PlainId
    kiosk_point: PlainId
    mediapipe_ms: Annotated[float, Field(ge=0, le=60_000)] | None = None
    frames: Annotated[list[LandmarkFrame], Field(min_length=1, max_length=MAX_FRAMES)]


class Sign(_Strict):
    gloss: str
    label_tr: str
    confidence: Probability
    icon: str


class Candidate(Sign):
    rank: Annotated[int, Field(ge=1, le=3)]


class Latency(_Strict):
    slr_ms: Annotated[float, Field(ge=0)]


FallbackOption = Literal["retry_sign", "text_input", "remote_interpreter"]


class ConfidentResponse(_Strict):
    decision: Literal["confident"] = "confident"
    selected: Sign
    candidates: list[Candidate] = Field(default_factory=list, max_length=0)
    latency_ms: Latency


class AmbiguousResponse(_Strict):
    decision: Literal["ambiguous"] = "ambiguous"
    selected: None = None
    candidates: Annotated[list[Candidate], Field(min_length=3, max_length=3)]
    latency_ms: Latency


class RejectedResponse(_Strict):
    decision: Literal["rejected"] = "rejected"
    selected: None = None
    candidates: list[Candidate] = Field(default_factory=list, max_length=0)
    fallback_options: list[FallbackOption]
    message_tr: str
    latency_ms: Latency


RecognizeResponse = Annotated[
    ConfidentResponse | AmbiguousResponse | RejectedResponse, Field(discriminator="decision")
]


class ErrorResponse(_Strict):
    """Standard error envelope for every 4xx/5xx (API_SPEC §7)."""

    error_code: str
    message: str
    details: dict[str, object] = Field(default_factory=dict)
