import { useCallback, useEffect, useRef, useState } from 'react'

import type { CaptureSource, CapturedFrame } from './captureSource'
import { captureStats, type CaptureStats } from './captureStats'
import { limitFrames } from './landmarkFrames'
import type { LandmarkFrame } from './signApi'

/** Safety stop for a forgotten capture: ~20 s at 30 fps. One sign takes 1–3 s. */
export const MAX_CAPTURE_FRAMES = 600

export interface Capture {
  frames: LandmarkFrame[]
  /** Mean MediaPipe time per frame, for the dashboard. */
  mediapipeMs: number
  /** Frame rate and detection rates of the whole capture, before subsampling (`?debug=1`). */
  stats: CaptureStats
}

function summarize(captured: CapturedFrame[]): Capture {
  const stats = captureStats(captured)
  return {
    frames: limitFrames(captured.map(({ frame }) => frame)),
    mediapipeMs: stats.detectMs,
    stats,
  }
}

/** Push-to-Sign: collects frames between start() and stop(), then hands over one capture. */
export function useSignCapture(source: CaptureSource | null, onComplete: (capture: Capture) => void) {
  const [isCapturing, setIsCapturing] = useState(false)
  const buffer = useRef<CapturedFrame[]>([])
  const stopSource = useRef<(() => void) | null>(null)
  const onCompleteRef = useRef(onComplete)

  useEffect(() => {
    onCompleteRef.current = onComplete
  }, [onComplete])

  const stop = useCallback(() => {
    const stopCurrent = stopSource.current
    if (stopCurrent === null) {
      return
    }
    stopSource.current = null
    stopCurrent()
    setIsCapturing(false)
    const captured = buffer.current
    buffer.current = []
    onCompleteRef.current(summarize(captured))
  }, [])

  const start = useCallback(() => {
    if (source === null || stopSource.current !== null) {
      return
    }
    buffer.current = []
    const handleFrame = (captured: CapturedFrame) => {
      buffer.current = [...buffer.current, captured]
      if (buffer.current.length >= MAX_CAPTURE_FRAMES) {
        stop()
      }
    }
    stopSource.current = source.start(handleFrame, stop)
    setIsCapturing(true)
  }, [source, stop])

  // Leaving the page mid-capture stops the source without submitting anything.
  useEffect(
    () => () => {
      stopSource.current?.()
      stopSource.current = null
    },
    [],
  )

  return { isCapturing, start, stop }
}
