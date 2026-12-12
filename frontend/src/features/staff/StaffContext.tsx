import type { CategoryInfo, RagHit } from '../requests/requestApi'

type Props = {
  hits: RagHit[]
  rules: CategoryInfo | undefined
}

/** What grounds the request: retrieved İBB procedures (RAG) and the office's core rules (CAG). */
export function StaffContext({ hits, rules }: Props) {
  return (
    <div className="grid gap-6 xl:grid-cols-2">
      <section aria-labelledby="rag-heading" className="space-y-4">
        <h3 id="rag-heading" className="text-sm font-bold uppercase tracking-widest text-signal">
          İlgili prosedürler
        </h3>
        {hits.length === 0 && <p className="text-ink/70">Bu talep için prosedür bulunamadı.</p>}
        <ol className="space-y-3">
          {hits.map((hit) => (
            <li key={hit.parent_id} className="rounded-lg border-2 border-ink/15 bg-white p-4">
              <p className="font-bold">{hit.title}</p>
              <p className="text-sm text-ink/70">
                {hit.department} · SLA {hit.sla}
              </p>
              <p className="mt-2 leading-relaxed">{hit.text}</p>
            </li>
          ))}
        </ol>
      </section>
      <section aria-labelledby="cag-heading" className="space-y-4">
        <h3 id="cag-heading" className="text-sm font-bold uppercase tracking-widest text-ambiguous">
          Temel kurallar
        </h3>
        {rules && (
          <div className="space-y-3 rounded-lg border-l-8 border-ambiguous bg-white p-4">
            <ul className="list-disc space-y-2 pl-5">
              {rules.notes.map((note) => (
                <li key={note}>{note}</li>
              ))}
            </ul>
            {rules.mandatory_fields.length > 0 && (
              <p className="font-semibold">Gerekli bilgi: {rules.mandatory_fields.join(', ')}</p>
            )}
          </div>
        )}
      </section>
    </div>
  )
}
