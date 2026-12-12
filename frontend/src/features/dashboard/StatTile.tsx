import type { ReactNode } from 'react'

interface Props {
  label: string
  value: string
  detail?: ReactNode
}

/** A headline number: label, value, and the interval or note that qualifies it. */
export function StatTile({ label, value, detail }: Props) {
  return (
    <div className="rounded-lg border border-ink/10 bg-white p-4">
      <p className="text-sm text-ink/70">{label}</p>
      <p className="mt-1 text-3xl font-black">{value}</p>
      {detail && <p className="mt-1 text-xs text-ink/60">{detail}</p>}
    </div>
  )
}

export function Panel({ title, note, children }: { title: string; note?: string; children: ReactNode }) {
  return (
    <section aria-label={title} className="space-y-4 rounded-xl border border-ink/10 bg-white p-6">
      <header>
        <h3 className="text-lg font-bold">{title}</h3>
        {note && <p className="text-sm text-ink/70">{note}</p>}
      </header>
      {children}
    </section>
  )
}
