import { Pictogram } from '../pictograms/Pictogram'

type Props = {
  question: string
  pictograms: string[]
  isBusy: boolean
  onAnswer: (confirmed: boolean) => void
}

/** The citizen's explicit yes or no before anything reaches staff (CLAUDE.md rule 3, FR-008). */
export function ConfirmPanel({ question, pictograms, isBusy, onAnswer }: Props) {
  return (
    <section
      aria-labelledby="confirm-heading"
      className="space-y-8 rounded-2xl border-8 border-signal bg-white p-8 shadow-[12px_12px_0_var(--color-ink)]"
    >
      <h2 id="confirm-heading" className="text-kiosk-sm font-semibold uppercase tracking-widest text-signal">
        Talebiniz
      </h2>
      <div className="flex flex-wrap gap-4" aria-hidden="true">
        {pictograms.map((name) => (
          <span key={name} className="rounded-xl bg-paper p-4">
            <Pictogram name={name} className="size-20" />
          </span>
        ))}
      </div>
      <p className="text-kiosk-lg font-black leading-tight">{question}</p>
      <div className="grid gap-4 sm:grid-cols-2">
        <button
          type="button"
          disabled={isBusy}
          onClick={() => onAnswer(true)}
          className="min-h-24 rounded-xl bg-confident px-8 text-kiosk-md font-black text-paper hover:brightness-125 disabled:opacity-40"
        >
          EVET, Doğru
        </button>
        <button
          type="button"
          disabled={isBusy}
          onClick={() => onAnswer(false)}
          className="min-h-24 rounded-xl border-8 border-ink px-8 text-kiosk-md font-black hover:bg-ink hover:text-paper disabled:opacity-40"
        >
          HAYIR, Düzelt
        </button>
      </div>
    </section>
  )
}
