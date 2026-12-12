import { useCallback, useEffect, useState } from 'react'
import { Inbox } from 'lucide-react'

import type { CategoryInfo, RequestStatus, ServiceRequest, StaffEdits } from '../requests/requestApi'
import { RequestApiError } from '../requests/requestApi'
import { ReplyComposer, type ReplyActions } from './ReplyComposer'
import { StaffReview } from './StaffReview'
import { URGENCY_LABELS } from './urgency'

export interface StaffApi {
  listRequests: (status: RequestStatus, signal?: AbortSignal) => Promise<ServiceRequest[]>
  approveRequest: (requestId: string, edits: StaffEdits) => Promise<ServiceRequest>
  listCategories: (signal?: AbortSignal) => Promise<CategoryInfo[]>
}

type Props = {
  api: StaffApi
  replies: ReplyActions
  pollMs: number
}

type Notice = { text: string; isError: boolean }

const RECENT = 5
const URGENCY_COLORS: Record<ServiceRequest['urgency'], string> = {
  low: 'bg-ink/10 text-ink',
  medium: 'bg-signal/15 text-signal',
  high: 'bg-ambiguous/15 text-ambiguous',
  critical: 'bg-rejected text-paper',
}

function errorText(error: unknown): string {
  return error instanceof RequestApiError ? error.message : 'Beklenmeyen bir hata oluştu.'
}

function time(iso: string): string {
  return new Date(iso).toLocaleTimeString('tr-TR', { hour: '2-digit', minute: '2-digit' })
}

function RequestRow({ request }: { request: ServiceRequest }) {
  return (
    <>
      <span className="flex items-center justify-between gap-3 text-sm">
        <span className="font-mono text-ink/60">{time(request.created_at)}</span>
        <span className={`rounded px-2 py-0.5 font-bold ${URGENCY_COLORS[request.urgency]}`}>
          {URGENCY_LABELS[request.urgency]}
        </span>
      </span>
      <span className="block font-bold leading-snug">{request.turkish_summary}</span>
      <span className="block text-sm text-ink/70">{request.department}</span>
    </>
  )
}

/** Staff desk: citizen-confirmed requests in, reviewed and saved requests out (FR-008). */
export function StaffDesk({ api, replies, pollMs }: Props) {
  const [queue, setQueue] = useState<ServiceRequest[]>([])
  const [saved, setSaved] = useState<ServiceRequest[]>([])
  const [categories, setCategories] = useState<CategoryInfo[]>([])
  const [selectedId, setSelectedId] = useState<string | null>(null)
  // Whom staff are answering: the request they opened or, after saving, the one just saved.
  const [replyId, setReplyId] = useState<string | null>(null)
  const [isSaving, setIsSaving] = useState(false)
  const [notice, setNotice] = useState<Notice | null>(null)

  const refresh = useCallback(
    async (signal?: AbortSignal) => {
      try {
        const [waiting, approved] = await Promise.all([
          api.listRequests('CITIZEN_CONFIRMED', signal),
          api.listRequests('APPROVED', signal),
        ])
        setQueue(waiting)
        setSaved(approved.slice(0, RECENT))
      } catch (error: unknown) {
        if (!signal?.aborted) {
          setNotice({ text: errorText(error), isError: true })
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
    api.listCategories(controller.signal).then(setCategories, (error: unknown) => {
      if (!controller.signal.aborted) {
        setNotice({ text: errorText(error), isError: true })
      }
    })
    const timer = window.setInterval(() => void refresh(controller.signal), pollMs)
    return () => {
      controller.abort()
      window.clearInterval(timer)
    }
  }, [api, pollMs, refresh])

  const selected = queue.find((request) => request.id === selectedId) ?? queue[0]
  const replyTarget = [...queue, ...saved].find((request) => request.id === replyId) ?? selected

  const handleSelect = (requestId: string) => {
    setSelectedId(requestId)
    setReplyId(requestId)
  }

  const handleApprove = async (request: ServiceRequest, edits: StaffEdits) => {
    setIsSaving(true)
    try {
      await api.approveRequest(request.id, edits)
      setNotice({ text: `Kaydedildi: ${request.turkish_summary}`, isError: false })
      setSelectedId(null)
      setReplyId(request.id)
      await refresh()
    } catch (error: unknown) {
      setNotice({ text: errorText(error), isError: true })
    } finally {
      setIsSaving(false)
    }
  }

  return (
    <div className="grid gap-8 px-8 py-8 lg:grid-cols-[22rem_minmax(0,1fr)]">
      <aside className="space-y-8">
        <section className="space-y-3">
          <h2 className="text-sm font-bold uppercase tracking-widest">Onay bekleyen</h2>
          {queue.length === 0 && <p className="text-ink/70">Onay bekleyen talep yok.</p>}
          <ul aria-label="Onay bekleyen talepler" className="space-y-2">
            {queue.map((request) => (
              <li key={request.id}>
                <button
                  type="button"
                  aria-current={request.id === selected?.id}
                  onClick={() => handleSelect(request.id)}
                  className="w-full space-y-1 rounded-lg border-2 border-ink/15 bg-white p-3 text-left hover:border-signal aria-[current=true]:border-signal aria-[current=true]:shadow-[6px_6px_0_var(--color-signal)]"
                >
                  <RequestRow request={request} />
                </button>
              </li>
            ))}
          </ul>
        </section>
        <section className="space-y-3">
          <h2 className="text-sm font-bold uppercase tracking-widest">Son kaydedilenler</h2>
          <ul aria-label="Kaydedilen talepler" className="space-y-2">
            {saved.map((request) => (
              <li key={request.id}>
                <button
                  type="button"
                  aria-current={request.id === replyTarget?.id}
                  onClick={() => setReplyId(request.id)}
                  className="w-full space-y-1 rounded-lg border-l-8 border-confident bg-white p-3 text-left hover:bg-confident/10 aria-[current=true]:shadow-[6px_6px_0_var(--color-confident)]"
                >
                  <RequestRow request={request} />
                </button>
              </li>
            ))}
          </ul>
        </section>
      </aside>
      <div className="space-y-6">
        {notice && (
          <p
            role={notice.isError ? 'alert' : 'status'}
            className={`rounded-lg px-4 py-3 font-semibold ${notice.isError ? 'bg-rejected text-paper' : 'bg-confident text-paper'}`}
          >
            {notice.text}
          </p>
        )}
        {selected && (
          <StaffReview
            key={`review-${selected.id}`} // siblings: the composer may target the same request
            request={selected}
            categories={categories}
            isSaving={isSaving}
            onApprove={(edits) => void handleApprove(selected, edits)}
          />
        )}
        {!replyTarget && (
          <div className="flex min-h-80 flex-col items-center justify-center gap-3 rounded-xl border-2 border-dashed border-ink/20 p-8 text-center">
            <Inbox aria-hidden="true" className="size-12 text-ink/40" />
            <p className="text-2xl font-bold">Yeni talep bekleniyor</p>
            <p className="max-w-md text-lg text-ink/70">
              Vatandaş “Evet, doğru” dediğinde talep burada açılır. Kaydedilmiş bir talebe yanıt vermek için soldan seçin.
            </p>
          </div>
        )}
        {replyTarget && (
          <ReplyComposer
            key={`reply-${replyTarget.id}`}
            requestId={replyTarget.id}
            summary={replyTarget.turkish_summary}
            actions={replies}
          />
        )}
      </div>
    </div>
  )
}
