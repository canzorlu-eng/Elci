import { CircleCheck, CircleHelp, CircleX, type LucideIcon } from 'lucide-react'

import { STATUS } from './chartTokens'
import type { Tiers } from './dashboardApi'
import { count, pct } from './format'
import { TableView, Tooltip } from './Tooltip'
import { useTip } from './useTip'

const TIERS: { key: keyof Tiers; label: string; Icon: LucideIcon }[] = [
  { key: 'confident', label: 'Emin', Icon: CircleCheck },
  { key: 'ambiguous', label: 'İlk 3 soruldu', Icon: CircleHelp },
  { key: 'rejected', label: 'Reddedildi', Icon: CircleX },
]
const MIN_LABEL_SHARE = 0.08 // narrower blocks print no number; hover and the table carry it

/** One whole split into three decisions: a tall segmented bar with a legend and table twin. */
export function TierBar({ tiers, caption }: { tiers: Tiers; caption: string }) {
  const { tip, show, hide } = useTip()
  const total = tiers.confident + tiers.ambiguous + tiers.rejected
  if (total === 0) {
    return <p className="text-ink/70">Henüz işaret okunmadı.</p>
  }
  const parts = TIERS.map((tier) => ({ ...tier, value: tiers[tier.key], share: tiers[tier.key] / total }))
  return (
    <div className="relative">
      <div className="flex h-7 gap-0.5" role="img" aria-label={`${caption}: ${parts.map((p) => `${p.label} ${count(p.value)}`).join(', ')}`}>
        {parts
          .filter((part) => part.value > 0)
          .map((part) => (
            <div
              key={part.key}
              tabIndex={0}
              aria-label={`${part.label}: ${count(part.value)} (${pct(part.share)})`}
              className="flex items-center rounded px-2 text-sm font-semibold outline-offset-2 hover:brightness-110 focus:brightness-110"
              style={{ width: `${part.share * 100}%`, background: STATUS[part.key].fill, color: STATUS[part.key].ink }}
              onPointerMove={(event) => show(tipAt(event.currentTarget, part.label, part.value, part.share))}
              onPointerLeave={hide}
              onFocus={(event) => show(tipAt(event.currentTarget, part.label, part.value, part.share))}
              onBlur={hide}
            >
              {part.share >= MIN_LABEL_SHARE && pct(part.share)}
            </div>
          ))}
      </div>
      <Tooltip tip={tip} />
      <ul className="mt-3 flex flex-wrap gap-x-6 gap-y-1 text-sm text-ink/80">
        {parts.map(({ key, label, Icon }) => (
          <li key={key} className="flex items-center gap-1.5">
            <Icon aria-hidden className="size-4" style={{ color: STATUS[key].fill }} />
            {label}
          </li>
        ))}
      </ul>
      <TableView caption={caption}>
        <tbody>
          {parts.map((part) => (
            <tr key={part.key} className="border-t border-ink/10">
              <th className="py-1 font-normal">{part.label}</th>
              <td className="py-1 text-right">{count(part.value)}</td>
              <td className="py-1 text-right">{pct(part.share)}</td>
            </tr>
          ))}
        </tbody>
      </TableView>
    </div>
  )
}

function tipAt(element: HTMLElement, label: string, value: number, share: number) {
  const box = element.getBoundingClientRect()
  const parent = element.offsetParent?.getBoundingClientRect() ?? box
  return {
    x: box.left - parent.left + box.width / 2,
    y: box.top - parent.top,
    content: (
      <>
        <strong className="block text-base">{count(value)} · {pct(share)}</strong>
        <span className="text-ink/70">{label}</span>
      </>
    ),
  }
}
