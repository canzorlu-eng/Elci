import { useRef } from 'react'
import { useSearchParams } from 'react-router'

import { listReplies } from '../replies/replyApi'
import { answerDraft, createDraft } from '../requests/requestApi'
import { KioskScreen } from './KioskScreen'
import { recognizeSign } from './signApi'
import { useCaptureSource } from './useCaptureSource'

const KIOSK_POINT: string = import.meta.env.VITE_KIOSK_POINT ?? 'beyaz_masa_pilot_1'
const REQUESTS = { createDraft, answerDraft }

/** Citizen kiosk: wires the camera (or `?replay=<fixture>`) and the API into the kiosk flow. */
export function KioskPage() {
  const [params] = useSearchParams()
  const replay = params.get('replay')
  const videoRef = useRef<HTMLVideoElement>(null)
  const { source, error } = useCaptureSource(replay, videoRef)

  // Mirrored for the citizen's comfort only; landmarks come from the unmirrored stream.
  const preview =
    replay === null ? (
      <video
        ref={videoRef}
        muted
        playsInline
        aria-label="Kamera görüntüsü"
        className="aspect-4/3 w-full -scale-x-100 rounded-xl bg-ink object-cover"
      />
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
      />
    </main>
  )
}
