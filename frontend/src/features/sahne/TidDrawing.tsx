type V3 = [number, number, number]

/** Finger thickness of an adult hand (mm), so recorded hands keep human proportions. */
const WIDTH = { thumb: 21, index: 19, middle: 19.5, ring: 18.5, pinky: 16, palmRound: 12, forearm: 52 }

export type Pt = [number, number]

const YELLOW = '#F5D90A' // Elçi sarısı: the active hand
const INK = '#0a1f4a' // gece: the tile background, so the outline reads as the gap between parts

type Part = { pts: Pt[]; width: number; depth: number; fill: string; closed?: boolean }

const CHAINS = [
  { ids: [1, 2, 3, 4], width: WIDTH.thumb },
  { ids: [5, 6, 7, 8], width: WIDTH.index },
  { ids: [9, 10, 11, 12], width: WIDTH.middle },
  { ids: [13, 14, 15, 16], width: WIDTH.ring },
  { ids: [17, 18, 19, 20], width: WIDTH.pinky },
] as const
const PALM = [0, 1, 2, 5, 9, 13, 17]

/**
 * A hand as drawable parts, from 21 landmarks in drawing units (x right, y down, z towards the
 * viewer). `mm` is drawing units per millimetre, so fingers keep a real hand's thickness.
 */
function handParts(p: V3[], fill: string, mm: number, forearm: boolean): Part[] {
  const xy = (v: V3): Pt => [v[0], v[1]]
  const depth = (ids: readonly number[]) => ids.reduce((sum, i) => sum + p[i][2], 0) / ids.length
  const parts: Part[] = []
  if (forearm) {
    const [wx, wy] = [p[0][0] - p[9][0], p[0][1] - p[9][1]]
    const k = (30 * mm) / (Math.hypot(wx, wy) || 1)
    parts.push({ pts: [xy(p[0]), [p[0][0] + wx * k, p[0][1] + wy * k]], width: WIDTH.forearm * mm, depth: depth([0]) - 60 * mm, fill })
  }
  parts.push({ pts: PALM.map((i) => xy(p[i])), width: WIDTH.palmRound * mm, depth: depth(PALM), fill, closed: true })
  for (const chain of CHAINS) {
    // A finger level with the palm is drawn over it, so its outline shows where it starts.
    parts.push({ pts: chain.ids.map((i) => xy(p[i])), width: chain.width * mm, depth: depth(chain.ids) + mm, fill })
  }
  return parts
}

/** Parts back to front, each outlined in navy, so overlapping fingers read like a line drawing. */
function Parts({ parts, outline }: { parts: Part[]; outline: number }) {
  const sorted = [...parts].sort((a, b) => a.depth - b.depth)
  return (
    <g strokeLinecap="round" strokeLinejoin="round">
      {sorted.map((part, i) => {
        const points = part.pts.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(' ')
        const Shape = part.closed ? 'polygon' : 'polyline'
        return (
          <g key={i}>
            <Shape points={points} stroke={INK} strokeWidth={part.width + outline * 2} fill={part.closed ? INK : 'none'} />
            <Shape points={points} stroke={part.fill} strokeWidth={part.width} fill={part.closed ? part.fill : 'none'} />
          </g>
        )
      })}
    </g>
  )
}

/** One frame of a recorded word sign: body points 0/11-16, then the two hands. */
export type SignFrame = { b: Pt[]; l: Pt[]; r: Pt[] }

const ARM_BONES: ReadonlyArray<readonly [number, number]> = [
  [1, 2], [1, 3], [3, 5], [2, 4], [4, 6],
]

/** Drawing units per millimetre for a recorded hand, from its palm (foreshortening only shrinks it). */
function recordedScale(h: Pt[]): number {
  const d = (a: number, b: number) => Math.hypot(h[a][0] - h[b][0], h[a][1] - h[b][1])
  return Math.max(d(0, 9) / 92, d(5, 17) / 54, d(0, 5) / 90)
}

/** A recorded signer: faint head and arms, hands drawn like the letter tiles. Never a face. */
export function SignerFrame({ frame, box }: { frame: SignFrame; box: { x: number; y: number; w: number; h: number } }) {
  const to = ([x, y]: Pt): Pt => [((x - box.x) / box.w) * 400, ((y - box.y) / box.h) * 400]
  const body = frame.b.map(to)
  const [nose, ls, rs] = body
  const shoulder = ls && rs ? Math.hypot(ls[0] - rs[0], ls[1] - rs[1]) : 80
  const hands = [frame.r, frame.l].filter((h) => h.length === 21).map((h) => h.map(to))
  const parts = hands.flatMap((h) => handParts(h.map(([x, y]): V3 => [x, y, 0]), YELLOW, recordedScale(h), false))
  return (
    <svg viewBox="0 0 400 400" className="size-full" aria-hidden="true">
      {nose && <circle cx={nose[0]} cy={nose[1]} r={shoulder * 0.3} fill="rgba(255,255,255,0.14)" />}
      <g stroke="rgba(255,255,255,0.22)" strokeWidth={shoulder * 0.2} strokeLinecap="round" fill="none">
        {body.length > 6 &&
          ARM_BONES.map(([a, b]) => <line key={`${a}-${b}`} x1={body[a][0]} y1={body[a][1]} x2={body[b][0]} y2={body[b][1]} />)}
      </g>
      <Parts parts={parts} outline={2} />
    </svg>
  )
}
