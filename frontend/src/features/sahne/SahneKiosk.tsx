import { useCallback, useEffect, useMemo, useRef, useState, type RefObject } from 'react'
import { ArrowRight, Check, Hand, PencilLine, RotateCcw, ShieldCheck, Square, Undo2, UserRound, X } from 'lucide-react'

import type { CaptureSource } from '../kiosk/captureSource'
import type { ListReplies } from '../kiosk/ReplyPanel'
import type { Candidate, FallbackOption, LandmarkFrame, RecognizeRequest, RecognizeResponse } from '../kiosk/signApi'
import { SignApiError } from '../kiosk/signApi'
import type { RequestActions } from '../kiosk/SubmitRequest'
import { useSignCapture, type Capture } from '../kiosk/useSignCapture'
import { Pictogram } from '../pictograms/Pictogram'
import type { StaffReply } from '../replies/replyApi'
import type { Draft } from '../requests/requestApi'
import { RequestApiError } from '../requests/requestApi'
import { LandmarkOverlay } from './LandmarkOverlay'
import { ReplySigner } from './ReplySigner'
import { SignHandIntro } from './SignHandIntro'
import { useHandsDownCapture } from './useHandsDownCapture'

type Recognize = (request: RecognizeRequest, signal?: AbortSignal) => Promise<RecognizeResponse>

/** 1 sign · 2 confirm · 3 staff reviews · 4 reply (the stage's journey bar). */
export type Stage = 1 | 2 | 3 | 4

type Props = {
  source: CaptureSource | null
  sourceError?: string
  video: RefObject<HTMLVideoElement | null>
  /** Recorded fixture instead of the camera (`?replay=`): no live picture to show. */
  replayName?: string | null
  recognize: Recognize
  requests: RequestActions
  listReplies: ListReplies
  kioskPoint: string
  replyPollMs: number
  onStage: (stage: Stage) => void
  onLatency: (ms: number) => void
  /** Hands-down rest line override (`?esik=`), in shoulder widths below the shoulders. */
  restDepth?: number
}

/** auto: lower your hands to end a sign · manual: Başlat / Bitir per sign (Push-to-Sign). */
type Mode = 'auto' | 'manual'

type TrayItem = { gloss: string; label_tr: string; icon: string; note: string }

type View =
  | { kind: 'ready' }
  | { kind: 'recognizing' }
  | { kind: 'decided'; result: RecognizeResponse }
  | { kind: 'picked'; label: string }
  | { kind: 'notice'; message: string; isError: boolean }
  | { kind: 'drafting' }
  | { kind: 'confirming'; draft: Draft; isAnswering: boolean }
  | { kind: 'sent'; requestId: string }

const MESSAGES = {
  empty: 'Görüntü alınamadı. Lütfen tekrar deneyin.',
  staff: 'Görevliye haber verildi. Gerekirse görüntülü tercümana bağlanır.',
  correct: 'Yanlış işareti “Son işareti sil” ile silin, yeniden işaret edin.',
  unexpected: 'Beklenmeyen bir hata oluştu.',
}
const INTERACTIVE = 'button, input, textarea, select, a, [contenteditable="true"]'

const percent = (confidence: number) => `%${Math.round(confidence * 100)}`

function errorText(error: unknown): string {
  return error instanceof SignApiError || error instanceof RequestApiError ? error.message : MESSAGES.unexpected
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

/** Staff replies to `requestId`, polled over plain REST (D11: no WebSockets). */
function useReplies(requestId: string | null, listReplies: ListReplies, pollMs: number): StaffReply[] {
  const [replies, setReplies] = useState<{ id: string | null; items: StaffReply[] }>({ id: null, items: [] })
  useEffect(() => {
    if (requestId === null) {
      return undefined
    }
    const controller = new AbortController()
    const poll = () =>
      listReplies(requestId, controller.signal).then(
        (items) => setReplies({ id: requestId, items }),
        () => undefined, // a dropped poll is retried on the next tick
      )
    void poll()
    const timer = window.setInterval(() => void poll(), pollMs)
    return () => {
      controller.abort()
      window.clearInterval(timer)
    }
  }, [requestId, listReplies, pollMs])
  return replies.id === requestId ? replies.items : []
}

/** Sends every captured frame to the overlay as well as to the capture. */
function useTappedSource(source: CaptureSource | null, latest: RefObject<LandmarkFrame | null>) {
  return useMemo<CaptureSource | null>(() => {
    if (source === null) {
      return null
    }
    return {
      ...source,
      start: (onFrame, onEnd) =>
        source.start((captured) => {
          latest.current = captured.frame
          onFrame(captured)
        }, onEnd),
      close: () => source.close(),
    }
  }, [source, latest])
}

const LABEL = 'text-[0.875em] font-bold uppercase tracking-[0.14em] text-gece-2'
const CARD = 'elci-in rounded-[1.1em] bg-white'

/** Citizen side of the stage: Push-to-Sign → sentence strip → confirm → staff reply. */
export function SahneKiosk(props: Props) {
  const { sourceError, video, replayName, recognize, requests, listReplies, kioskPoint, replyPollMs, onStage, onLatency, restDepth } = props
  const [mode, setMode] = useState<Mode>('auto')
  const [view, setView] = useState<View>({ kind: 'ready' })
  const [tray, setTray] = useState<TrayItem[]>([])
  const [sessionId] = useState(() => crypto.randomUUID())
  const inFlight = useRef<AbortController | null>(null)
  const latestFrame = useRef<LandmarkFrame | null>(null)
  const source = useTappedSource(props.source, latestFrame)

  useEffect(() => () => inFlight.current?.abort(), [])

  const sentId = view.kind === 'sent' ? view.requestId : null
  const replies = useReplies(sentId, listReplies, replyPollMs)
  const reply = replies.at(-1)

  const stage: Stage =
    view.kind === 'drafting' || view.kind === 'confirming' ? 2 : view.kind === 'sent' ? (reply ? 4 : 3) : 1
  useEffect(() => {
    onStage(stage)
  }, [onStage, stage])

  const handleCapture = useCallback(
    async ({ frames, mediapipeMs }: Capture) => {
      latestFrame.current = null
      if (frames.length === 0) {
        setView({ kind: 'notice', message: MESSAGES.empty, isError: true })
        return
      }
      const controller = new AbortController()
      inFlight.current = controller
      setView({ kind: 'recognizing' })
      try {
        const result = await recognize(
          { session_id: sessionId, kiosk_point: kioskPoint, mediapipe_ms: mediapipeMs, frames },
          controller.signal,
        )
        onLatency(result.latency_ms.slr_ms)
        if (result.decision === 'confident') {
          const { gloss, label_tr, icon, confidence } = result.selected
          setTray((items) => [...items, { gloss, label_tr, icon, note: percent(confidence) }])
        }
        setView({ kind: 'decided', result })
      } catch (error: unknown) {
        if (!controller.signal.aborted) {
          setView({ kind: 'notice', message: errorText(error), isError: true })
        }
      }
    },
    [kioskPoint, onLatency, recognize, sessionId],
  )

  const { isCapturing, start, stop } = useSignCapture(source, handleCapture)
  const awaitingPick = view.kind === 'decided' && view.result.decision === 'ambiguous'
  const isCollecting = ['ready', 'decided', 'picked', 'notice'].includes(view.kind)
  const canStart = source !== null && isCollecting && !awaitingPick

  // Hands-down mode: segments arrive while the previous one may still be recognised; keep order.
  const queue = useRef(Promise.resolve())
  const enqueue = useCallback(
    (capture: Capture) => {
      queue.current = queue.current.then(() => handleCapture(capture))
    },
    [handleCapture],
  )
  const aspect = useCallback(() => {
    const el = video.current
    if (replayName) {
      return 1 // replay fixtures are AUTSL clips, recorded square
    }
    return el && el.videoWidth > 0 && el.videoHeight > 0 ? el.videoWidth / el.videoHeight : 4 / 3
  }, [replayName, video])
  const listener = useHandsDownCapture(source, enqueue, { aspect, restDepth, paused: awaitingPick })
  const isAuto = mode === 'auto'
  const isListening = listener.isListening
  const isSigning = listener.isSigning
  const isWatching = isCapturing || isListening

  const toggle = useCallback(() => {
    if (isAuto) {
      if (isListening) {
        listener.stop()
      } else if (canStart) {
        setView({ kind: 'ready' })
        listener.start()
      }
    } else if (isCapturing) {
      stop()
    } else if (canStart) {
      setView({ kind: 'ready' })
      start()
    }
  }, [canStart, isAuto, isCapturing, isListening, listener, start, stop])
  useSpaceToggle(toggle)

  const changeMode = (next: Mode) => {
    listener.stop(true)
    setMode(next)
  }

  const pick = (candidate: Candidate) => {
    const { gloss, label_tr, icon } = candidate
    setTray((items) => [...items, { gloss, label_tr, icon, note: 'vatandaş seçti' }])
    setView({ kind: 'picked', label: label_tr })
  }

  const fallback = (option: FallbackOption) =>
    setView(option === 'retry_sign' ? { kind: 'ready' } : { kind: 'notice', message: MESSAGES.staff, isError: false })

  const send = async () => {
    listener.stop(true)
    setView({ kind: 'drafting' })
    try {
      const draft = await requests.createDraft(sessionId, tray.map((item) => item.gloss))
      setView({ kind: 'confirming', draft, isAnswering: false })
    } catch (error: unknown) {
      setView({ kind: 'notice', message: errorText(error), isError: true })
    }
  }

  const answer = async (draft: Draft, confirmed: boolean) => {
    setView({ kind: 'confirming', draft, isAnswering: true })
    try {
      // Nothing reaches staff without the citizen's yes (CLAUDE.md rule 3).
      await requests.answerDraft(draft.request_id, confirmed)
      setView(confirmed ? { kind: 'sent', requestId: draft.request_id } : { kind: 'notice', message: MESSAGES.correct, isError: false })
    } catch (error: unknown) {
      setView({ kind: 'notice', message: errorText(error), isError: true })
    }
  }

  /** The citizen picked another reading: close this draft, then draft that reading instead. */
  const choose = async (draft: Draft, intent: string) => {
    setView({ kind: 'confirming', draft, isAnswering: true })
    try {
      await requests.answerDraft(draft.request_id, false)
      setView({ kind: 'drafting' })
      const next = await requests.createDraft(sessionId, tray.map((item) => item.gloss), intent)
      setView({ kind: 'confirming', draft: next, isAnswering: false })
    } catch (error: unknown) {
      setView({ kind: 'notice', message: errorText(error), isError: true })
    }
  }

  const restart = () => {
    listener.stop(true)
    inFlight.current?.abort()
    setTray([])
    setView({ kind: 'ready' })
  }

  const status = sourceError ? sourceError
    : source === null ? 'Kamera hazırlanıyor…'
    : isCapturing ? 'Kaydediliyor… Bitince Bitir’e basın.'
    : awaitingPick ? 'Sağdaki seçeneklerden birine dokunun.'
    : isSigning ? 'İşaret algılandı… Bitince elinizi indirin.'
    : view.kind === 'recognizing' ? 'Bu cihazda tanınıyor.'
    : isListening ? 'Elinizi kaldırıp işaret yapın, bitince indirin.'
    : isCollecting ? 'Başlat’a basın ya da boşluk tuşuna dokunun.'
    : 'Talebiniz işleniyor.'

  const showIntro = view.kind === 'ready' && tray.length === 0 && !isWatching
  const showWatching = isCapturing || (isListening && view.kind === 'ready')

  return (
    <section aria-label="Vatandaş ekranı" className="flex min-h-0 min-w-0 flex-1 flex-col gap-[1em] rounded-[1.4em] bg-kagit p-[1.5em] text-murekkep">
      <div className="flex items-center justify-between">
        <p className={LABEL}>Vatandaş ekranı</p>
        <div className="flex items-center gap-[0.6em]">
        <div role="group" aria-label="İşaret bitişi" className="flex rounded-full bg-cizgi p-[0.2em] text-[0.875em]">
          {(['auto', 'manual'] as const).map((value) => (
            <button
              key={value}
              type="button"
              aria-pressed={mode === value}
              disabled={isCapturing}
              onClick={() => changeMode(value)}
              className="h-[2em] rounded-full px-[0.9em] text-gri-yazi aria-pressed:bg-white aria-pressed:font-bold aria-pressed:text-murekkep"
            >
              {value === 'auto' ? 'Eli indirince' : 'Bitir düğmesiyle'}
            </button>
          ))}
        </div>
        <button
          type="button"
          onClick={restart}
          className="flex h-[2.2em] items-center gap-[0.4em] rounded-full border-[1.5px] border-gri-yazi px-[0.9em] text-[0.875em] text-murekkep hover:bg-white"
        >
          <RotateCcw aria-hidden="true" className="size-[1.1em]" />
          Baştan başla
        </button>
        </div>
      </div>

      <div className="grid min-h-0 flex-1 grid-cols-[minmax(0,1fr)_minmax(0,1fr)] gap-[1.5em]">
        {/* Camera + Push-to-Sign */}
        <div className="flex min-h-0 min-w-0 flex-col gap-[0.9em]">
          {/* Fills the column's height; object-contain shows the camera's whole field (no zoom crop). */}
          <div className="relative min-h-[12em] w-full flex-1 overflow-hidden rounded-[1.1em] bg-murekkep">
            {/* Mirrored for the citizen's comfort only; landmarks come from the unmirrored stream. */}
            <div className="absolute inset-0 -scale-x-100">
              <video ref={video} muted playsInline aria-label="Kamera görüntüsü" className="size-full object-contain" />
              <LandmarkOverlay frame={latestFrame} video={video} isActive={isWatching} />
            </div>
            {(props.source === null || (replayName && !isWatching)) && (
              <div className="absolute inset-0 flex items-center justify-center bg-murekkep p-[1em]">
                <SignHandIntro className="w-full" />
              </div>
            )}
            {isWatching && (
              <div
                aria-hidden="true"
                className={`absolute inset-0 rounded-[1.1em] ring-inset transition-all ${
                  isCapturing || isSigning ? 'ring-[0.3em] ring-sari' : 'ring-[0.2em] ring-white/30'
                }`}
              />
            )}
            <p className="absolute top-[0.8em] left-[0.8em] flex h-[2em] items-center gap-[0.5em] rounded-full bg-gece/85 px-[0.8em] text-[0.95em] font-bold text-white">
              {isWatching && <span className={`size-[0.6em] rounded-full ${isCapturing || isSigning ? 'elci-pulse bg-sari' : 'bg-white/60'}`} />}
              {isCapturing ? 'İzleniyor' : isSigning ? 'İşaret algılandı' : isListening ? 'Dinliyor' : view.kind === 'recognizing' ? 'Tanınıyor' : replayName ? `Kayıt: ${replayName}` : props.source ? 'Kamera hazır' : 'Hazırlanıyor'}
            </p>
            <p className="absolute inset-x-0 bottom-0 flex items-center gap-[0.6em] bg-linear-to-t from-murekkep/95 to-transparent px-[1em] pt-[1.6em] pb-[0.8em] text-[0.9em] leading-snug text-white/90">
              <ShieldCheck aria-hidden="true" className="size-[1.2em] shrink-0 text-sari" />
              Görüntü kaydedilmez. Yalnızca eklem noktaları işlenir.
            </p>
          </div>

          <button
            type="button"
            onClick={toggle}
            disabled={!isWatching && !canStart}
            aria-keyshortcuts="Space"
            className={`flex h-[2.7em] items-center justify-center gap-[0.4em] rounded-full text-[2em] font-bold transition-colors disabled:cursor-default ${
              isWatching
                ? 'bg-murekkep text-white'
                : canStart
                  ? 'bg-sari text-gece shadow-[0_0.18em_0_var(--color-sari-koyu)] active:translate-y-[0.1em] active:shadow-none'
                  : 'bg-gece-2 text-white/80'
            }`}
          >
            {isCapturing ? (
              <>
                <span className="elci-pulse size-[0.7em] rounded-[0.15em] bg-sari" aria-hidden="true" />
                Bitir
              </>
            ) : isListening ? (
              <>
                <Square aria-hidden="true" className="size-[0.8em] fill-current" />
                Durdur
              </>
            ) : view.kind === 'recognizing' ? (
              <span className="elci-pulse">Tanınıyor…</span>
            ) : !isCollecting ? (
              <span>{stage === 4 ? 'Yanıt geldi' : stage === 3 ? 'Görevli inceliyor' : 'Onayınız bekleniyor'}</span>
            ) : (
              <>
                <Hand aria-hidden="true" className="size-[1em]" />
                {tray.length === 0 ? 'Başlat' : isAuto ? 'Devam et' : 'Sıradaki işaret'}
              </>
            )}
          </button>
          <p role="status" className={`text-center text-[1.15em] leading-snug ${sourceError ? 'font-bold text-gorevli' : ''}`}>
            {status}
          </p>
        </div>

        {/* Sentence strip + decision */}
        <div className="flex min-h-0 min-w-0 flex-col gap-[1em]">
          <div className="flex flex-col gap-[0.5em]">
            <div className="flex h-[2.2em] items-center justify-between">
              <p className={LABEL}>Cümleniz</p>
              {tray.length > 0 && isCollecting && (
                <button
                  type="button"
                  onClick={() => setTray((items) => items.slice(0, -1))}
                  className="flex h-[2.2em] items-center gap-[0.4em] rounded-full border-[1.5px] border-murekkep px-[0.9em] text-[0.95em] hover:bg-white"
                >
                  <Undo2 aria-hidden="true" className="size-[1em]" />
                  Son işareti sil
                </button>
              )}
            </div>
            <ol
              aria-label="Seçilen işaretler"
              className={`flex min-h-[4.2em] flex-wrap items-center gap-[0.6em] rounded-[1.1em] border-2 bg-white p-[0.8em] ${tray.length ? 'border-gece-2' : 'border-cizgi'}`}
            >
              {tray.length === 0 && <li className="pl-[0.4em] text-[1.1em] text-gri-yazi">İşaret yaptıkça kelimeler buraya dizilir.</li>}
              {tray.map((item, index) => (
                // Index is part of the key: the same sign may legitimately appear twice.
                <li
                  key={`${index}-${item.gloss}`}
                  className="elci-in flex h-[2.3em] items-center gap-[0.4em] rounded-[0.6em] bg-gece-2 pr-[0.8em] pl-[0.55em] text-[1.5em] font-bold text-white"
                >
                  <Pictogram name={item.icon} className="size-[1.15em] text-sari" />
                  {item.label_tr}
                </li>
              ))}
            </ol>
          </div>

          <div className="-mr-[0.5em] flex min-h-0 flex-1 flex-col overflow-y-auto pr-[0.5em]">
            {showIntro && <Intro isAuto={isAuto} />}
            {showWatching && (
              <div className={`${CARD} p-[1.75em]`}>
                <p className="text-[2.25em] leading-tight font-bold">{isSigning ? 'İşaret algılandı.' : 'Elçi sizi izliyor.'}</p>
                <p className="mt-[0.4em] text-[1.35em] text-gri-yazi">
                  {isAuto ? (
                    <>
                      İşaret yapın. Bitince <strong className="text-murekkep">elinizi indirin</strong>, sıradakine geçerim.
                    </>
                  ) : (
                    <>
                      İşaretinizi yapın. Bitince <strong className="text-murekkep">Bitir</strong>’e basın.
                    </>
                  )}
                </p>
              </div>
            )}
            {view.kind === 'recognizing' && (
              <div className={`${CARD} p-[1.75em]`}>
                <p className="elci-pulse text-[2em] font-bold">İşaretiniz tanınıyor…</p>
              </div>
            )}
            {view.kind === 'decided' && !isCapturing && (
              <Decision result={view.result} onPick={pick} onFallback={fallback} />
            )}
            {view.kind === 'picked' && !isCapturing && (
              <div className={`${CARD} flex items-center gap-[0.6em] p-[1.5em] text-[2em] font-bold`}>
                <Check aria-hidden="true" className="size-[1.2em] text-gece-2" />
                Eklendi: {view.label}
              </div>
            )}
            {view.kind === 'notice' && !isCapturing && (
              <p role={view.isError ? 'alert' : 'status'} className={`${CARD} p-[1.5em] text-[1.6em] leading-snug font-bold`}>
                {view.message}
              </p>
            )}
            {view.kind === 'drafting' && (
              <div className={`${CARD} p-[1.75em]`}>
                <p className="elci-pulse text-[2em] font-bold">Talebiniz hazırlanıyor…</p>
                <p className="mt-[0.4em] text-[1.35em] text-gri-yazi">Cümleniz bu cihazda yazılıyor, birkaç saniye sürebilir.</p>
              </div>
            )}
            {view.kind === 'confirming' && (
              <Confirm
                draft={view.draft}
                isBusy={view.isAnswering}
                onAnswer={(confirmed) => void answer(view.draft, confirmed)}
                onChoose={(intent) => void choose(view.draft, intent)}
              />
            )}
            {view.kind === 'sent' && !reply && (
              <div className={`${CARD} p-[1.75em]`}>
                <p className="text-[2.25em] leading-tight font-bold">Talebiniz görevliye gitti.</p>
                <p className="elci-pulse mt-[0.4em] text-[1.35em] text-gri-yazi">Görevli inceliyor. Lütfen bekleyin.</p>
              </div>
            )}
            {view.kind === 'sent' && reply && <Reply reply={reply} onClose={restart} />}
          </div>

          {isCollecting && tray.length > 0 && !isCapturing && (
            <button
              type="button"
              onClick={() => void send()}
              disabled={awaitingPick}
              className="flex h-[2.7em] shrink-0 items-center justify-center gap-[0.4em] rounded-[0.7em] bg-gece text-[1.75em] font-bold text-white hover:bg-gece-2 disabled:bg-gri-yazi/60"
            >
              Talebi gönder
              <ArrowRight aria-hidden="true" className="size-[1.1em]" />
            </button>
          )}
        </div>
      </div>
    </section>
  )
}

function Intro({ isAuto }: { isAuto: boolean }) {
  const steps = isAuto
    ? ['Başlat’a basın', 'İşaret yapın', 'Elinizi indirin']
    : ['Başlat’a basın', 'Tek işaret yapın', 'Bitir’e basın']
  return (
    <div className="elci-in flex min-h-0 flex-1 flex-col gap-[0.8em]">
      <div className="relative flex min-h-[8em] flex-1 flex-col overflow-hidden rounded-[1.1em] bg-gece">
        <SignHandIntro className="min-h-0 w-full flex-1" />
        <p className="px-[1.2em] pb-[1em] text-center text-[1.5em] font-bold text-white">
          İşaret dilinizle anlatın. <span className="text-sari">Elçi anlar.</span>
        </p>
      </div>
      <ol className="grid grid-cols-3 gap-[0.75em]">
        {steps.map((text, i) => (
          <li key={text} className="flex items-center gap-[0.6em] rounded-[1em] bg-white p-[0.8em]">
            <span className="flex size-[2.2em] shrink-0 items-center justify-center rounded-full bg-sari text-[1.1em] font-bold text-gece">
              {i + 1}
            </span>
            <span className="text-[1.2em] leading-tight font-bold">{text}</span>
          </li>
        ))}
      </ol>
    </div>
  )
}

const FALLBACK_LABELS: Record<FallbackOption, string> = {
  retry_sign: 'Tekrar dene',
  text_input: 'Yazarak',
  remote_interpreter: 'Tercüman',
}
const FALLBACK_ICONS = { retry_sign: RotateCcw, text_input: PencilLine, remote_interpreter: UserRound }

/** The 3-tier confidence policy, made visible (FR-004). */
function Decision({
  result,
  onPick,
  onFallback,
}: {
  result: RecognizeResponse
  onPick: (candidate: Candidate) => void
  onFallback: (option: FallbackOption) => void
}) {
  if (result.decision === 'confident') {
    const { label_tr, icon, confidence } = result.selected
    return (
      <div role="status" className={`${CARD} flex items-center gap-[1.5em] p-[1.5em]`}>
        <div className="flex size-[5.5em] shrink-0 items-center justify-center rounded-full bg-sari">
          <Pictogram name={icon} className="size-[3em] text-gece" />
        </div>
        <div className="flex min-w-0 flex-1 flex-col gap-[0.5em]">
          <p className="flex items-center gap-[0.4em] text-[1.1em] font-bold tracking-[0.1em] text-gece-2 uppercase">
            <Check aria-hidden="true" className="size-[1.2em]" />
            Anlaşıldı
          </p>
          <p className="truncate text-[3.25em] leading-none font-bold">{label_tr}</p>
          <ConfidenceBar confidence={confidence} label={`Emin · ${percent(confidence)}`} />
        </div>
      </div>
    )
  }

  if (result.decision === 'rejected') {
    return (
      <div className={`${CARD} flex flex-col gap-[1em] p-[1.5em]`}>
        <div className="flex items-center gap-[1.2em]">
          <div className="flex size-[4.5em] shrink-0 items-center justify-center rounded-full bg-cizgi">
            <X aria-hidden="true" className="size-[2.4em]" />
          </div>
          <div>
            <p role="alert" className="text-[2.1em] leading-tight font-bold">Bu işareti anlayamadım.</p>
            <p className="mt-[0.2em] text-[1.25em] text-gri-yazi">Tahmin etmiyorum. Nasıl devam edelim?</p>
          </div>
        </div>
        <div className="grid grid-cols-3 gap-[0.6em]">
          {result.fallback_options.map((option) => {
            const Icon = FALLBACK_ICONS[option]
            const isRetry = option === 'retry_sign'
            return (
              <button
                key={option}
                type="button"
                onClick={() => onFallback(option)}
                className={`flex h-[3.4em] items-center justify-center gap-[0.4em] rounded-[0.8em] text-[1.2em] font-bold ${
                  isRetry ? 'bg-sari text-gece' : 'border-2 border-murekkep bg-white hover:bg-kagit'
                }`}
              >
                <Icon aria-hidden="true" className="size-[1.2em]" />
                {FALLBACK_LABELS[option]}
              </button>
            )
          })}
        </div>
      </div>
    )
  }

  return (
    <section aria-labelledby="choose-heading" className="elci-in flex flex-col gap-[0.8em]">
      <div>
        <h2 id="choose-heading" className="text-[2.1em] leading-tight font-bold">Hangisini demek istediniz?</h2>
        <p className="text-[1.15em] text-gri-yazi">Emin değilim, tahmin etmek yerine size soruyorum.</p>
      </div>
      <div className="grid grid-cols-3 gap-[0.75em]">
        {result.candidates.map((candidate) => (
          <button
            key={candidate.gloss}
            type="button"
            onClick={() => onPick(candidate)}
            className="flex h-[10.5em] flex-col items-start justify-between rounded-[1.1em] border-[3px] border-murekkep bg-white p-[1.1em] text-left hover:bg-sari focus-visible:bg-sari"
          >
            <Pictogram name={candidate.icon} className="size-[2.6em] text-gece-2" />
            <span className="w-full truncate text-[2em] font-bold">{candidate.label_tr}</span>
            <ConfidenceBar confidence={candidate.confidence} label={percent(candidate.confidence)} />
          </button>
        ))}
      </div>
    </section>
  )
}

function ConfidenceBar({ confidence, label }: { confidence: number; label: string }) {
  return (
    <span className="flex w-full items-center gap-[0.6em]">
      <span className="block h-[0.55em] flex-1 overflow-hidden rounded-full bg-cizgi">
        <span className="block h-full rounded-full bg-gece-2" style={{ width: `${Math.round(confidence * 100)}%` }} />
      </span>
      <span className="text-[1.05em] font-bold whitespace-nowrap tabular-nums">{label}</span>
    </span>
  )
}

/** The citizen's explicit yes or no before anything reaches staff (FR-008). */
interface ConfirmProps {
  draft: Draft
  isBusy: boolean
  onAnswer: (confirmed: boolean) => void
  onChoose: (intent: string) => void
}

function Confirm({ draft, isBusy, onAnswer, onChoose }: ConfirmProps) {
  const { question_tr, pictograms, alternatives = [] } = draft.citizen_confirmation
  return (
    <section aria-labelledby="confirm-heading" className="elci-in flex flex-col gap-[1.2em] rounded-[1.4em] bg-gece p-[1.6em]">
      <h2 id="confirm-heading" className="text-[1em] font-bold tracking-[0.14em] text-sari uppercase">Talebiniz bu mu?</h2>
      {pictograms.length > 0 && (
        <div className="flex flex-wrap gap-[0.6em]" aria-hidden="true">
          {pictograms.map((name) => (
            <span key={name} className="flex size-[4.6em] items-center justify-center rounded-[1em] bg-sari">
              <Pictogram name={name} className="size-[2.5em] text-gece" />
            </span>
          ))}
        </div>
      )}
      <p className="text-[2.5em] leading-[1.12] font-bold text-white">{question_tr}</p>
      <div className="grid grid-cols-2 gap-[0.75em]">
        <button
          type="button"
          disabled={isBusy}
          onClick={() => onAnswer(true)}
          className="flex h-[3.3em] items-center justify-center gap-[0.35em] rounded-[0.75em] bg-sari text-[1.65em] font-bold text-gece disabled:opacity-50"
        >
          <Check aria-hidden="true" className="size-[1.1em]" />
          Evet, doğru
        </button>
        <button
          type="button"
          disabled={isBusy}
          onClick={() => onAnswer(false)}
          className="flex h-[3.3em] items-center justify-center gap-[0.35em] rounded-[0.75em] border-[3px] border-white text-[1.65em] font-bold text-white hover:bg-white/10 disabled:opacity-50"
        >
          <X aria-hidden="true" className="size-[1.1em]" />
          Hayır, düzelt
        </button>
      </div>
      {alternatives.length > 0 && (
        <div role="group" aria-labelledby="alternatives-heading" className="flex flex-col gap-[0.6em]">
          <h3 id="alternatives-heading" className="text-[1.2em] font-bold text-sari">Yoksa bunu mu demek istediniz?</h3>
          {alternatives.map(({ intent, sentence_tr }) => (
            <button
              key={intent}
              type="button"
              disabled={isBusy}
              onClick={() => onChoose(intent)}
              className="rounded-[0.75em] border-[3px] border-white/60 px-[0.9em] py-[0.6em] text-left text-[1.5em] leading-snug font-bold text-white hover:bg-white/10 disabled:opacity-50"
            >
              {sentence_tr}
            </button>
          ))}
        </div>
      )}
    </section>
  )
}

/** Staff's answer: pictograms first, then plain short sentences (FR-009). */
type ReplyView = 'text' | 'sign'

function Reply({ reply, onClose }: { reply: StaffReply; onClose: () => void }) {
  // TİD first: the citizen asked in sign language, so the answer comes back in it too.
  const [shown, setShown] = useState<ReplyView>('sign')
  return (
    <section
      aria-labelledby="reply-heading"
      aria-live="polite"
      // In sign mode the card fills the column, so the player and its controls fit without scrolling.
      className={`elci-in flex flex-col gap-[0.8em] rounded-[1.4em] border-[3px] border-gece bg-white p-[1.2em] ${shown === 'sign' ? 'min-h-0 flex-1' : ''}`}
    >
      <div className="flex shrink-0 flex-wrap items-center justify-between gap-[0.6em]">
        <h2 id="reply-heading" className="text-[1em] font-bold tracking-[0.14em] text-gece-2 uppercase">Görevliden yanıt</h2>
        <div role="group" aria-label="Yanıtı nasıl görmek istersiniz" className="flex rounded-full bg-cizgi p-[0.2em]">
          {([['text', 'Yazı ve resim'], ['sign', 'İşaret dili']] as const).map(([value, label]) => (
            <button
              key={value}
              type="button"
              aria-pressed={shown === value}
              onClick={() => setShown(value)}
              className="flex h-[2.3em] items-center gap-[0.35em] rounded-full px-[1em] text-[1.05em] font-bold text-gri-yazi aria-pressed:bg-gece aria-pressed:text-white"
            >
              {value === 'sign' && <Hand aria-hidden="true" className="size-[1em]" />}
              {label}
            </button>
          ))}
        </div>
      </div>
      {shown === 'sign' ? (
        <ReplySigner sentences={reply.sentences} />
      ) : (
        <>
          {reply.pictograms.length > 0 && (
            <div className="flex flex-wrap gap-[0.6em]" aria-hidden="true">
              {reply.pictograms.map((name) => (
                <span key={name} className="flex size-[4.4em] items-center justify-center rounded-[1em] bg-sari">
                  <Pictogram name={name} className="size-[2.4em] text-gece" />
                </span>
              ))}
            </div>
          )}
          {reply.sentences.map((sentence) => (
            <p key={sentence} className="text-[1.9em] leading-tight font-bold">{sentence}</p>
          ))}
        </>
      )}
      <button
        type="button"
        onClick={onClose}
        className="h-[2.6em] shrink-0 self-start rounded-full bg-gece px-[1.4em] text-[1.4em] font-bold text-white hover:bg-gece-2"
      >
        Anladım
      </button>
    </section>
  )
}
