import { describe, expect, it } from 'vitest'

import type { CapturedFrame } from '../kiosk/captureSource'
import type { LandmarkFrame } from '../kiosk/signApi'
import { createSegmenter, isHandRaised } from './signSegmenter'

/** Shoulders at y 0.4, 0.2 wide (square image); one wrist at `wristY`, or no hand. */
function body(wristY: number | null): LandmarkFrame {
  const pose = Array.from({ length: 33 }, () => [0.5, 0.5])
  pose[11] = [0.6, 0.4]
  pose[12] = [0.4, 0.4]
  const hand = wristY === null ? [] : Array.from({ length: 21 }, () => [0.5, wristY])
  return { pose, face: [], left_hand: [], right_hand: hand }
}

const frames = (n: number, wristY: number | null): CapturedFrame[] =>
  Array.from({ length: n }, () => ({ frame: body(wristY), detectMs: 10 }))

const REST = 0.8 // 2 shoulder widths below the shoulders
const SIGN = 0.45 // 0.25 shoulder widths below

function run(stream: CapturedFrame[]) {
  const segmenter = createSegmenter({ aspect: 1 })
  const segments = stream.map((f) => segmenter.push(f).segment).filter((s) => s !== undefined)
  const tail = segmenter.flush()
  return tail ? [...segments, tail] : segments
}

describe('isHandRaised', () => {
  it('measures the wrist against the shoulders in shoulder widths', () => {
    expect(isHandRaised(body(SIGN), { restDepth: 0.85, aspect: 1 })).toBe(true)
    expect(isHandRaised(body(REST), { restDepth: 0.85, aspect: 1 })).toBe(false)
    expect(isHandRaised(body(null), { restDepth: 0.85, aspect: 1 })).toBe(false)
  })

  it('treats a visible hand as raised when no shoulders were found', () => {
    expect(isHandRaised({ ...body(REST), pose: [] }, { restDepth: 0.85, aspect: 1 })).toBe(true)
  })
})

describe('createSegmenter', () => {
  it('cuts one segment per raise and lower, keeping the rise as pre-roll', () => {
    const segments = run([...frames(15, REST), ...frames(20, SIGN), ...frames(12, REST), ...frames(20, SIGN), ...frames(12, REST)])

    expect(segments).toHaveLength(2)
    expect(segments[0].length).toBe(10 + 17 + 8) // pre-roll + rest of the sign + the lowering
  })

  it('does not end a sign on a short tracking dropout', () => {
    const segments = run([...frames(5, REST), ...frames(10, SIGN), ...frames(4, null), ...frames(10, SIGN), ...frames(10, REST)])

    expect(segments).toHaveLength(1)
  })

  it('drops a twitch too short to be a sign', () => {
    expect(run([...frames(10, REST), ...frames(4, SIGN), ...frames(10, REST)])).toHaveLength(0)
  })

  it('sends the sign in progress when the stream ends', () => {
    expect(run([...frames(5, REST), ...frames(20, SIGN)])).toHaveLength(1)
  })
})
