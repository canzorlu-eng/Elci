import type { HolisticLandmarkerResult, NormalizedLandmark } from '@mediapipe/tasks-vision'
import { describe, expect, it } from 'vitest'

import {
  COORD_MAX,
  COORD_MIN,
  hasAnyHand,
  limitFrames,
  MAX_FRAMES,
  toLandmarkFrame,
} from './landmarkFrames'
import type { LandmarkFrame } from './signApi'

function points(count: number, x = 0.123456, y = 0.654321): NormalizedLandmark[] {
  return Array.from({ length: count }, () => ({ x, y, z: -0.5, visibility: 1 }))
}

function result(parts: Partial<HolisticLandmarkerResult>): HolisticLandmarkerResult {
  return {
    faceLandmarks: [],
    faceBlendshapes: [],
    poseLandmarks: [],
    poseWorldLandmarks: [],
    poseSegmentationMasks: [],
    leftHandLandmarks: [],
    leftHandWorldLandmarks: [],
    rightHandLandmarks: [],
    rightHandWorldLandmarks: [],
    ...parts,
  }
}

const EMPTY_FRAME: LandmarkFrame = { pose: [], face: [], left_hand: [], right_hand: [] }

describe('toLandmarkFrame', () => {
  it('keeps x and y of the first person, rounded to 4 decimals', () => {
    const frame = toLandmarkFrame(result({ poseLandmarks: [points(33)], rightHandLandmarks: [points(21)] }))

    expect(frame.pose).toHaveLength(33)
    expect(frame.pose[0]).toEqual([0.1235, 0.6543])
    expect(frame.right_hand).toHaveLength(21)
  })

  it('clamps off-screen extrapolations to the API bounds instead of failing the request', () => {
    const offScreen = [...points(31), { x: 0.5, y: 3.4, z: 0, visibility: 0 }, { x: -1.7, y: 0.5, z: 0, visibility: 0 }]
    const frame = toLandmarkFrame(result({ poseLandmarks: [offScreen] }))

    expect(frame.pose[31]).toEqual([0.5, COORD_MAX])
    expect(frame.pose[32]).toEqual([COORD_MIN, 0.5])
  })

  it('sends undetected parts as empty arrays', () => {
    const frame = toLandmarkFrame(result({ poseLandmarks: [points(33)] }))

    expect(frame.face).toEqual([])
    expect(frame.left_hand).toEqual([])
    expect(frame.right_hand).toEqual([])
  })
})

describe('limitFrames', () => {
  const frames = (count: number): LandmarkFrame[] =>
    Array.from({ length: count }, (_, i) => ({ ...EMPTY_FRAME, pose: [[i, i]] }))

  it('returns short clips unchanged', () => {
    const clip = frames(10)

    expect(limitFrames(clip)).toBe(clip)
  })

  it('evenly subsamples long clips to the cap, keeping the first and last frame', () => {
    const limited = limitFrames(frames(MAX_FRAMES * 2 + 7))

    expect(limited).toHaveLength(MAX_FRAMES)
    expect(limited[0].pose[0][0]).toBe(0)
    expect(limited[MAX_FRAMES - 1].pose[0][0]).toBe(MAX_FRAMES * 2 + 6)
  })
})

describe('hasAnyHand', () => {
  it('is false when no frame saw a hand', () => {
    expect(hasAnyHand([EMPTY_FRAME, EMPTY_FRAME])).toBe(false)
  })

  it('is true when any frame saw either hand', () => {
    expect(hasAnyHand([EMPTY_FRAME, { ...EMPTY_FRAME, left_hand: [[0.1, 0.2]] }])).toBe(true)
  })
})
