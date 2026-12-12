import { useEffect, useState, type RefObject } from 'react'

import { openCameraSource } from './cameraSource'
import type { CaptureSource } from './captureSource'
import { openReplaySource } from './replaySource'

interface SourceState {
  source: CaptureSource | null
  error?: string
}

function open(replay: string | null, video: HTMLVideoElement | null): Promise<CaptureSource> {
  if (replay !== null) {
    return openReplaySource(replay)
  }
  if (video === null) {
    return Promise.reject(new Error('Kamera görüntüsü hazır değil.'))
  }
  return openCameraSource(video)
}

/** Opens the camera, or the `?replay=` fixture, once; closes it when the page goes away. */
export function useCaptureSource(
  replay: string | null,
  video: RefObject<HTMLVideoElement | null>,
): SourceState {
  const [state, setState] = useState<SourceState>({ source: null })

  useEffect(() => {
    let isActive = true
    let opened: CaptureSource | null = null
    open(replay, video.current)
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
    }
  }, [replay, video])

  return state
}
