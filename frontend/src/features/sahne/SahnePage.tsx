import { Fragment, useEffect, useMemo, useRef, useState } from 'react'
import { Check, Hand, Plane, ShieldCheck, Wifi } from 'lucide-react'
import { useSearchParams } from 'react-router'

import { recognizeSign } from '../kiosk/signApi'
import { useCaptureSource, type SourceSpec } from '../kiosk/useCaptureSource'
import { listReplies, sendSpeech, sendText } from '../replies/replyApi'
import { answerDraft, approveRequest, createDraft, listRequests } from '../requests/requestApi'
import { startMicRecording } from '../staff/recorder'
import { AlphabetSheet } from './AlphabetSheet'
import { SahneKiosk, type Stage } from './SahneKiosk'
import { SahneStaff } from './SahneStaff'

const KIOSK_POINT: string = import.meta.env.VITE_KIOSK_POINT ?? 'beyaz_masa_pilot_1'
const REQUESTS = { createDraft, answerDraft }
const STAFF_API = { listRequests, approveRequest }
const REPLIES = { startRecording: startMicRecording, sendSpeech, sendText }
const POLL_MS = 2000 // D11: short REST polling, no WebSockets
const STEPS = ['İşaret et', 'Onayla', 'Görevli inceler', 'Yanıtı gör']

/** Follows the browser's connection state, so the badge flips when Wi-Fi goes off on stage. */
function useOnline(): boolean {
  const [isOnline, setIsOnline] = useState(() => navigator.onLine)
  useEffect(() => {
    const update = () => setIsOnline(navigator.onLine)
    window.addEventListener('online', update)
    window.addEventListener('offline', update)
    return () => {
      window.removeEventListener('online', update)
      window.removeEventListener('offline', update)
    }
  }, [])
  return isOnline
}

/**
 * Stage mode: the citizen kiosk and the staff desk side by side on one screen, so the jury
 * sees a confirmed request land on the staff side without switching windows.
 * `?replay=<fixture>` plays recorded landmarks instead of the camera (rehearsal / backup).
 */
/** `/sahne?alfabe` shows the TİD letter sheet instead of the stage. */
export function SahnePage() {
  const [params] = useSearchParams()
  return params.has('alfabe') ? <AlphabetSheet /> : <SahneStage />
}

function SahneStage() {
  const [params] = useSearchParams()
  const replay = params.get('replay')
  // `?esik=0.7`: move the hands-down rest line on site without a rebuild (default 0.85).
  const esik = Number.parseFloat(params.get('esik') ?? '')
  const restDepth = Number.isFinite(esik) && esik > 0 ? esik : undefined
  const video = useRef<HTMLVideoElement>(null)
  const spec = useMemo<SourceSpec>(() => (replay !== null ? { kind: 'replay', name: replay } : { kind: 'camera' }), [replay])
  const { source, error } = useCaptureSource(spec, video)
  const [stage, setStage] = useState<Stage>(1)
  const [latency, setLatency] = useState<number | null>(null)
  const isOnline = useOnline()

  return (
    <main
      className="sahne flex h-dvh min-h-[600px] flex-col overflow-hidden bg-gece font-elci text-white"
      // One unit drives the whole stage: laptop, projector and tablet keep the same proportions.
      style={{ fontSize: 'clamp(11px, min(1.75vh, 1.15vw), 22px)' }}
    >
      <header className="flex h-[4.5em] shrink-0 items-center justify-between gap-[1em] border-b border-white/10 px-[1.75em]">
        <div className="flex min-w-0 items-center gap-[1em]">
          <span className="flex size-[2.75em] shrink-0 items-center justify-center rounded-full bg-sari" aria-hidden="true">
            <Hand className="size-[1.6em] text-gece" strokeWidth={2.25} />
          </span>
          <h1 className="text-[1.9em] leading-none font-bold tracking-tight">Elçi</h1>
          <span className="h-[1.75em] w-px bg-white/20" aria-hidden="true" />
          <p className="truncate text-[1.1em] text-white/80">Beyaz Masa · İşaret Dili Masası</p>
        </div>
        <div className="flex shrink-0 items-center gap-[0.6em] text-[1.05em]">
          {isOnline ? (
            <p className="flex h-[2.4em] items-center gap-[0.5em] rounded-full bg-white/10 px-[1em] text-white/85">
              <Wifi aria-hidden="true" className="size-[1.2em]" />
              Elçi internete ihtiyaç duymaz
            </p>
          ) : (
            <p role="status" className="elci-in flex h-[2.4em] items-center gap-[0.5em] rounded-full border-2 border-sari bg-sari/15 px-[1em] font-bold text-sari">
              <Plane aria-hidden="true" className="size-[1.2em]" />
              İnternet yok · her şey bu cihazda
            </p>
          )}
          <p className="flex h-[2.4em] items-center gap-[0.5em] rounded-full bg-white/10 px-[1em] text-white/85">
            <ShieldCheck aria-hidden="true" className="size-[1.2em]" />
            Video kaydedilmez
          </p>
          {latency !== null && (
            <p className="flex h-[2.4em] items-center gap-[0.4em] rounded-full bg-white/10 px-[1em] text-white/85">
              Son tanıma <strong className="text-white tabular-nums">{Math.round(latency)} ms</strong>
            </p>
          )}
        </div>
      </header>

      <nav aria-label="Adımlar" className="flex h-[4em] shrink-0 items-center justify-center gap-[0.75em]">
        <ol className="flex items-center gap-[0.75em]">
          {STEPS.map((label, i) => {
            const n = i + 1
            const isActive = n === stage
            const isDone = n < stage
            return (
              <Fragment key={label}>
                {i > 0 && <li aria-hidden="true" className={`h-[2px] w-[4em] ${n <= stage ? 'bg-sari' : 'bg-white/20'}`} />}
                <li aria-current={isActive ? 'step' : undefined} className="flex items-center gap-[0.6em]">
                  <span
                    className={`flex size-[2.1em] items-center justify-center rounded-full text-[1em] font-bold transition-colors ${
                      isActive ? 'bg-sari text-gece' : isDone ? 'border-2 border-sari text-sari' : 'border-2 border-white/30 text-white/55'
                    }`}
                  >
                    {isDone ? <Check aria-hidden="true" className="size-[1.1em]" /> : n}
                  </span>
                  <span className={`text-[1.1em] ${isActive ? 'font-bold text-white' : isDone ? 'text-sari' : 'text-white/55'}`}>{label}</span>
                </li>
              </Fragment>
            )
          })}
        </ol>
      </nav>

      <div className="flex min-h-0 flex-1 gap-[1.25em] px-[1.5em] pb-[1.5em]">
        <SahneKiosk
          source={source}
          sourceError={error}
          video={video}
          replayName={replay}
          recognize={recognizeSign}
          requests={REQUESTS}
          listReplies={listReplies}
          kioskPoint={KIOSK_POINT}
          replyPollMs={POLL_MS}
          onStage={setStage}
          onLatency={setLatency}
          restDepth={restDepth}
        />
        <SahneStaff api={STAFF_API} replies={REPLIES} pollMs={POLL_MS} />
      </div>
    </main>
  )
}
