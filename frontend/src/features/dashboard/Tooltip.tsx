import type { ReactNode } from 'react'

import type { TipState } from './useTip'

export function Tooltip({ tip }: { tip: TipState | null }) {
  if (!tip) return null
  return (
    <div
      role="tooltip"
      className="pointer-events-none absolute z-10 -translate-x-1/2 -translate-y-full whitespace-nowrap rounded-md border border-ink/10 bg-white px-3 py-2 text-sm shadow-lg"
      style={{ left: tip.x, top: tip.y - 8 }}
    >
      {tip.content}
    </div>
  )
}

/** The WCAG-clean twin of every chart: the same numbers as a table, one click away. */
export function TableView({ caption, children }: { caption: string; children: ReactNode }) {
  return (
    <details className="mt-3 text-sm">
      <summary className="cursor-pointer font-semibold text-ink/70">Tablo olarak göster</summary>
      <table className="mt-2 w-full border-collapse text-left tabular-nums">
        <caption className="sr-only">{caption}</caption>
        {children}
      </table>
    </details>
  )
}
