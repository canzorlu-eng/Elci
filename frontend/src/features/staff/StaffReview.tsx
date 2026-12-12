import { useState, type ReactNode } from 'react'

import type { CategoryInfo, ServiceRequest, StaffEdits, Urgency } from '../requests/requestApi'
import { StaffContext } from './StaffContext'
import { URGENCY_LABELS } from './urgency'

type Props = {
  request: ServiceRequest
  categories: CategoryInfo[]
  isSaving: boolean
  onApprove: (edits: StaffEdits) => void
}

const FIELD = 'w-full rounded-md border-2 border-ink/30 bg-white px-3 py-2 text-lg focus:border-signal'

function Field({ id, label, children }: { id: string; label: string; children: ReactNode }) {
  return (
    <div className="space-y-1">
      <label htmlFor={id} className="text-sm font-bold uppercase tracking-wide text-ink/70">
        {label}
      </label>
      {children}
    </div>
  )
}

/** Only what staff actually changed; the backend keeps the suggestion for the rest. */
function changes(request: ServiceRequest, form: Required<StaffEdits>): StaffEdits {
  const location = form.location.trim()
  return {
    ...(form.category !== request.category && { category: form.category }),
    ...(form.department.trim() !== request.department && { department: form.department.trim() }),
    ...(form.urgency !== request.urgency && { urgency: form.urgency }),
    ...(location && location !== request.location && { location }),
  }
}

/** Staff review of one citizen-confirmed request: correct it, then save it (FR-008). */
export function StaffReview({ request, categories, isSaving, onApprove }: Props) {
  const [form, setForm] = useState<Required<StaffEdits>>({
    category: request.category,
    department: request.department,
    urgency: request.urgency,
    location: request.location ?? '',
  })
  const rules = categories.find((item) => item.category === form.category)

  const handleCategory = (category: string) => {
    const department = categories.find((item) => item.category === category)?.department
    setForm((current) => ({ ...current, category, department: department ?? current.department }))
  }

  return (
    <article aria-labelledby="review-heading" className="space-y-8">
      <header className="space-y-2">
        <p className="font-mono text-sm tracking-wider text-ink/60">{request.source_glosses.join(' · ')}</p>
        <h2 id="review-heading" className="text-3xl font-black leading-tight">
          {request.turkish_summary}
        </h2>
      </header>
      <div className="grid gap-4 md:grid-cols-2">
        <Field id="category" label="Kategori">
          <select id="category" className={FIELD} value={form.category} onChange={(e) => handleCategory(e.target.value)}>
            {categories.map((item) => (
              <option key={item.category} value={item.category}>
                {item.category} — {item.department}
              </option>
            ))}
          </select>
        </Field>
        <Field id="department" label="Birim">
          <input
            id="department"
            className={FIELD}
            value={form.department}
            onChange={(e) => setForm((current) => ({ ...current, department: e.target.value }))}
          />
        </Field>
        <Field id="urgency" label="Aciliyet">
          <select
            id="urgency"
            className={FIELD}
            value={form.urgency}
            onChange={(e) => setForm((current) => ({ ...current, urgency: e.target.value as Urgency }))}
          >
            {Object.entries(URGENCY_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </Field>
        <Field id="location" label="Konum">
          <input
            id="location"
            className={FIELD}
            value={form.location}
            maxLength={200}
            onChange={(e) => setForm((current) => ({ ...current, location: e.target.value }))}
          />
        </Field>
      </div>
      <StaffContext hits={request.rag_references ?? []} rules={rules} />
      <footer className="flex flex-wrap items-center gap-4 border-t-2 border-ink/15 pt-6">
        <button
          type="button"
          disabled={!request.citizen_confirmed || isSaving}
          onClick={() => onApprove(changes(request, form))}
          className="min-h-14 rounded-lg bg-signal px-8 text-lg font-black text-paper hover:bg-ink disabled:opacity-40"
        >
          Talebi Kaydet
        </button>
        {!request.citizen_confirmed && <p className="font-semibold text-ambiguous">Vatandaş onayı bekleniyor.</p>}
      </footer>
    </article>
  )
}
