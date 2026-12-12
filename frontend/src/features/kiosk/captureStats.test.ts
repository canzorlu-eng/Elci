import { describe, expect, it } from 'vitest'

import type { CapturedFrame } from './captureSource'
import { captureStats, captureWarnings } from './captureStats'

const HAND = Array.from({ length: 21 }, () => [0.5, 0.5])
const POSE = Array.from({ length: 33 }, () => [0.5, 0.5])

function frame(at: number, hands: { right?: boolean; left?: boolean } = {}): CapturedFrame {
  return {
    frame: {
      pose: POSE,
      face: [],
      right_hand: hands.right ? HAND : [],
      left_hand: hands.left ? HAND : [],
    },
    detectMs: 40,
    atMs: at,
  }
}

describe('captureStats', () => {
  it('measures the real frame rate and detection shares', () => {
    const captured = [0, 100, 200, 300].map((at, i) => frame(at, { right: i > 0 }))
    const stats = captureStats(captured)
    expect(stats).toMatchObject({ frames: 4, durationS: 0.3, fps: 10, detectMs: 40, pose: 1, face: 0 })
    expect(stats.rightHand).toBe(0.75)
    expect(stats.leftHand).toBe(0)
  })

  it('finds the longest hand gap inside the sign, not before or after it', () => {
    const hands = [false, true, false, false, false, true, false, false]
    const stats = captureStats(hands.map((right, i) => frame(i * 33, { right })))
    expect(stats.longestHandGap).toBe(3)
  })

  it('reports no frame rate without a clock (replay)', () => {
    const stats = captureStats([{ ...frame(0), atMs: undefined }, { ...frame(0), atMs: undefined }])
    expect(stats.fps).toBe(0)
    expect(captureWarnings(stats).some((w) => w.includes('fps'))).toBe(false)
  })
})

describe('captureWarnings', () => {
  it('warns about a slow camera, lost hands and a mirrored image', () => {
    const captured = [0, 100, 200, 300, 400].map((at) => frame(at, { left: at < 200 }))
    const warnings = captureWarnings(captureStats(captured)).join(' ')
    expect(warnings).toContain('Kare hızı düşük')
    expect(warnings).toContain('Eller karelerin yalnızca %40')
    expect(warnings).toContain('aynalıyor')
  })

  it('stays quiet for a clean 30 fps capture', () => {
    const captured = Array.from({ length: 60 }, (_, i) => frame(i * 33.3, { right: true }))
    expect(captureWarnings(captureStats(captured))).toEqual([])
  })
})
