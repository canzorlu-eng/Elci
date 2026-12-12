import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { ArrowRight, Check, Inbox, Mic, Square } from 'lucide-react'

import { Pictogram } from '../pictograms/Pictogram'
import type { StaffReply } from '../replies/replyApi'
import type { RequestStatus, ServiceRequest, StaffEdits } from '../requests/requestApi'
import { RequestApiError } from '../requests/requestApi'
import type { ReplyActions } from '../staff/ReplyComposer'
import type { Recording } from '../staff/recorder'
import { URGENCY_LABELS } from '../staff/urgency'

export interface SahneStaffApi {
  listRequests: (status: RequestStatus, signal?: AbortSignal) => Promise<ServiceRequest[]>
  approveRequest: (requestId: string, edits: StaffEdits) => Promise<ServiceRequest>
}

type Props = {
  api: SahneStaffApi
  replies: ReplyActions
  pollMs: number
}

const MAX_RECORD_MS = 30_000 // the server refuses longer audio (D13)
const LABEL = 'text-[0.8em] font-bold uppercase tracking-[0.14em] text-gri-yazi'

function errorText(error: unknown): string {
  return error instanceof RequestApiError ? error.message : 'Beklenmeyen bir hata oluştu.'
}

function time(iso: string): string {
  return new Date(iso).toLocaleTimeString('tr-TR', { hour: '2-digit', minute: '2-digit' })
}

/**
 * Staff side of the stage, compact: the newest citizen-confirmed request drops in, staff save
 * it, then answer by voice or text. Full editing stays on /staff.
 */
export function SahneStaff({ api, replies, pollMs }: Props) {
  const [queue, setQueue] = useState<ServiceRequest[]>([])
  const [saved, setSaved] = useState<ServiceRequest | null>(null)
  const [isSaving, setIsSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const refresh = useCallback(
    async (signal?: AbortSignal) => {
      try {
        setQueue(await api.listRequests('CITIZEN_CONFIRMED', signal))
      } catch (caught: unknown) {
        if (!signal?.aborted) {
          setError(errorText(caught))
        }
      }
    },
    [api],
  )

  useEffect(() => {
    const controller = new AbortController()
    // Polling the server is what this effect is for; refresh only sets state after awaiting it.
    // oxlint-disable-next-line react/set-state-in-effect
    void refresh(controller.signal)
    const timer = window.setInterval(() => void refresh(controller.signal), pollMs)
    return () => {
      controller.abort()
      window.clearInterval(timer)
    }
  }, [pollMs, refresh])

  // Newest first: the request the citizen at the desk just confirmed.
  const incoming = queue.reduce<ServiceRequest | null>(
    (newest, request) => (newest === null || request.created_at > newest.created_at ? request : newest),
    null,
  )
  const shown = incoming ?? saved

  const approve = async (request: ServiceRequest) => {
    setIsSaving(true)
    try {
      setSaved(await api.approveRequest(request.id, {}))
      setError(null)
      await refresh()
    } catch (caught: unknown) {
      setError(errorText(caught))
    } finally {
      setIsSaving(false)
    }
  }

  return (
    <section aria-label="Görevli ekranı" className="flex min-h-0 w-[25em] shrink-0 flex-col gap-[0.9em] overflow-x-hidden overflow-y-auto rounded-[1.4em] bg-white p-[1.4em] text-murekkep">
      <div className="flex items-center justify-between">
        <p className="flex items-center gap-[0.5em] text-[0.875em] font-bold tracking-[0.14em] text-gorevli uppercase">
          <span className="size-[0.7em] rounded-full bg-gorevli" />
          Görevli ekranı
        </p>
        {queue.length > 1 && <span className="text-[0.875em] text-gri-yazi">{queue.length} talep bekliyor</span>}
      </div>

      {error && (
        <p role="alert" className="rounded-[0.6em] bg-gorevli px-[0.9em] py-[0.6em] font-bold text-white">
          {error}
        </p>
      )}

      {shown === null ? (
        <div className="flex flex-1 flex-col items-center justify-center gap-[0.6em] rounded-[1.1em] border-2 border-dashed border-cizgi p-[1.5em] text-center">
          <Inbox aria-hidden="true" className="size-[2.8em] text-gri-yazi/60" />
          <p className="text-[1.35em] font-bold">Onay bekleyen talep yok</p>
          <p className="text-[1.05em] leading-snug text-gri-yazi">Vatandaş “Evet, doğru” dediğinde talep buraya düşer.</p>
        </div>
      ) : (
        <RequestCard
          key={`card-${shown.id}`} // siblings: the composer may target the same request
          request={shown}
          isNew={shown === incoming}
          isSaving={isSaving}
          onApprove={() => void approve(shown)}
        />
      )}

      {shown !== null && shown === saved && <Composer key={`reply-${saved.id}`} requestId={saved.id} actions={replies} />}

      <p className="mt-auto border-t border-cizgi pt-[0.8em] text-[0.85em] leading-snug text-gri-yazi">
        Vatandaş onaylamadan talep görevliye gelmez. Görevli onaylamadan kaydedilmez.
      </p>
    </section>
  )
}

function RequestCard({
  request,
  isNew,
  isSaving,
  onApprove,
}: {
  request: ServiceRequest
  isNew: boolean
  isSaving: boolean
  onApprove: () => void
}) {
  const procedure = request.rag_references?.[0]
  return (
    <article aria-labelledby={`req-${request.id}`} className="elci-drop flex flex-col gap-[0.75em] rounded-[1.1em] border-2 border-murekkep p-[1.1em]">
      <div className="flex items-center justify-between gap-[0.5em]">
        <span className={`rounded-full px-[0.8em] py-[0.2em] text-[0.85em] font-bold text-white ${isNew ? 'bg-gorevli' : 'bg-gece-2'}`}>
          {isNew ? 'YENİ TALEP' : 'KAYDEDİLDİ'}
        </span>
        <span className="text-[0.9em] text-gri-yazi tabular-nums">{time(request.created_at)} · vatandaş onayladı</span>
      </div>
      <h2 id={`req-${request.id}`} className="text-[1.6em] leading-tight font-bold">{request.turkish_summary}</h2>
      <dl className="grid grid-cols-[5.5em_1fr] gap-y-[0.35em] text-[1.05em]">
        <dt className="text-gri-yazi">Birim</dt>
        <dd className="font-bold">{request.department}</dd>
        <dt className="text-gri-yazi">Aciliyet</dt>
        <dd>{URGENCY_LABELS[request.urgency]}</dd>
      </dl>
      <div className="flex flex-col gap-[0.4em]">
        <p className={LABEL}>İşaretler</p>
        <div className="flex flex-wrap gap-[0.4em]">
          {request.source_glosses.map((gloss, i) => (
            // A sign may repeat within one request.
            <span key={`${i}-${gloss}`} className="rounded-[0.5em] bg-kagit px-[0.6em] py-[0.25em] font-mono text-[0.9em]">
              {gloss}
            </span>
          ))}
        </div>
      </div>
      {procedure && (
        <div className="flex flex-col gap-[0.3em] rounded-[0.8em] bg-kagit p-[0.8em]">
          <p className={LABEL}>İlgili prosedür</p>
          <p className="text-[1em] leading-snug font-bold">{procedure.title}</p>
          <p className="text-[0.9em] text-gri-yazi">{procedure.department} · SLA {procedure.sla}</p>
        </div>
      )}
      {isNew && (
        <button
          type="button"
          disabled={isSaving}
          onClick={onApprove}
          className="flex h-[2.9em] items-center justify-center gap-[0.4em] rounded-[0.8em] bg-gorevli text-[1.3em] font-bold text-white hover:brightness-110 disabled:opacity-50"
        >
          <Check aria-hidden="true" className="size-[1.1em]" />
          {isSaving ? 'Kaydediliyor…' : 'Onayla ve kaydet'}
        </button>
      )}
    </article>
  )
}

type Phase = 'idle' | 'starting' | 'recording' | 'sending'

/** Voice (offline STT) or typed answer; the server simplifies both for the citizen (FR-009). */
function Composer({ requestId, actions }: { requestId: string; actions: ReplyActions }) {
  const [phase, setPhase] = useState<Phase>('idle')
  const [text, setText] = useState('')
  const [lastReply, setLastReply] = useState<StaffReply | null>(null)
  const [error, setError] = useState<string | null>(null)
  const recording = useRef<Recording | null>(null)
  const timer = useRef<number | undefined>(undefined)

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
      setError('Mikrofona erişilemedi. Yazarak yanıt verebilirsiniz.')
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
    <section aria-labelledby="sahne-reply" className="elci-in flex flex-col gap-[0.6em]">
      <h3 id="sahne-reply" className={LABEL}>Vatandaşa yanıt · sade Türkçe + piktogram</h3>
      <form onSubmit={(event) => void handleTyped(event)} className="flex flex-col gap-[0.6em]">
        <label htmlFor="sahne-reply-text" className="sr-only">Yanıtınız</label>
        <textarea
          id="sahne-reply-text"
          rows={2}
          value={text}
          maxLength={500}
          placeholder={isRecording ? 'Dinliyorum…' : 'Yazın ya da mikrofona konuşun'}
          onChange={(event) => setText(event.target.value)}
          className="resize-none rounded-[0.8em] border-2 border-cizgi bg-kagit px-[0.8em] py-[0.6em] text-[1.1em] leading-snug focus:border-gorevli focus:outline-none"
        />
        <div className="flex gap-[0.6em]">
          <button
            type="button"
            aria-pressed={isRecording}
            aria-label={isRecording ? 'Kaydı bitir ve gönder' : 'Sesle yanıtla'}
            disabled={isBusy}
            onClick={() => void handleMic()}
            className={`flex size-[3.6em] shrink-0 items-center justify-center rounded-[0.8em] border-2 disabled:opacity-50 ${
              isRecording ? 'border-gorevli bg-gorevli text-white' : 'border-murekkep bg-white'
            }`}
          >
            {isRecording ? <Square aria-hidden="true" className="elci-pulse size-[1.4em]" /> : <Mic aria-hidden="true" className="size-[1.5em]" />}
          </button>
          <button
            type="submit"
            disabled={!text.trim() || isBusy || isRecording}
            className="flex h-[2.8em] flex-1 items-center justify-center gap-[0.4em] rounded-[0.8em] bg-gorevli text-[1.25em] font-bold text-white hover:brightness-110 disabled:opacity-40"
          >
            {phase === 'sending' ? 'Gönderiliyor…' : 'Vatandaşa gönder'}
            <ArrowRight aria-hidden="true" className="size-[1.1em]" />
          </button>
        </div>
      </form>
      {error && (
        <p role="alert" className="rounded-[0.6em] bg-gorevli px-[0.9em] py-[0.5em] font-bold text-white">
          {error}
        </p>
      )}
      {lastReply && (
        <div role="status" className="flex flex-col gap-[0.4em] rounded-[0.8em] bg-kagit p-[0.8em]">
          <p className="flex items-center gap-[0.4em] text-[1em] font-bold text-gece-2">
            <Check aria-hidden="true" className="size-[1.2em]" />
            Vatandaşın ekranında
            {lastReply.simplified_by === 'llm' && <span className="font-normal text-gri-yazi">· yerel modelle sadeleşti</span>}
          </p>
          {lastReply.pictograms.length > 0 && (
            <div className="flex flex-wrap gap-[0.3em]">
              {lastReply.pictograms.map((name) => (
                <Pictogram key={name} name={name} className="size-[1.6em]" />
              ))}
            </div>
          )}
          {lastReply.sentences.map((sentence) => (
            <p key={sentence} className="text-[1.05em] font-bold">{sentence}</p>
          ))}
        </div>
      )}
    </section>
  )
}
