import type { HolisticLandmarker } from '@mediapipe/tasks-vision'

import type { CaptureSource, CapturedFrame } from './captureSource'
import { toLandmarkFrame } from './landmarkFrames'

// Served from public/ by `make fetch-models`: nothing is fetched from a CDN (AC-001).
const WASM_DIR = '/mediapipe/wasm'
const MODEL_PATH = '/mediapipe/holistic_landmarker.task'
const CAMERA: MediaTrackConstraints = {
  width: { ideal: 640 },
  height: { ideal: 480 },
  facingMode: 'user',
}
/** Frame step for `?video=…&every=1`: AUTSL's rate, so every frame of an AUTSL clip is read. */
export const VIDEO_STEP_FPS = 30

async function createLandmarker(): Promise<HolisticLandmarker> {
  // Loaded on demand, so the staff and dashboard screens never download the vision runtime.
  const vision = await import('@mediapipe/tasks-vision')
  const fileset = await vision.FilesetResolver.forVisionTasks(WASM_DIR)
  return vision.HolisticLandmarker.createFromOptions(fileset, {
    // Same model, mode and CPU numerics as the training extraction (ml/holistic_video.py).
    baseOptions: { modelAssetPath: MODEL_PATH, delegate: 'CPU' },
    runningMode: 'VIDEO',
  })
}

function cameraErrorMessage(error: unknown): string {
  const name = error instanceof DOMException ? error.name : ''
  if (name === 'NotAllowedError') {
    return 'Kamera izni verilmedi. Lütfen görevliye haber verin.'
  }
  if (name === 'NotFoundError') {
    return 'Kamera bulunamadı. Lütfen görevliye haber verin.'
  }
  return 'Kamera açılamadı. Lütfen görevliye haber verin.'
}

async function openCamera(video: HTMLVideoElement): Promise<MediaStream> {
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ video: CAMERA, audio: false })
    video.srcObject = stream
    await video.play()
    return stream
  } catch (error: unknown) {
    throw new Error(cameraErrorMessage(error))
  }
}

function stopStream(stream: MediaStream): void {
  stream.getTracks().forEach((track) => track.stop())
}

async function loadLandmarker(release: () => void): Promise<HolisticLandmarker> {
  try {
    return await createLandmarker()
  } catch {
    release()
    throw new Error('İşaret modeli yüklenemedi. Lütfen görevliye haber verin.')
  }
}

type OnFrame = (captured: CapturedFrame) => void

/** Read whatever the video shows, as fast as MediaPipe allows: the live kiosk's timing. */
function readLive(video: HTMLVideoElement, landmarker: HolisticLandmarker, onFrame: OnFrame) {
  let isRunning = true
  let frameRequest = 0
  let lastVideoTime = -1
  const step = () => {
    if (video.currentTime !== lastVideoTime) {
      lastVideoTime = video.currentTime
      const startedAt = performance.now() // monotonic, as VIDEO mode requires
      const result = landmarker.detectForVideo(video, startedAt)
      onFrame({ frame: toLandmarkFrame(result), detectMs: performance.now() - startedAt, atMs: startedAt })
    }
    if (isRunning) {
      frameRequest = requestAnimationFrame(step)
    }
  }
  frameRequest = requestAnimationFrame(step)
  return () => {
    isRunning = false
    cancelAnimationFrame(frameRequest)
  }
}

/**
 * Live camera → MediaPipe Holistic → landmark frames. Video frames are read in place by
 * the landmarker and are never copied, stored or sent (KVKK).
 */
export async function openCameraSource(video: HTMLVideoElement): Promise<CaptureSource> {
  const stream = await openCamera(video)
  const landmarker = await loadLandmarker(() => stopStream(stream))
  return {
    start: (onFrame) => readLive(video, landmarker, onFrame),
    close() {
      stopStream(stream)
      video.srcObject = null
      landmarker.close()
    },
  }
}

function seek(video: HTMLVideoElement, time: number): Promise<void> {
  return new Promise((resolve) => {
    video.addEventListener('seeked', () => resolve(), { once: true })
    video.currentTime = time
  })
}

/**
 * A local video file through the same landmarker as the camera (`?video=1`, diagnosis only).
 * Comparing its result with `ml/live_check.py compare` on the same file separates a browser-side
 * bug from camera conditions. The file is read in place and never leaves the browser.
 *
 * - `everyFrame: false` plays the clip in real time, so frames are dropped exactly as live;
 * - `everyFrame: true` seeks through every frame at 30 fps, like the Python extraction.
 */
export async function openVideoFileSource(
  video: HTMLVideoElement,
  file: File,
  { everyFrame }: { everyFrame: boolean },
): Promise<CaptureSource> {
  const url = URL.createObjectURL(file)
  video.srcObject = null
  video.src = url
  await new Promise<void>((resolve, reject) => {
    video.addEventListener('loadeddata', () => resolve(), { once: true })
    video.addEventListener('error', () => reject(new Error('Video açılamadı.')), { once: true })
  })
  const landmarker = await loadLandmarker(() => URL.revokeObjectURL(url))
  let clockMs = 0 // VIDEO mode needs timestamps that keep increasing across captures

  return {
    start(onFrame, onEnd) {
      let isRunning = true
      if (everyFrame) {
        video.pause()
        const stepThrough = async () => {
          for (let i = 0; isRunning && (i + 0.5) / VIDEO_STEP_FPS < video.duration; i += 1) {
            await seek(video, (i + 0.5) / VIDEO_STEP_FPS)
            clockMs += 1000 / VIDEO_STEP_FPS
            const startedAt = performance.now()
            const result = landmarker.detectForVideo(video, clockMs)
            onFrame({ frame: toLandmarkFrame(result), detectMs: performance.now() - startedAt, atMs: clockMs })
          }
          if (isRunning) {
            onEnd()
          }
        }
        void stepThrough()
        return () => {
          isRunning = false
        }
      }
      video.currentTime = 0
      const stopReading = readLive(video, landmarker, onFrame)
      const handleEnded = () => onEnd()
      video.addEventListener('ended', handleEnded, { once: true })
      void video.play()
      return () => {
        stopReading()
        video.removeEventListener('ended', handleEnded)
        video.pause()
      }
    },
    close() {
      video.pause()
      video.removeAttribute('src')
      URL.revokeObjectURL(url)
      landmarker.close()
    },
  }
}
