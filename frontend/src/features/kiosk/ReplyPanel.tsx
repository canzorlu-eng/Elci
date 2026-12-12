import { useEffect, useState } from 'react'

import { FingerspellPlayer } from '../fingerspelling/FingerspellPlayer'
import { Pictogram } from '../pictograms/Pictogram'
import type { StaffReply } from '../replies/replyApi'

export type ListReplies = (requestId: string, signal?: AbortSignal) => Promise<StaffReply[]>

type Props = {
  requestId: string
  listReplies: ListReplies
  pollMs: number
  onClose: () => void
}

type Feed = { replies: StaffReply[]; isReconnecting: boolean }

/** Staff's answer to the request this kiosk sent: big plain text, pictograms and TİD fingerspelling (FR-009). */
export function ReplyPanel({ requestId, listReplies, pollMs, onClose }: Props) {
  const [feed, setFeed] = useState<Feed>({ replies: [], isReconnecting: false })

  useEffect(() => {
    const controller = new AbortController()
    const poll = () =>
      listReplies(requestId, controller.signal).then(
        (replies) => setFeed({ replies, isReconnecting: false }),
        () => {
          // Keep the last reply on screen; a dropped poll is retried on the next tick.
          if (!controller.signal.aborted) {
            setFeed((current) => ({ ...current, isReconnecting: true }))
          }
        },
      )
    void poll()
    const timer = window.setInterval(() => void poll(), pollMs)
    return () => {
      controller.abort()
      window.clearInterval(timer)
    }
  }, [requestId, listReplies, pollMs])

  const latest = feed.replies.at(-1)

  return (
    <section
      aria-labelledby="reply-heading"
      className="space-y-6 rounded-2xl border-8 border-confident bg-white p-8 shadow-[12px_12px_0_var(--color-ink)]"
    >
      <div className="flex items-start justify-between gap-6">
        <h2 id="reply-heading" className="text-kiosk-sm font-semibold uppercase tracking-widest text-confident">
          Görevlinin yanıtı
        </h2>
        <button
          type="button"
          onClick={onClose}
          className="min-h-16 rounded-xl border-4 border-ink px-6 text-kiosk-sm font-black hover:bg-ink hover:text-paper"
        >
          Kapat
        </button>
      </div>
      <div aria-live="polite" className="space-y-6">
        {latest ? (
          <>
            {latest.pictograms.length > 0 && (
              <div className="flex flex-wrap gap-4">
                {latest.pictograms.map((name) => (
                  <span key={name} className="rounded-xl bg-paper p-4">
                    <Pictogram name={name} className="size-20" />
                  </span>
                ))}
              </div>
            )}
            {latest.sentences.map((sentence) => (
              <p key={sentence} className="text-kiosk-lg font-black leading-tight">
                {sentence}
              </p>
            ))}
          </>
        ) : (
          <p className="text-kiosk-md">Görevlinin yanıtı burada görünecek.</p>
        )}
      </div>
      {latest && (
        // Outside the live region: letter-by-letter changes would flood a screen reader.
        <FingerspellPlayer key={latest.reply_id} sentences={latest.sentences} />
      )}
      {feed.isReconnecting && (
        <p role="status" className="text-kiosk-sm text-ambiguous">
          Bağlantı bekleniyor…
        </p>
      )}
    </section>
  )
}
