import { useEffect, useState, type RefObject } from 'react'

import { openCameraSource, openVideoFileSource } from './cameraSource'
import type { CaptureSource } from './captureSource'
import { openReplaySource } from './replaySource'

/** Where frames come from: the camera, a `?replay=` fixture, or a `?video=1` file (diagnosis). */
export type SourceSpec =
  | { kind: 'camera' }
  | { kind: 'replay'; name: string }
  | { kind: 'file'; file: File | null; everyFrame: boolean }

interface SourceState {
  source: CaptureSource | null
  error?: string
}

function open(spec: SourceSpec, video: HTMLVideoElement | null): Promise<CaptureSource> | null {
  if (spec.kind === 'replay') {
    return openReplaySource(spec.name)
  }
  if (spec.kind === 'file' && spec.file === null) {
    return null // nothing chosen yet
  }
  if (video === null) {
    return Promise.reject(new Error('Kamera görüntüsü hazır değil.'))
  }
  if (spec.kind === 'file' && spec.file !== null) {
    return openVideoFileSource(video, spec.file, { everyFrame: spec.everyFrame })
  }
  return openCameraSource(video)
}

/** Opens the source once per spec; closes it when the spec changes or the page goes away. */
export function useCaptureSource(
  spec: SourceSpec,
  video: RefObject<HTMLVideoElement | null>,
): SourceState {
  const [state, setState] = useState<SourceState>({ source: null })

  useEffect(() => {
    let isActive = true
    let opened: CaptureSource | null = null
    const pending = open(spec, video.current)
    if (pending === null) {
      return undefined
    }
    pending
      .then((source) => {
        if (!isActive) {
          source.close()
          return
        }
        opened = source
        setState({ source })
      })
      .catch((error: unknown) => {
        if (isActive) {
          const message = error instanceof Error ? error.message : 'Kamera açılamadı.'
          setState({ source: null, error: message })
        }
      })
    return () => {
      isActive = false
      opened?.close()
      setState({ source: null })
    }
  }, [spec, video])

  return state
}
