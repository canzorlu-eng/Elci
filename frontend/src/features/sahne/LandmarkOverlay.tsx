import { useEffect, useRef, type RefObject } from 'react'

import type { LandmarkFrame, Point } from '../kiosk/signApi'
import { HAND_BONES } from './handGeometry'

/** Shoulders, elbows and wrists: the arm points the sign model reads besides the hands. */
const ARM_POINTS = [11, 12, 13, 14, 15, 16]
const ARM_BONES: ReadonlyArray<readonly [number, number]> = [[11, 12], [11, 13], [13, 15], [12, 14], [14, 16]]
const HAND_SIZE = 21

type Props = {
  /** The latest frame MediaPipe produced; read every animation frame, never stored. */
  frame: RefObject<LandmarkFrame | null>
  video: RefObject<HTMLVideoElement | null>
  isActive: boolean
}

/**
 * Draws the points Elçi actually sends — hands and arms, never the face — in Elçi yellow over
 * the camera while a sign is being captured. `slice` matches the video's object-cover crop.
 */
export function LandmarkOverlay({ frame, video, isActive }: Props) {
  const svg = useRef<SVGSVGElement | null>(null)
  const dots = useRef<(SVGCircleElement | null)[]>([])
  const bones = useRef<(SVGLineElement | null)[]>([])

  useEffect(() => {
    const root = svg.current
    if (!isActive || root === null) {
      root?.setAttribute('opacity', '0')
      return undefined
    }
    root.setAttribute('opacity', '1')
    let request = 0
    const draw = () => {
      const width = video.current?.videoWidth || 640
      const height = video.current?.videoHeight || 480
      root.setAttribute('viewBox', `0 0 ${width} ${height}`)
      const current = frame.current
      const points: (Point | undefined)[] = current
        ? [
            ...ARM_POINTS.map((i) => current.pose[i]),
            ...Array.from({ length: HAND_SIZE }, (_, i) => current.left_hand[i]),
            ...Array.from({ length: HAND_SIZE }, (_, i) => current.right_hand[i]),
          ]
        : []
      const at = (p: Point | undefined) => (p && p.length >= 2 ? [p[0] * width, p[1] * height] : null)
      dots.current.forEach((dot, i) => {
        const xy = at(points[i])
        dot?.setAttribute('opacity', xy ? '1' : '0')
        if (xy) {
          dot?.setAttribute('cx', xy[0].toFixed(1))
          dot?.setAttribute('cy', xy[1].toFixed(1))
        }
      })
      segments.forEach((segment, i) => {
        const line = bones.current[i]
        const a = at(points[segment.a])
        const b = at(points[segment.b])
        line?.setAttribute('opacity', a && b ? '1' : '0')
        if (a && b) {
          line?.setAttribute('x1', a[0].toFixed(1))
          line?.setAttribute('y1', a[1].toFixed(1))
          line?.setAttribute('x2', b[0].toFixed(1))
          line?.setAttribute('y2', b[1].toFixed(1))
        }
      })
      request = requestAnimationFrame(draw)
    }
    request = requestAnimationFrame(draw)
    return () => cancelAnimationFrame(request)
  }, [frame, isActive, video])

  return (
    <svg
      ref={svg}
      opacity={0}
      preserveAspectRatio="xMidYMid slice"
      aria-hidden="true"
      focusable="false"
      className="pointer-events-none absolute inset-0 size-full transition-opacity duration-300"
    >
      <g stroke="#F5D90A" strokeOpacity={0.7} strokeWidth={3} strokeLinecap="round">
        {segments.map((segment, i) => (
          <line
            key={segment.key}
            ref={(el) => {
              bones.current[i] = el
            }}
          />
        ))}
      </g>
      <g fill="#F5D90A">
        {Array.from({ length: ARM_POINTS.length + 2 * HAND_SIZE }, (_, i) => (
          <circle
            key={`p${i}`}
            r={i < ARM_POINTS.length ? 6 : 4}
            ref={(el) => {
              dots.current[i] = el
            }}
          />
        ))}
      </g>
    </svg>
  )
}

/** Bones as index pairs into the flat `points` list built in `draw`: arms, then both hands. */
const arm = (poseIndex: number) => ARM_POINTS.indexOf(poseIndex)
const hand = (side: 0 | 1, i: number) => ARM_POINTS.length + side * HAND_SIZE + i

const segments: { key: string; a: number; b: number }[] = [
  ...ARM_BONES.map(([a, b]) => ({ key: `arm${a}-${b}`, a: arm(a), b: arm(b) })),
  ...([0, 1] as const).flatMap((side) =>
    HAND_BONES.map(([a, b]) => ({ key: `h${side}-${a}-${b}`, a: hand(side, a), b: hand(side, b) })),
  ),
]
