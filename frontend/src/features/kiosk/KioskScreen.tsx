import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'

import type { CaptureSource } from './captureSource'
import { DecisionPanel } from './DecisionPanel'
import { GlossTray, type TrayItem } from './GlossTray'
import { ReplyPanel, type ListReplies } from './ReplyPanel'
import type {
  Candidate,
  FallbackOption,
  RecognizeRequest,
  RecognizeResponse,
} from './signApi'
import { SignApiError } from './signApi'
import { SubmitRequest, type RequestActions } from './SubmitRequest'
import { useSignCapture, type Capture } from './useSignCapture'

type Recognize = (request: RecognizeRequest, signal?: AbortSignal) => Promise<RecognizeResponse>

type Props = {
  source: CaptureSource | null
  sourceError?: string
  recognize: Recognize
  requests: RequestActions
  listReplies: ListReplies
  kioskPoint: string
  preview?: ReactNode
  /** Diagnosis only (`?debug=1`): every capture with what the API answered, or the error. */
  onRecognized?: (capture: Capture, outcome: RecognizeResponse | Error) => void
}

type View =
  | { kind: 'ready' }
  | { kind: 'recognizing' }
  | { kind: 'decided'; result: RecognizeResponse }
  | { kind: 'notice'; message: string; isError: boolean }

const MESSAGES = {
  loading: 'Kamera hazırlanıyor…',
  ready: 'Hazır olduğunuzda Başlat’a basın ve işaretinizi yapın.',
  capturing: 'Kaydediliyor… Bitince Bitir’e basın.',
  recognizing: 'İşaretiniz tanınıyor…',
  empty: 'Görüntü alınamadı. Lütfen tekrar deneyin.',
  staff: 'Görevliye haber verildi. Lütfen bekleyin.',
  unexpected: 'Beklenmeyen bir hata oluştu.',
}

const REPLY_POLL_MS = 2000 // D11: short REST polling, no WebSockets
const INTERACTIVE = 'button, input, textarea, select, a, [contenteditable="true"]'

function toTrayItem({ gloss, label_tr, icon }: TrayItem): TrayItem {
  return { gloss, label_tr, icon }
}

/** Space toggles capture, unless a control has focus (Space already activates it). */
function useSpaceToggle(toggle: () => void) {
  useEffect(() => {
    const handleKey = (event: KeyboardEvent) => {
      const target = event.target instanceof Element ? event.target : null
      if (event.code !== 'Space' || event.repeat || target?.closest(INTERACTIVE)) {
        return
      }
      event.preventDefault()
      toggle()
    }
    window.addEventListener('keydown', handleKey)
    return () => window.removeEventListener('keydown', handleKey)
  }, [toggle])
}

/** Citizen kiosk: Push-to-Sign capture → decision → gloss tray → draft → citizen's yes/no (FR-002–008). */
export function KioskScreen({
  source,
  sourceError,
  recognize,
  requests,
  listReplies,
  kioskPoint,
  preview,
  onRecognized,
}: Props) {
  const [view, setView] = useState<View>({ kind: 'ready' })
  const [tray, setTray] = useState<TrayItem[]>([])
  // The request this kiosk last sent; its staff replies show until the citizen closes them.
  const [replyTo, setReplyTo] = useState<string | null>(null)
  const [sessionId] = useState(() => crypto.randomUUID())
  const inFlight = useRef<AbortController | null>(null)

  useEffect(() => () => inFlight.current?.abort(), [])

  const handleCapture = useCallback(
    async (capture: Capture) => {
      const { frames, mediapipeMs } = capture
      if (frames.length === 0) {
        setView({ kind: 'notice', message: MESSAGES.empty, isError: true })
        return
      }
      const controller = new AbortController()
      inFlight.current = controller
      setView({ kind: 'recognizing' })
      try {
        const request = { session_id: sessionId, kiosk_point: kioskPoint, mediapipe_ms: mediapipeMs, frames }
        const result = await recognize(request, controller.signal)
        onRecognized?.(capture, result)
        if (result.decision === 'confident') {
          setTray((items) => [...items, toTrayItem(result.selected)])
        }
        setView({ kind: 'decided', result })
      } catch (error: unknown) {
        if (controller.signal.aborted) {
          return
        }
        onRecognized?.(capture, error instanceof Error ? error : new Error(MESSAGES.unexpected))
        const message = error instanceof SignApiError ? error.message : MESSAGES.unexpected
        setView({ kind: 'notice', message, isError: true })
      }
    },
    [kioskPoint, onRecognized, recognize, sessionId],
  )

  const { isCapturing, start, stop } = useSignCapture(source, handleCapture)
  const canStart = source !== null && view.kind !== 'recognizing'

  const toggle = useCallback(() => {
    if (isCapturing) {
      stop()
    } else if (canStart) {
      setView({ kind: 'ready' })
      start()
    }
  }, [canStart, isCapturing, start, stop])

  useSpaceToggle(toggle)

  const handleSelect = (candidate: Candidate) => {
    setTray((items) => [...items, toTrayItem(candidate)])
    setView({ kind: 'notice', message: `Eklendi: ${candidate.label_tr}`, isError: false })
  }

  const handleFallback = (option: FallbackOption) => {
    if (option === 'retry_sign') {
      setView({ kind: 'ready' })
    } else {
      setView({ kind: 'notice', message: MESSAGES.staff, isError: false })
    }
  }

  const status = source === null ? MESSAGES.loading
    : isCapturing ? MESSAGES.capturing
    : view.kind === 'recognizing' ? MESSAGES.recognizing
    : MESSAGES.ready

  return (
    <div className="grid gap-10 px-10 py-10 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
      <div className="space-y-6">
        {preview}
        <button
          type="button"
          onClick={toggle}
          disabled={!isCapturing && !canStart}
          aria-keyshortcuts="Space"
          className={`min-h-24 w-full rounded-xl px-10 text-kiosk-lg font-black text-paper disabled:opacity-40 ${
            isCapturing ? 'bg-rejected' : 'bg-signal'
          }`}
        >
          {isCapturing ? 'Bitir' : 'Başlat'}
        </button>
        <p role="status" className="text-kiosk-sm">
          {status}
        </p>
        {sourceError && (
          <p role="alert" className="text-kiosk-sm font-semibold text-rejected">
            {sourceError}
          </p>
        )}
      </div>
      <div className="space-y-10">
        {view.kind === 'decided' && (
          <DecisionPanel result={view.result} onSelect={handleSelect} onFallback={handleFallback} />
        )}
        {view.kind === 'notice' && (
          <p
            role={view.isError ? 'alert' : undefined}
            className={`text-kiosk-md font-semibold ${view.isError ? 'text-rejected' : 'text-confident'}`}
          >
            {view.message}
          </p>
        )}
        <GlossTray items={tray} onRemoveLast={() => setTray((items) => items.slice(0, -1))} />
        <SubmitRequest
          glosses={tray.map((item) => item.gloss)}
          sessionId={sessionId}
          actions={requests}
          onSent={(requestId) => {
            setTray([])
            setReplyTo(requestId)
          }}
        />
        {replyTo && (
          <ReplyPanel
            key={replyTo}
            requestId={replyTo}
            listReplies={listReplies}
            pollMs={REPLY_POLL_MS}
            onClose={() => setReplyTo(null)}
          />
        )}
      </div>
    </div>
  )
}
