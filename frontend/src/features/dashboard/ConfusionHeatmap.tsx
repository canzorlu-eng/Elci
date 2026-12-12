import { INK_2, rampColor } from './chartTokens'
import type { Confusion } from './dashboardApi'
import { count, pct } from './format'
import { TableView, Tooltip } from './Tooltip'
import { useTip } from './useTip'

const CELL = 11
const LABEL = 64 // room for the gloss names on both axes
const MAX_CONFUSIONS = 12

/** True sign (rows) × predicted sign (columns), shaded by the share of each row. */
export function ConfusionHeatmap({ confusion }: { confusion: Confusion }) {
  const { tip, show, hide } = useTip()
  const { labels, matrix } = confusion
  const size = labels.length * CELL
  const rowTotals = matrix.map((row) => row.reduce((sum, cell) => sum + cell, 0))
  const mistakes = labels
    .flatMap((truth, i) =>
      matrix[i].map((cell, j) => ({ truth, predicted: labels[j], cell, off: i !== j })),
    )
    .filter((entry) => entry.off && entry.cell > 0)
    .sort((a, b) => b.cell - a.cell)
    .slice(0, MAX_CONFUSIONS)

  return (
    <figure className="relative overflow-x-auto">
      <svg
        viewBox={`0 0 ${LABEL + size} ${LABEL + size}`}
        width={LABEL + size}
        role="img"
        aria-label={`${labels.length} işaretin karışıklık matrisi; en sık karışanlar aşağıdaki tabloda`}
      >
        {labels.map((label, i) => (
          <g key={label}>
            <text x={LABEL - 4} y={LABEL + i * CELL + CELL / 2} dy="0.32em" textAnchor="end" fontSize={8} fill={INK_2}>
              {label}
            </text>
            <text
              transform={`translate(${LABEL + i * CELL + CELL / 2},${LABEL - 4}) rotate(-90)`}
              dy="0.32em"
              fontSize={8}
              fill={INK_2}
            >
              {label}
            </text>
          </g>
        ))}
        {matrix.map((row, i) =>
          row.map((cell, j) => {
            const share = rowTotals[i] ? cell / rowTotals[i] : 0
            return (
              <rect
                key={`${i}-${j}`}
                x={LABEL + j * CELL}
                y={LABEL + i * CELL}
                width={CELL - 1}
                height={CELL - 1}
                rx={1}
                fill={cell ? rampColor(share) : '#f4f2ed'}
                onPointerMove={() =>
                  show({
                    x: LABEL + j * CELL + CELL / 2,
                    y: LABEL + i * CELL,
                    content: (
                      <>
                        <strong className="block text-base">
                          {count(cell)} klip · {pct(share)}
                        </strong>
                        <span className="text-ink/70">
                          {labels[i]} → {labels[j]}
                        </span>
                      </>
                    ),
                  })
                }
                onPointerLeave={hide}
              />
            )
          }),
        )}
      </svg>
      <Tooltip tip={tip} />
      <TableView caption="En sık karışan işaretler">
        <thead>
          <tr className="text-ink/70">
            <th className="py-1 font-semibold">Gerçek işaret</th>
            <th className="py-1 font-semibold">Tahmin</th>
            <th className="py-1 text-right font-semibold">Klip</th>
          </tr>
        </thead>
        <tbody>
          {mistakes.map((entry) => (
            <tr key={`${entry.truth}-${entry.predicted}`} className="border-t border-ink/10">
              <td className="py-1">{entry.truth}</td>
              <td className="py-1">{entry.predicted}</td>
              <td className="py-1 text-right">{count(entry.cell)}</td>
            </tr>
          ))}
        </tbody>
      </TableView>
    </figure>
  )
}
