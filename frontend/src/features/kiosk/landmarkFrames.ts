import type { HolisticLandmarkerResult, NormalizedLandmark } from '@mediapipe/tasks-vision'

import type { LandmarkFrame, Point } from './signApi'

/** Must match the backend's request limit (Roadmap Step 2.1). */
export const MAX_FRAMES = 300
/**
 * Must match the backend's coordinate bounds (backend/schemas/sign.py). MediaPipe extrapolates
 * off-screen points, such as legs at a close kiosk camera, beyond the image; clamping them keeps
 * one far-off point from failing the whole request. In AUTSL the arms and hands that PoET reads
 * stay within [-0.04, 1.07], so clamping never changes them.
 */
export const COORD_MIN = -1
export const COORD_MAX = 2
const DECIMALS = 10_000 // 4 decimals: well below landmark noise, and a much smaller payload

function toCoordinate(value: number): number {
  const clamped = Math.min(COORD_MAX, Math.max(COORD_MIN, value))
  return Math.round(clamped * DECIMALS) / DECIMALS
}

function toPoints(people: NormalizedLandmark[][]): Point[] {
  const first = people[0] ?? []
  // PoET uses x, y only (Roadmap D17), so z is not sent.
  return first.map((landmark) => [toCoordinate(landmark.x), toCoordinate(landmark.y)])
}

/** Convert one MediaPipe Holistic result into an API frame. Only coordinates leave the browser. */
export function toLandmarkFrame(result: HolisticLandmarkerResult): LandmarkFrame {
  return {
    pose: toPoints(result.poseLandmarks),
    face: toPoints(result.faceLandmarks),
    left_hand: toPoints(result.leftHandLandmarks),
    right_hand: toPoints(result.rightHandLandmarks),
  }
}

/** Evenly subsample to at most `max` frames, always keeping the first and last frame. */
export function limitFrames(frames: LandmarkFrame[], max: number = MAX_FRAMES): LandmarkFrame[] {
  if (frames.length <= max) {
    return frames
  }
  const step = (frames.length - 1) / (max - 1)
  return Array.from({ length: max }, (_, i) => frames[Math.round(i * step)])
}

export function hasAnyHand(frames: LandmarkFrame[]): boolean {
  return frames.some((frame) => frame.left_hand.length > 0 || frame.right_hand.length > 0)
}
