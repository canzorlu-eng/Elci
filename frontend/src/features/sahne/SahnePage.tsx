import { Fragment, useMemo, useRef, useState } from 'react'
import { Check } from 'lucide-react'
import { useSearchParams } from 'react-router'

import { recognizeSign } from '../kiosk/signApi'
import { useCaptureSource, type SourceSpec } from '../kiosk/useCaptureSource'
import { listReplies } from '../replies/replyApi'
import { answerDraft, createDraft } from '../requests/requestApi'
import { AlphabetSheet } from './AlphabetSheet'
import { SahneKiosk, type Stage } from './SahneKiosk'
import { BADGE, SahneHeader } from './SahneHeader'
import { STAGE_FONT } from './SahneShell'

const KIOSK_POINT: string = import.meta.env.VITE_KIOSK_POINT ?? 'beyaz_masa_pilot_1'
const REQUESTS = { createDraft, answerDraft }
const POLL_MS = 2000 // D11: short REST polling, no WebSockets
const STEPS = ['İşaret et', 'Onayla', 'Görevli inceler', 'Yanıtı gör']

/**
 * Stage mode: the citizen kiosk on its own screen; staff answer from `/staff` on another
 * device, and the request reaches them through the same REST polling (D11).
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

  return (
    <main
      className="sahne flex h-dvh min-h-[600px] flex-col overflow-hidden bg-gece font-elci text-white"
      style={{ fontSize: STAGE_FONT }}
    >
      <SahneHeader title="Beyaz Masa · İşaret Dili Masası">
        {latency !== null && (
          <p className={BADGE}>
            Son tanıma <strong className="text-white tabular-nums">{Math.round(latency)} ms</strong>
          </p>
        )}
      </SahneHeader>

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
      </div>
    </main>
  )
}
