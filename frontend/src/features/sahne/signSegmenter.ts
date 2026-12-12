import type { CapturedFrame } from '../kiosk/captureSource'
import type { LandmarkFrame, Point } from '../kiosk/signApi'

/**
 * Hands-down segmentation: the citizen raises a hand, signs, and lowers it; each raise-and-lower
 * becomes one capture, so one capture is still one sign (Roadmap D2), without Başlat/Bitir.
 *
 * A hand counts as raised when its wrist is above a "rest line" a little below the shoulders,
 * measured in shoulder widths so it works at any distance from the camera. In AUTSL (what the
 * model learned from) resting wrists sit ~1.3 shoulder widths below the shoulders and signing
 * wrists ~0.5, so the default line is drawn at 0.85. Hands often vanish for a few frames while
 * moving fast, so a sign only ends after `endFrames` frames in a row without a raised hand.
 */
export interface SegmenterOptions {
  /** Rest line depth below the shoulders, in shoulder widths. */
  restDepth: number
  /** Width / height of the image the landmarks were normalised to (camera 4:3; AUTSL 1:1). */
  aspect: number
  /** Raised frames in a row needed to start a sign. */
  startFrames: number
  /** Frames in a row without a raised hand that end a sign. */
  endFrames: number
  /** Frames kept from just before the sign started: the hand's rise is part of the sign. */
  preRoll: number
  /** A segment with fewer frames that show a raised hand is a twitch, not a sign: dropped. */
  minRaisedFrames: number
  /** Safety stop for a hand that never comes down (~8 s at 30 fps). */
  maxFrames: number
}

export const DEFAULT_SEGMENTER: SegmenterOptions = {
  restDepth: 0.85,
  aspect: 4 / 3,
  startFrames: 3,
  endFrames: 8,
  preRoll: 10,
  minRaisedFrames: 6,
  maxFrames: 240,
}

const LEFT_SHOULDER = 11
const RIGHT_SHOULDER = 12
const HAND_POINTS = 21

export type SegmentPhase = 'rest' | 'signing'

export interface SegmentStep {
  phase: SegmentPhase
  /** Set once, on the frame that ends a sign. */
  segment?: CapturedFrame[]
}

const isPoint = (p: Point | undefined): p is Point => p !== undefined && p.length >= 2

/** Is any hand raised above the rest line in this frame? */
export function isHandRaised(frame: LandmarkFrame, { restDepth, aspect }: Pick<SegmenterOptions, 'restDepth' | 'aspect'>): boolean {
  const wrists = [frame.left_hand, frame.right_hand].filter((hand) => hand.length >= HAND_POINTS).map((hand) => hand[0])
  if (wrists.length === 0) {
    return false
  }
  const left = frame.pose[LEFT_SHOULDER]
  const right = frame.pose[RIGHT_SHOULDER]
  if (!isPoint(left) || !isPoint(right)) {
    return true // no body to measure against: a visible hand is the best signal there is
  }
  const shoulderY = (left[1] + right[1]) / 2
  const shoulderWidth = Math.abs(left[0] - right[0]) * aspect // in units of image height
  if (shoulderWidth < 1e-3) {
    return true
  }
  return wrists.some((wrist) => (wrist[1] - shoulderY) / shoulderWidth < restDepth)
}

export function createSegmenter(overrides: Partial<SegmenterOptions> = {}) {
  const options: SegmenterOptions = { ...DEFAULT_SEGMENTER, ...overrides }
  let phase: SegmentPhase = 'rest'
  let recent: CapturedFrame[] = [] // the pre-roll while resting
  let buffer: CapturedFrame[] = [] // the sign while signing
  let raisedRun = 0
  let loweredRun = 0
  let raisedCount = 0 // raised frames in the current sign

  const reset = () => {
    phase = 'rest'
    recent = []
    buffer = []
    raisedRun = 0
    loweredRun = 0
    raisedCount = 0
  }

  /** The sign so far, if it is long enough to be one; the segmenter goes back to rest. */
  const finish = (): CapturedFrame[] | undefined => {
    const segment = buffer
    const isSign = raisedCount >= options.minRaisedFrames
    reset()
    return isSign ? segment : undefined
  }

  return {
    push(captured: CapturedFrame): SegmentStep {
      const raised = isHandRaised(captured.frame, options)
      if (phase === 'rest') {
        recent = [...recent, captured].slice(-options.preRoll)
        raisedRun = raised ? raisedRun + 1 : 0
        if (raisedRun >= options.startFrames) {
          phase = 'signing'
          buffer = recent
          recent = []
          loweredRun = 0
          raisedCount = raisedRun
        }
        return { phase }
      }
      buffer = [...buffer, captured]
      loweredRun = raised ? 0 : loweredRun + 1
      raisedCount += raised ? 1 : 0
      if (loweredRun >= options.endFrames || buffer.length >= options.maxFrames) {
        return { phase: 'rest', segment: finish() }
      }
      return { phase }
    },
    /** End of the stream (a replay ran out, or the citizen pressed Durdur mid-sign). */
    flush(): CapturedFrame[] | undefined {
      return phase === 'signing' ? finish() : (reset(), undefined)
    },
    reset,
  }
}

export type Segmenter = ReturnType<typeof createSegmenter>
