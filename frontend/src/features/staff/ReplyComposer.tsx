import { useEffect, useRef, useState, type FormEvent } from 'react'

import { Pictogram } from '../pictograms/Pictogram'
import type { StaffReply } from '../replies/replyApi'
import { RequestApiError } from '../requests/requestApi'
import type { Recording, StartRecording } from './recorder'

export interface ReplyActions {
  startRecording: StartRecording
  sendSpeech: (requestId: string, audio: Blob) => Promise<StaffReply>
  sendText: (requestId: string, text: string) => Promise<StaffReply>
}

type Props = {
  requestId: string
  summary: string
  actions: ReplyActions
}

type Phase = 'idle' | 'starting' | 'recording' | 'sending'

export const MAX_RECORD_MS = 30_000 // the server refuses longer audio (D13)
const MAX_TEXT = 500

const MESSAGES = {
  micDenied: 'Mikrofona erişilemedi. Yazarak yanıt verebilirsiniz.',
  recording: 'Kayıt sürüyor… (en fazla 30 saniye)',
  sending: 'Gönderiliyor…',
  unexpected: 'Beklenmeyen bir hata oluştu.',
}

function errorText(error: unknown): string {
  return error instanceof RequestApiError ? error.message : MESSAGES.unexpected
}

/** Staff answer the citizen by voice (offline STT) or by typing; both are simplified (FR-009). */
export function ReplyComposer({ requestId, summary, actions }: Props) {
  const [phase, setPhase] = useState<Phase>('idle')
  const [text, setText] = useState('')
  const [lastReply, setLastReply] = useState<StaffReply | null>(null)
  const [error, setError] = useState<string | null>(null)
  const recording = useRef<Recording | null>(null)
  const timer = useRef<number | undefined>(undefined)

  // Leaving the request mid-recording must still release the microphone.
  useEffect(
    () => () => {
      window.clearTimeout(timer.current)
      void recording.current?.stop()
    },
    [],
  )

  const send = async (reply: () => Promise<StaffReply>) => {
    setPhase('sending')
    try {
      setLastReply(await reply())
      setError(null)
      return true
    } catch (caught: unknown) {
      setError(errorText(caught))
      return false
    } finally {
      setPhase('idle')
    }
  }

  const finishRecording = async () => {
    const current = recording.current
    if (current === null) {
      return
    }
    recording.current = null
    window.clearTimeout(timer.current)
    await send(async () => actions.sendSpeech(requestId, await current.stop()))
  }

  const handleMic = async () => {
    if (phase === 'recording') {
      await finishRecording()
      return
    }
    setPhase('starting')
    try {
      recording.current = await actions.startRecording()
      timer.current = window.setTimeout(() => void finishRecording(), MAX_RECORD_MS)
      setError(null)
      setPhase('recording')
    } catch {
      setError(MESSAGES.micDenied)
      setPhase('idle')
    }
  }

  const handleTyped = async (event: FormEvent) => {
    event.preventDefault()
    const message = text.trim()
    if (message && (await send(() => actions.sendText(requestId, message)))) {
      setText('')
    }
  }

  const isRecording = phase === 'recording'
  const isBusy = phase === 'starting' || phase === 'sending'

  return (
    <section aria-labelledby="reply-composer-heading" className="space-y-5 rounded-xl border-2 border-ink/15 bg-white p-6">
      <header className="space-y-1">
        <h3 id="reply-composer-heading" className="text-sm font-bold uppercase tracking-widest text-confident">
          Vatandaşa yanıt
        </h3>
        <p className="text-ink/70">Talep: {summary}</p>
      </header>
      <div className="flex flex-wrap items-center gap-4">
        <button
          type="button"
          aria-pressed={isRecording}
          disabled={isBusy}
          onClick={() => void handleMic()}
          className={`min-h-14 rounded-lg px-8 text-lg font-black text-paper disabled:opacity-40 ${
            isRecording ? 'bg-rejected' : 'bg-confident hover:bg-ink'
          }`}
        >
          {isRecording ? 'Bitir ve gönder' : 'Konuş'}
        </button>
        {isRecording && <p className="font-semibold text-rejected">{MESSAGES.recording}</p>}
        {phase === 'sending' && <p className="font-semibold">{MESSAGES.sending}</p>}
      </div>
      <form onSubmit={(event) => void handleTyped(event)} className="flex flex-wrap items-end gap-3">
        <div className="min-w-64 flex-1 space-y-1">
          <label htmlFor="typed-reply" className="text-sm font-bold uppercase tracking-wide text-ink/70">
            Yazarak yanıtla
          </label>
          <input
            id="typed-reply"
            value={text}
            maxLength={MAX_TEXT}
            onChange={(event) => setText(event.target.value)}
            className="w-full rounded-md border-2 border-ink/30 bg-white px-3 py-2 text-lg focus:border-signal"
          />
        </div>
        <button
          type="submit"
          disabled={!text.trim() || isBusy || isRecording}
          className="min-h-12 rounded-lg border-2 border-ink px-6 font-bold hover:bg-ink hover:text-paper disabled:opacity-40"
        >
          Gönder
        </button>
      </form>
      {error && (
        <p role="alert" className="rounded-md bg-rejected px-4 py-2 font-semibold text-paper">
          {error}
        </p>
      )}
      {lastReply && (
        <div className="space-y-3 rounded-lg border-l-8 border-confident bg-paper p-4">
          <p className="text-sm font-bold uppercase tracking-wide text-ink/70">Vatandaşın ekranında:</p>
          {lastReply.simplified_by === 'llm' && (
            <p className="text-sm text-ink/70">Yerel dil modeliyle sadeleştirildi; sayılar ve konular denetlendi.</p>
          )}
          <div className="flex flex-wrap gap-2">
            {lastReply.pictograms.map((name) => (
              <Pictogram key={name} name={name} className="size-10" />
            ))}
          </div>
          {lastReply.sentences.map((sentence) => (
            <p key={sentence} className="text-xl font-bold">
              {sentence}
            </p>
          ))}
        </div>
      )}
    </section>
  )
}
