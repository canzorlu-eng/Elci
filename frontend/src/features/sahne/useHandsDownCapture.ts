import { useCallback, useEffect, useRef, useState } from 'react'

import type { CaptureSource, CapturedFrame } from '../kiosk/captureSource'
import { captureStats } from '../kiosk/captureStats'
import { limitFrames } from '../kiosk/landmarkFrames'
import type { Capture } from '../kiosk/useSignCapture'
import { createSegmenter, type Segmenter } from './signSegmenter'

type Options = {
  /** Width / height of the landmark image, read when listening starts. */
  aspect: () => number
  /** Rest line override (`?esik=`), in shoulder widths below the shoulders. */
  restDepth?: number
  /** While true (an ambiguous sign awaits the citizen's choice) frames are ignored. */
  paused: boolean
}

function summarize(captured: CapturedFrame[]): Capture {
  const stats = captureStats(captured)
  return { frames: limitFrames(captured.map(({ frame }) => frame)), mediapipeMs: stats.detectMs, stats }
}

/**
 * Hands-down capture: one Başlat starts listening; every raise-sign-lower of the hands is
 * handed over as its own capture (one sign each, D2), until Durdur. Frames stay in the browser
 * and only landmark coordinates are posted, exactly as with Push-to-Sign.
 */
export function useHandsDownCapture(
  source: CaptureSource | null,
  onCapture: (capture: Capture) => void,
  { aspect, restDepth, paused }: Options,
) {
  const [isListening, setIsListening] = useState(false)
  const [isSigning, setIsSigning] = useState(false)
  const stopSource = useRef<(() => void) | null>(null)
  const segmenter = useRef<Segmenter | null>(null)
  const onCaptureRef = useRef(onCapture)
  const pausedRef = useRef(paused)

  useEffect(() => {
    onCaptureRef.current = onCapture
  }, [onCapture])

  useEffect(() => {
    if (pausedRef.current && !paused) {
      segmenter.current?.reset() // start the next sign fresh after the citizen's choice
    }
    pausedRef.current = paused
  }, [paused])

  /** Stop listening; a sign still in progress is sent unless `discard`. */
  const stop = useCallback((discard = false) => {
    const stopCurrent = stopSource.current
    if (stopCurrent === null) {
      return
    }
    stopSource.current = null
    stopCurrent()
    const tail = segmenter.current?.flush()
    setIsListening(false)
    setIsSigning(false)
    if (tail && !discard && !pausedRef.current) {
      onCaptureRef.current(summarize(tail))
    }
  }, [])

  const start = useCallback(() => {
    if (source === null || stopSource.current !== null) {
      return
    }
    const current = createSegmenter({ aspect: aspect(), ...(restDepth !== undefined && { restDepth }) })
    segmenter.current = current
    let phase = 'rest'
    stopSource.current = source.start(
      (captured) => {
        if (pausedRef.current) {
          return
        }
        const step = current.push(captured)
        if (step.phase !== phase) {
          phase = step.phase
          setIsSigning(phase === 'signing')
        }
        if (step.segment) {
          onCaptureRef.current(summarize(step.segment))
        }
      },
      () => stop(),
    )
    setIsListening(true)
  }, [aspect, restDepth, source, stop])

  // Leaving the page stops the source without sending anything.
  useEffect(
    () => () => {
      stopSource.current?.()
      stopSource.current = null
    },
    [],
  )

  return { isListening, isSigning, start, stop }
}
