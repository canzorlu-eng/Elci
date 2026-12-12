import type { LandmarkFrame } from './signApi'

export interface CapturedFrame {
  frame: LandmarkFrame
  /** How long MediaPipe took for this frame (0 for replayed fixtures). */
  detectMs: number
  /** When the frame was read, in ms on a monotonic clock; absent for replayed fixtures. */
  atMs?: number
}

/**
 * Something that turns what the citizen signs into landmark frames: the camera, or a replay
 * fixture. Raw video stays inside the source and never leaves the browser (KVKK, ADR-0001).
 */
export interface CaptureSource {
  /** Deliver frames until the returned function is called; `onEnd` if the source runs out. */
  start(onFrame: (captured: CapturedFrame) => void, onEnd: () => void): () => void
  /** Release the camera and the model. */
  close(): void
}
