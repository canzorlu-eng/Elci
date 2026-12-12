"""Push-to-Sign recognition: landmarks → decision → Turkish response (FR-002, FR-004, D10).

The response and its telemetry event are built together, so the dashboard always records
exactly what the citizen was shown. If no hand appears in any frame, the clip is rejected
without running the model: there was no sign to read. If the model put less than
`vocab_mass_min` of its unmasked belief on the vocabulary, the clip is rejected too: it is
most likely a sign outside the vocabulary (D19, ml/reports/oov_check.md).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol

import numpy as np
from numpy.typing import NDArray

from backend.config import Settings
from backend.db.repositories import TelemetryEvent
from backend.schemas.catalog import SignEntry
from backend.schemas.sign import (
    AmbiguousResponse,
    Candidate,
    ConfidentResponse,
    LandmarkFrame,
    Latency,
    RecognizeRequest,
    RejectedResponse,
    Sign,
)
from backend.services.confidence_policy import Decision, Thresholds, decide
from backend.services.preprocessing import FACE_POINTS, HAND_POINTS, POSE_POINTS, HolisticClip
from backend.services.slr_poet import Prediction, SlrResult

REJECT_MESSAGE_TR = (
    "İşaret net anlaşılamadı. Lütfen tekrar deneyin veya yazılı/tercüman desteğini seçin."
)
FALLBACK_OPTIONS = ("retry_sign", "text_input", "remote_interpreter")
TOP_CANDIDATES = 3
TELEMETRY_DECISION = {
    Decision.CONFIDENT: "confident_auto",
    Decision.AMBIGUOUS: "ambiguous_top3",
    Decision.REJECTED: "rejected",
}

RecognizeResult = ConfidentResponse | AmbiguousResponse | RejectedResponse


class SlrPredictor(Protocol):
    def predict(self, clip: HolisticClip) -> SlrResult: ...


@dataclass(frozen=True)
class RecognitionPolicy:
    """The 3-tier thresholds (FR-004) plus the out-of-vocabulary floor (D19)."""

    thresholds: Thresholds
    vocab_mass_min: float

    @classmethod
    def from_settings(cls, settings: Settings) -> RecognitionPolicy:
        return cls(
            thresholds=Thresholds(
                settings.slr_confident_min, settings.slr_margin_min, settings.slr_reject_below
            ),
            vocab_mass_min=settings.slr_vocab_mass_min,
        )

    def decide(self, result: SlrResult) -> Decision:
        """The 3-tier decision, overruled by the out-of-vocabulary floor (D19)."""
        if result.vocab_mass < self.vocab_mass_min:
            return Decision.REJECTED  # most likely a sign outside the vocabulary
        return decide([p.probability for p in result.ranked], self.thresholds)


@dataclass(frozen=True)
class Recognition:
    response: RecognizeResult
    telemetry: TelemetryEvent


def _part(frames: Sequence[LandmarkFrame], group: str, points: int) -> NDArray[np.float64]:
    """(frames, points, 2): x, y of the first `points` landmarks, zeros where undetected."""
    array = np.zeros((len(frames), points, 2))
    for index, frame in enumerate(frames):
        landmarks = getattr(frame, group)
        if landmarks:
            array[index] = [point[:2] for point in landmarks[:points]]
    return array


def clip_from_frames(frames: Sequence[LandmarkFrame]) -> HolisticClip:
    return HolisticClip(
        pose=_part(frames, "pose", POSE_POINTS),
        face=_part(frames, "face", FACE_POINTS),
        right_hand=_part(frames, "right_hand", HAND_POINTS),
        left_hand=_part(frames, "left_hand", HAND_POINTS),
    )


def has_hands(frames: Sequence[LandmarkFrame]) -> bool:
    return any(frame.left_hand or frame.right_hand for frame in frames)


class SignRecognizer:
    def __init__(
        self, slr: SlrPredictor, signs: Mapping[int, SignEntry], policy: RecognitionPolicy
    ) -> None:
        self._slr = slr
        self._signs = signs
        self._policy = policy

    def recognize(self, request: RecognizeRequest) -> Recognition:
        if not has_hands(request.frames):
            return self._rejected(request, top1=0.0, margin=0.0, slr_ms=0.0)
        result = self._slr.predict(clip_from_frames(request.frames))
        probabilities = [p.probability for p in result.ranked]
        top1, top2 = [*probabilities, 0.0, 0.0][:2]
        decision = self._policy.decide(result)
        if decision is Decision.REJECTED:
            return self._rejected(request, top1=top1, margin=top1 - top2, slr_ms=result.slr_ms)
        latency = Latency(slr_ms=round(result.slr_ms, 1))
        response: RecognizeResult
        if decision is Decision.CONFIDENT:
            response = ConfidentResponse(selected=self._sign(result.ranked[0]), latency_ms=latency)
        else:
            candidates = [
                Candidate(rank=rank, **self._sign(p).model_dump())
                for rank, p in enumerate(result.ranked[:TOP_CANDIDATES], start=1)
            ]
            response = AmbiguousResponse(candidates=candidates, latency_ms=latency)
        return Recognition(
            response, self._event(request, decision, top1, top1 - top2, result.slr_ms)
        )

    def _sign(self, prediction: Prediction) -> Sign:
        entry = self._signs[prediction.class_id]
        return Sign(
            gloss=entry.gloss,
            label_tr=entry.label_tr,
            confidence=round(prediction.probability, 4),
            icon=entry.icon,
        )

    def _rejected(
        self, request: RecognizeRequest, *, top1: float, margin: float, slr_ms: float
    ) -> Recognition:
        response = RejectedResponse(
            fallback_options=list(FALLBACK_OPTIONS),
            message_tr=REJECT_MESSAGE_TR,
            latency_ms=Latency(slr_ms=round(slr_ms, 1)),
        )
        event = self._event(request, Decision.REJECTED, top1, margin, slr_ms)
        return Recognition(response, event)

    @staticmethod
    def _event(
        request: RecognizeRequest, decision: Decision, top1: float, margin: float, slr_ms: float
    ) -> TelemetryEvent:
        return TelemetryEvent(
            kiosk_point=request.kiosk_point,
            decision_type=TELEMETRY_DECISION[decision],
            top1_confidence=top1,
            margin=margin,
            slr_ms=slr_ms,
            mediapipe_ms=request.mediapipe_ms,
        )
