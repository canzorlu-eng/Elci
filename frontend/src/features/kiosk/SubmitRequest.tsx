import { useState } from 'react'

import type { Draft, ServiceRequest } from '../requests/requestApi'
import { RequestApiError } from '../requests/requestApi'
import { ConfirmPanel } from './ConfirmPanel'

export interface RequestActions {
  createDraft: (sessionId: string, glosses: string[], intent?: string) => Promise<Draft>
  answerDraft: (requestId: string, confirmed: boolean) => Promise<ServiceRequest>
}

type Props = {
  glosses: string[]
  sessionId: string
  actions: RequestActions
  onSent: (requestId: string) => void
}

type Step =
  | { kind: 'idle'; notice?: { text: string; isError: boolean } }
  | { kind: 'drafting' }
  | { kind: 'confirming'; draft: Draft; isAnswering: boolean }

const MESSAGES = {
  drafting: 'Talebiniz hazırlanıyor…',
  sent: 'Talebiniz görevliye iletildi. Lütfen bekleyin.',
  correct: 'Düzeltmek için Son işareti silip yeniden işaret yapın, sonra tekrar gönderin.',
  unexpected: 'Beklenmeyen bir hata oluştu.',
}

function errorText(error: unknown): string {
  return error instanceof RequestApiError ? error.message : MESSAGES.unexpected
}

/** Collected signs → a draft → the citizen's yes or no (Roadmap Step 3.9). */
export function SubmitRequest({ glosses, sessionId, actions, onSent }: Props) {
  const [step, setStep] = useState<Step>({ kind: 'idle' })

  const handleSend = async () => {
    setStep({ kind: 'drafting' })
    try {
      const draft = await actions.createDraft(sessionId, glosses)
      setStep({ kind: 'confirming', draft, isAnswering: false })
    } catch (error: unknown) {
      setStep({ kind: 'idle', notice: { text: errorText(error), isError: true } })
    }
  }

  const handleAnswer = async (draft: Draft, confirmed: boolean) => {
    setStep({ kind: 'confirming', draft, isAnswering: true })
    try {
      await actions.answerDraft(draft.request_id, confirmed)
      if (confirmed) {
        onSent(draft.request_id)
      }
      const text = confirmed ? MESSAGES.sent : MESSAGES.correct
      setStep({ kind: 'idle', notice: { text, isError: false } })
    } catch (error: unknown) {
      // The unanswered draft stays a DRAFT, which staff can never approve; sending again
      // creates a fresh one.
      setStep({ kind: 'idle', notice: { text: errorText(error), isError: true } })
    }
  }

  if (step.kind === 'confirming') {
    const { question_tr, pictograms } = step.draft.citizen_confirmation
    return (
      <ConfirmPanel
        question={question_tr}
        pictograms={pictograms}
        isBusy={step.isAnswering}
        onAnswer={(confirmed) => void handleAnswer(step.draft, confirmed)}
      />
    )
  }

  const notice = step.kind === 'idle' ? step.notice : undefined
  return (
    <div className="space-y-4">
      <button
        type="button"
        onClick={() => void handleSend()}
        disabled={glosses.length === 0 || step.kind === 'drafting'}
        className="min-h-20 rounded-xl bg-ink px-10 text-kiosk-md font-black text-paper hover:bg-signal disabled:opacity-40"
      >
        Talebi Gönder
      </button>
      {step.kind === 'drafting' && <p className="text-kiosk-sm">{MESSAGES.drafting}</p>}
      {notice && (
        <p
          role={notice.isError ? 'alert' : 'status'}
          className={`text-kiosk-sm font-semibold ${notice.isError ? 'text-rejected' : 'text-confident'}`}
        >
          {notice.text}
        </p>
      )}
    </div>
  )
}
