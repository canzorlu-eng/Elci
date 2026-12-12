import { useEffect, useRef, useState } from 'react'

import { FLAT, HAND_BONES, handAt, OPEN, POINT, TWO, type Pose, type Pt } from './handGeometry'

/**
 * The deck's opening, as the kiosk's welcome: a dot hand signs across the screen, leaving
 * fading traces, then turns Elçi yellow ("understood") and starts again. Purely decorative.
 */

type Step = { pose: Pose; degrees: number; dx: number }

const STEPS: Step[] = [
  { pose: OPEN, degrees: -24, dx: -230 },
  { pose: FLAT, degrees: -10, dx: -100 },
  { pose: TWO, degrees: 2, dx: 30 },
  { pose: POINT, degrees: 14, dx: 150 },
  { pose: OPEN, degrees: 26, dx: 250 },
]
const SCALE = 1.05
const FIRST_MS = 900
const STEP_EVERY_MS = 650
const MOVE_MS = 560
const HOLD_MS = 1800
const CYCLE_MS = FIRST_MS + (STEPS.length - 1) * STEP_EVERY_MS + HOLD_MS
const TRACE_MS = 2600
const TRACES = STEPS.length - 1

const GREY = 'rgba(255,255,255,0.62)'
const GREY_BONE = 'rgba(255,255,255,0.22)'
const YELLOW = '#F5D90A'

const pointsOf = (step: Step): Pt[] => handAt(step.pose, step.dx, 0, SCALE, step.degrees)
const SHAPES = STEPS.map(pointsOf)
const ease = (t: number) => (t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2)

function prefersReducedMotion(): boolean {
  return window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false
}

type Layer = { dots: (SVGCircleElement | null)[]; bones: (SVGLineElement | null)[] }

function paint(layer: Layer, points: Pt[]) {
  layer.dots.forEach((dot, i) => {
    dot?.setAttribute('cx', points[i][0].toFixed(1))
    dot?.setAttribute('cy', points[i][1].toFixed(1))
  })
  layer.bones.forEach((bone, i) => {
    const [a, b] = HAND_BONES[i]
    bone?.setAttribute('x1', points[a][0].toFixed(1))
    bone?.setAttribute('y1', points[a][1].toFixed(1))
    bone?.setAttribute('x2', points[b][0].toFixed(1))
    bone?.setAttribute('y2', points[b][1].toFixed(1))
  })
}

function HandLayer({ layer, dotR, ...style }: { layer: Layer; dotR: number; fill: string; stroke: string }) {
  return (
    <>
      <g stroke={style.stroke} strokeWidth={4} strokeLinecap="round" style={{ transition: 'stroke .5s' }}>
        {HAND_BONES.map(([a, b], i) => (
          <line
            key={`${a}-${b}`}
            ref={(el) => {
              layer.bones[i] = el
            }}
          />
        ))}
      </g>
      <g fill={style.fill} style={{ transition: 'fill .5s' }}>
        {SHAPES[0].map((_, i) => (
          <circle
            // The 21 hand points never change order.
            // oxlint-disable-next-line react/no-array-index-key
            key={i}
            r={dotR}
            ref={(el) => {
              layer.dots[i] = el
            }}
          />
        ))}
      </g>
    </>
  )
}

export function SignHandIntro({ className = '' }: { className?: string }) {
  // Stable holders for element refs, filled by the ref callbacks below.
  const [hand] = useState<Layer>(() => ({ dots: [], bones: [] }))
  const [traces] = useState<Layer[]>(() => Array.from({ length: TRACES }, () => ({ dots: [], bones: [] })))
  const traceGroups = useRef<(SVGGElement | null)[]>([])
  const handGroup = useRef<SVGGElement | null>(null)

  useEffect(() => {
    const last = SHAPES[SHAPES.length - 1]
    const colour = (understood: boolean) => {
      handGroup.current?.setAttribute('data-understood', String(understood))
      const [bones, dots] = handGroup.current?.children ?? []
      bones?.setAttribute('stroke', understood ? YELLOW : GREY_BONE)
      dots?.setAttribute('fill', understood ? YELLOW : GREY)
    }
    if (prefersReducedMotion()) {
      paint(hand, last)
      colour(true)
      return undefined
    }

    let frame = 0
    const started = performance.now()
    const tick = (now: number) => {
      const t = (now - started) % CYCLE_MS
      // Which step the hand is moving to, and how far along.
      const step = t < FIRST_MS ? 0 : Math.min(STEPS.length - 1, 1 + Math.floor((t - FIRST_MS) / STEP_EVERY_MS))
      const stepStart = step === 0 ? 0 : FIRST_MS + (step - 1) * STEP_EVERY_MS
      const moveMs = step === 0 ? FIRST_MS : MOVE_MS
      const k = ease(Math.min(1, (t - stepStart) / moveMs))
      const from = step === 0 ? SHAPES[0].map(([x, y]): Pt => [x, y + 40]) : SHAPES[step - 1]
      const to = SHAPES[step]
      paint(hand, to.map(([x, y], i): Pt => [from[i][0] + (x - from[i][0]) * k, from[i][1] + (y - from[i][1]) * k]))
      colour(step === STEPS.length - 1 && k >= 1)

      // Each pose the hand has left stays behind as a fading grey trace.
      traces.forEach((trace, i) => {
        const leftAt = FIRST_MS + i * STEP_EVERY_MS
        const age = t - leftAt
        const group = traceGroups.current[i]
        if (age < 0) {
          group?.setAttribute('opacity', '0')
          return
        }
        paint(trace, SHAPES[i])
        group?.setAttribute('opacity', (0.32 * Math.max(0, 1 - age / TRACE_MS)).toFixed(3))
      })
      frame = requestAnimationFrame(tick)
    }
    frame = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(frame)
  }, [hand, traces])

  return (
    <svg viewBox="-520 -300 1040 560" className={className} aria-hidden="true" focusable="false">
      {traces.map((trace, i) => (
        <g
          // Fixed pool of trace layers, one per pose the hand leaves.
          // oxlint-disable-next-line react/no-array-index-key
          key={i}
          opacity={0}
          ref={(el) => {
            traceGroups.current[i] = el
          }}
        >
          <HandLayer layer={trace} dotR={6} fill="rgba(255,255,255,0.5)" stroke="rgba(255,255,255,0.35)" />
        </g>
      ))}
      <g ref={handGroup}>
        <HandLayer layer={hand} dotR={8} fill={GREY} stroke={GREY_BONE} />
      </g>
    </svg>
  )
}
