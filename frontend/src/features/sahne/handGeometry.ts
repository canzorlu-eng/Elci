/**
 * The pitch deck's dot hand (04_SUNUM/elci_canli): MediaPipe's 21 hand points in a 400×460
 * box, bent per finger to make a few illustrative hand shapes. The shapes are decorative,
 * not real TİD signs.
 */
export type Pt = [number, number]

const BASE: Pt[] = [
  [200, 460], [140, 420], [100, 370], [75, 320], [55, 275], [150, 300], [140, 220], [135, 170],
  [130, 125], [200, 290], [200, 200], [200, 145], [200, 95], [248, 298], [258, 215], [264, 165],
  [268, 122], [290, 320], [310, 260], [322, 222], [332, 188],
]

const FINGERS = {
  thumb: [1, 2, 3, 4],
  index: [5, 6, 7, 8],
  middle: [9, 10, 11, 12],
  ring: [13, 14, 15, 16],
  pinky: [17, 18, 19, 20],
} as const

export type Finger = keyof typeof FINGERS
/** How far each finger curls, 0 (straight) to 1 (fist). */
export type Pose = Partial<Record<Finger, number>>

/** MediaPipe's hand connections (also used to draw live landmarks). */
export const HAND_BONES: ReadonlyArray<readonly [number, number]> = [
  [0, 1], [1, 2], [2, 3], [3, 4], [0, 5], [5, 6], [6, 7], [7, 8], [5, 9], [9, 10], [10, 11],
  [11, 12], [9, 13], [13, 14], [14, 15], [15, 16], [13, 17], [17, 18], [18, 19], [19, 20], [0, 17],
]

export const OPEN: Pose = {}
export const FLAT: Pose = { ring: 0.25, pinky: 0.4 }
export const TWO: Pose = { thumb: 0.3, ring: 1, pinky: 1 }
export const POINT: Pose = { thumb: 0.25, middle: 1, ring: 1, pinky: 1 }

function shape(pose: Pose): Pt[] {
  const points = BASE.map(([x, y]): Pt => [x, y])
  for (const finger of Object.keys(pose) as Finger[]) {
    const ids = FINGERS[finger]
    const curl = pose[finger] ?? 0
    const root = points[ids[0]]
    ids.slice(1).forEach((id, i) => {
      const k = i + 1
      const t = curl * (0.45 + 0.2 * k)
      const [ox, oy] = BASE[id]
      points[id] = [
        root[0] + (ox - root[0]) * (1 - t) + (200 - root[0]) * 0.18 * t,
        root[1] + (oy - root[1]) * (1 - t) + 70 * t * (k / 3),
      ]
    })
  }
  return points
}

/** The hand in `pose`, centred on (cx, cy), scaled by `scale` and turned by `degrees`. */
export function handAt(pose: Pose, cx: number, cy: number, scale = 1, degrees = 0): Pt[] {
  const r = (degrees * Math.PI) / 180
  const cos = Math.cos(r)
  const sin = Math.sin(r)
  return shape(pose).map(([x, y]): Pt => {
    const dx = (x - 200) * scale
    const dy = (y - 330) * scale
    return [cx + dx * cos - dy * sin, cy + dx * sin + dy * cos]
  })
}
