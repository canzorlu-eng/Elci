import { Pictogram } from '../pictograms/Pictogram'
import type { Candidate, FallbackOption, RecognizeResponse } from './signApi'

type Props = {
  result: RecognizeResponse
  onSelect: (candidate: Candidate) => void
  onFallback: (option: FallbackOption) => void
}

const FALLBACK_LABELS: Record<FallbackOption, string> = {
  retry_sign: 'Tekrar dene',
  text_input: 'Yazarak anlat',
  remote_interpreter: 'Tercüman çağır',
}

function percent(confidence: number): string {
  return `%${Math.round(confidence * 100)}` // Turkish puts the percent sign first
}

/** Renders the 3-tier confidence decision (FR-004): confident, Top-3 choice, or safety net. */
export function DecisionPanel({ result, onSelect, onFallback }: Props) {
  if (result.decision === 'confident') {
    return (
      <p role="status" className="flex items-center gap-6 text-kiosk-lg font-bold text-confident">
        <Pictogram name={result.selected.icon} className="size-20" />
        Anlaşıldı: {result.selected.label_tr}
      </p>
    )
  }

  if (result.decision === 'rejected') {
    return (
      <section aria-labelledby="reject-heading" className="space-y-6">
        <h2 id="reject-heading" className="sr-only">
          İşaret anlaşılamadı
        </h2>
        <p role="alert" className="text-kiosk-md font-semibold text-rejected">
          {result.message_tr}
        </p>
        <div className="flex flex-wrap gap-4">
          {result.fallback_options.map((option) => (
            <button
              key={option}
              type="button"
              onClick={() => onFallback(option)}
              className="min-h-20 rounded-lg border-4 border-ink px-8 text-kiosk-sm font-bold hover:bg-ink hover:text-paper"
            >
              {FALLBACK_LABELS[option]}
            </button>
          ))}
        </div>
      </section>
    )
  }

  return (
    <section aria-labelledby="choose-heading" className="space-y-6">
      <h2 id="choose-heading" className="text-kiosk-md font-bold text-ambiguous">
        Hangisini demek istediniz?
      </h2>
      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        {result.candidates.map((candidate) => (
          <button
            key={candidate.gloss}
            type="button"
            onClick={() => onSelect(candidate)}
            className="flex min-h-40 flex-col items-start justify-between rounded-xl border-4 border-ink bg-paper p-6 text-left hover:bg-ink hover:text-paper"
          >
            <Pictogram name={candidate.icon} />
            <span className="text-kiosk-lg font-black">{candidate.label_tr}</span>{' '}
            <span className="text-kiosk-sm tabular-nums">{percent(candidate.confidence)}</span>
          </button>
        ))}
      </div>
    </section>
  )
}
