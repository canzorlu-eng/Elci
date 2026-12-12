import { useCallback, useMemo, useRef, useState } from 'react'
import { useSearchParams } from 'react-router'

import { listReplies } from '../replies/replyApi'
import { answerDraft, createDraft } from '../requests/requestApi'
import { DebugPanel } from './DebugPanel'
import { toDebugEntry, type DebugEntry } from './debugEntries'
import { KioskScreen } from './KioskScreen'
import { recognizeSign, type RecognizeResponse } from './signApi'
import { useCaptureSource, type SourceSpec } from './useCaptureSource'
import type { Capture } from './useSignCapture'

const KIOSK_POINT: string = import.meta.env.VITE_KIOSK_POINT ?? 'beyaz_masa_pilot_1'
const REQUESTS = { createDraft, answerDraft }

/**
 * Citizen kiosk: wires the camera (or `?replay=<fixture>`) and the API into the kiosk flow.
 * For the team only: `?debug=1` adds the live-path diagnosis panel, and `?video=1` reads a local
 * video file instead of the camera (`&every=1`: every frame at 30 fps, like the Python path).
 */
export function KioskPage() {
  const [params] = useSearchParams()
  const replay = params.get('replay')
  const isVideoMode = params.get('video') === '1'
  const everyFrame = params.get('every') === '1'
  const isDebug = params.get('debug') === '1' || isVideoMode
  const videoRef = useRef<HTMLVideoElement>(null)
  const [file, setFile] = useState<File | null>(null)
  const [entries, setEntries] = useState<DebugEntry[]>([])
  const [label, setLabel] = useState('')

  const spec = useMemo<SourceSpec>(() => {
    if (replay !== null) {
      return { kind: 'replay', name: replay }
    }
    return isVideoMode ? { kind: 'file', file, everyFrame } : { kind: 'camera' }
  }, [replay, isVideoMode, file, everyFrame])
  const { source, error } = useCaptureSource(spec, videoRef)

  const handleRecognized = useCallback(
    (capture: Capture, outcome: RecognizeResponse | Error) => {
      setEntries((list) => [...list, toDebugEntry(label, capture.stats, capture.frames, outcome)])
    },
    [label],
  )

  const chooseFile = (chosen: File | null) => {
    setFile(chosen)
    // An AUTSL-style name such as cuzdan_signer6_sample12.mp4 fills in the expected sign.
    const gloss = chosen?.name.split('_')[0]
    if (gloss) {
      setLabel(gloss)
    }
  }

  // Mirrored for the citizen's comfort only; landmarks come from the unmirrored stream.
  const preview =
    replay === null ? (
      <>
        {isVideoMode && (
          <input
            type="file"
            accept="video/*"
            aria-label="Video dosyası seç"
            onChange={(event) => chooseFile(event.target.files?.[0] ?? null)}
          />
        )}
        <video
          ref={videoRef}
          muted
          playsInline
          aria-label="Kamera görüntüsü"
          data-ready-file={source !== null && file !== null ? file.name : undefined}
          className={`aspect-4/3 w-full rounded-xl bg-ink object-cover ${isVideoMode ? '' : '-scale-x-100'}`}
        />
      </>
    ) : (
      <p className="rounded-xl border-4 border-dashed border-ink p-8 text-kiosk-sm">
        Kayıt oynatılıyor: <strong>{replay}</strong>
      </p>
    )

  return (
    <main className="kiosk min-h-dvh bg-paper text-ink">
      <header className="border-b-8 border-signal px-10 py-8">
        <p className="text-kiosk-sm font-semibold uppercase tracking-widest">Elçi</p>
        <h1 className="text-kiosk-xl font-black leading-tight">İşaret Dili Masası</h1>
      </header>
      <KioskScreen
        source={source}
        sourceError={error}
        recognize={recognizeSign}
        requests={REQUESTS}
        listReplies={listReplies}
        kioskPoint={KIOSK_POINT}
        preview={preview}
        onRecognized={isDebug ? handleRecognized : undefined}
      />
      {isDebug && (
        <DebugPanel entries={entries} label={label} onLabelChange={setLabel} onClear={() => setEntries([])} />
      )}
    </main>
  )
}
