import { SERIES } from './chartTokens'
import type { NamedCount } from './dashboardApi'
import { count } from './format'
import { TableView } from './Tooltip'

interface Props {
  items: NamedCount[]
  caption: string
  label?: (name: string) => string
  keepOrder?: boolean // ordered categories (a lifecycle) keep their order; others rank
  empty: string
  format?: (value: number) => string
  scaleMax?: number // a share is drawn against 100%, not against the longest bar
}

/** Horizontal bars on one baseline, one hue, the count at each tip. */
export function RankedBars({
  items,
  caption,
  label = (name) => name,
  keepOrder = false,
  empty,
  format = count,
  scaleMax,
}: Props) {
  const rows = keepOrder ? items : [...items].sort((a, b) => b.count - a.count || a.name.localeCompare(b.name, 'tr'))
  const max = scaleMax ?? Math.max(0, ...rows.map((row) => row.count))
  if (max === 0 || rows.length === 0) {
    return <p className="text-ink/70">{empty}</p>
  }
  return (
    <figure>
      <ul aria-label={caption} className="space-y-2">
        {rows.map((row) => (
          <li key={row.name} className="grid grid-cols-[minmax(8rem,14rem)_1fr] items-center gap-3" title={`${label(row.name)}: ${format(row.count)}`}>
            <span className="truncate text-sm">{label(row.name)}</span>
            <span className="flex items-center gap-2">
              <span
                aria-hidden
                className="h-4 rounded-r"
                style={{ width: `${(row.count / max) * 85}%`, minWidth: row.count ? 4 : 0, background: SERIES }}
              />
              <span className="text-sm font-semibold tabular-nums">{format(row.count)}</span>
            </span>
          </li>
        ))}
      </ul>
      <TableView caption={caption}>
        <tbody>
          {rows.map((row) => (
            <tr key={row.name} className="border-t border-ink/10">
              <th className="py-1 font-normal">{label(row.name)}</th>
              <td className="py-1 text-right">{format(row.count)}</td>
            </tr>
          ))}
        </tbody>
      </TableView>
    </figure>
  )
}
