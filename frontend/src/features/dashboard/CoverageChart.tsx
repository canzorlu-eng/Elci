import type { PointerEvent } from 'react'

import { AXIS, GRID, INK_2, SERIES } from './chartTokens'
import type { CoveragePoint } from './dashboardApi'
import { pct } from './format'
import { TableView, Tooltip } from './Tooltip'
import { useTip } from './useTip'

const WIDTH = 520
const HEIGHT = 240
const PAD = { left: 48, right: 16, top: 16, bottom: 40 }
const Y_STEP = 0.02
const X_STEP = 0.05

interface Props {
  points: CoveragePoint[]
  operating: CoveragePoint
}

/** Accuracy of the answered share as the reject threshold rises (x: share answered). */
export function CoverageChart({ points, operating }: Props) {
  const { tip, show, hide } = useTip()
  const answered = points.filter((p): p is CoveragePoint & { accuracy: number } => p.accuracy !== null)
  if (answered.length < 2) {
    return <p className="text-ink/70">Eğri için yeterli değerlendirme yok.</p>
  }
  const lowest = Math.min(...answered.map((p) => p.accuracy), operating.accuracy ?? 1)
  const yMin = Math.floor(lowest / Y_STEP) * Y_STEP
  // The answered points sit near full coverage; zoom the x axis onto them.
  const xMin = Math.floor(Math.min(...answered.map((p) => p.coverage)) / X_STEP) * X_STEP
  const x = (coverage: number) => PAD.left + ((coverage - xMin) / (1 - xMin || 1)) * (WIDTH - PAD.left - PAD.right)
  const y = (accuracy: number) =>
    PAD.top + ((1 - accuracy) / (1 - yMin || 1)) * (HEIGHT - PAD.top - PAD.bottom)
  const ordered = [...answered].sort((a, b) => a.coverage - b.coverage)
  const path = ordered.map((p, i) => `${i ? 'L' : 'M'}${x(p.coverage)},${y(p.accuracy)}`).join(' ')
  const yTicks = Array.from({ length: Math.round((1 - yMin) / Y_STEP) + 1 }, (_, i) => yMin + i * Y_STEP)

  const onMove = (event: PointerEvent<SVGRectElement>) => {
    const box = event.currentTarget.ownerSVGElement?.getBoundingClientRect()
    if (!box) return
    const coverage = xMin + (((event.clientX - box.left) * (WIDTH / box.width) - PAD.left) / (WIDTH - PAD.left - PAD.right)) * (1 - xMin)
    const nearest = ordered.reduce((best, p) =>
      Math.abs(p.coverage - coverage) < Math.abs(best.coverage - coverage) ? p : best,
    )
    show({
      x: (x(nearest.coverage) / WIDTH) * box.width,
      y: (y(nearest.accuracy) / HEIGHT) * box.height,
      content: (
        <>
          <strong className="block text-base">{pct(nearest.accuracy)} doğru</strong>
          <span className="text-ink/70">
            {pct(nearest.coverage)} yanıtlanır · eşik {nearest.threshold.toFixed(2)}
          </span>
        </>
      ),
    })
  }

  return (
    <figure className="relative">
      <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} className="w-full" role="img" aria-label="Reddetme eşiğine göre yanıtlanan pay ve doğruluk">
        {yTicks.map((tick) => (
          <g key={tick}>
            <line x1={PAD.left} x2={WIDTH - PAD.right} y1={y(tick)} y2={y(tick)} stroke={GRID} strokeWidth={1} />
            <text x={PAD.left - 6} y={y(tick)} dy="0.32em" textAnchor="end" fontSize={11} fill={INK_2} className="tabular-nums">
              {pct(tick)}
            </text>
          </g>
        ))}
        <line x1={PAD.left} x2={WIDTH - PAD.right} y1={HEIGHT - PAD.bottom} y2={HEIGHT - PAD.bottom} stroke={AXIS} />
        {Array.from({ length: Math.round((1 - xMin) / X_STEP) + 1 }, (_, i) => xMin + i * X_STEP).map((tick) => (
          <text key={tick} x={x(tick)} y={HEIGHT - PAD.bottom + 16} textAnchor="middle" fontSize={11} fill={INK_2}>
            {pct(tick)}
          </text>
        ))}
        <text x={(PAD.left + WIDTH - PAD.right) / 2} y={HEIGHT - 6} textAnchor="middle" fontSize={11} fill={INK_2}>
          Yanıtlanan pay
        </text>
        <path d={path} fill="none" stroke={SERIES} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
        {operating.accuracy !== null && (
          <g>
            <circle cx={x(operating.coverage)} cy={y(operating.accuracy)} r={5} fill={SERIES} stroke="#ffffff" strokeWidth={2} />
            <text x={x(operating.coverage) - 8} y={y(operating.accuracy) + 18} textAnchor="end" fontSize={12} fill="#111418">
              Kiosk politikası: {pct(operating.coverage)} yanıt, {pct(operating.accuracy)} doğru
            </text>
          </g>
        )}
        <rect
          x={PAD.left}
          y={PAD.top}
          width={WIDTH - PAD.left - PAD.right}
          height={HEIGHT - PAD.top - PAD.bottom}
          fill="transparent"
          onPointerMove={onMove}
          onPointerLeave={hide}
        />
      </svg>
      <Tooltip tip={tip} />
      <TableView caption="Reddetme eşiği, yanıtlanan pay ve doğruluk">
        <thead>
          <tr className="text-ink/70">
            <th className="py-1 font-semibold">Eşik</th>
            <th className="py-1 text-right font-semibold">Yanıtlanan</th>
            <th className="py-1 text-right font-semibold">Doğruluk</th>
          </tr>
        </thead>
        <tbody>
          {points.map((p) => (
            <tr key={p.threshold} className="border-t border-ink/10">
              <td className="py-1">{p.threshold.toFixed(2)}</td>
              <td className="py-1 text-right">{pct(p.coverage)}</td>
              <td className="py-1 text-right">{p.accuracy === null ? '—' : pct(p.accuracy)}</td>
            </tr>
          ))}
        </tbody>
      </TableView>
    </figure>
  )
}
