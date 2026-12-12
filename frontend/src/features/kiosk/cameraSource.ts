import type { HolisticLandmarker } from '@mediapipe/tasks-vision'

import type { CaptureSource } from './captureSource'
import { toLandmarkFrame } from './landmarkFrames'

// Served from public/ by `make fetch-models`: nothing is fetched from a CDN (AC-001).
const WASM_DIR = '/mediapipe/wasm'
const MODEL_PATH = '/mediapipe/holistic_landmarker.task'
const CAMERA: MediaTrackConstraints = {
  width: { ideal: 640 },
  height: { ideal: 480 },
  facingMode: 'user',
}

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

/**
 * Live camera → MediaPipe Holistic → landmark frames. Video frames are read in place by
 * the landmarker and are never copied, stored or sent (KVKK).
 */
export async function openCameraSource(video: HTMLVideoElement): Promise<CaptureSource> {
  const stream = await openCamera(video)
  let landmarker: HolisticLandmarker
  try {
    landmarker = await createLandmarker()
  } catch {
    stopStream(stream)
    throw new Error('İşaret modeli yüklenemedi. Lütfen görevliye haber verin.')
  }

  return {
    start(onFrame) {
      let isRunning = true
      let frameRequest = 0
      let lastVideoTime = -1
      const step = () => {
        if (video.currentTime !== lastVideoTime) {
          lastVideoTime = video.currentTime
          const startedAt = performance.now() // monotonic, as VIDEO mode requires
          const result = landmarker.detectForVideo(video, startedAt)
          onFrame({ frame: toLandmarkFrame(result), detectMs: performance.now() - startedAt })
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
    },
    close() {
      stopStream(stream)
      video.srcObject = null
      landmarker.close()
    },
  }
}
