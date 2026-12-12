import type { CapturedFrame } from './captureSource'

/** AUTSL, which PoET learned from, was recorded at 30 fps. */
export const REFERENCE_FPS = 30
export const LOW_FPS = 20
export const MIN_HAND_SHARE = 0.7
export const MIN_POSE_SHARE = 0.9
export const MAX_HAND_GAP = 5

/** What one Push-to-Sign capture looked like to MediaPipe: the live-path diagnosis (`?debug=1`). */
export interface CaptureStats {
  frames: number
  durationS: number
  /** Frames per second actually read; 0 when the source has no clock (replay). */
  fps: number
  detectMs: number
  /** Share of frames, 0–1, in which each part was detected. */
  pose: number
  face: number
  rightHand: number
  leftHand: number
  anyHand: number
  /** Longest run of frames without any hand, between the first and the last frame with one. */
  longestHandGap: number
}

const round = (value: number, digits: number) => Math.round(value * 10 ** digits) / 10 ** digits

function share(captured: CapturedFrame[], has: (c: CapturedFrame) => boolean): number {
  return captured.length === 0 ? 0 : round(captured.filter(has).length / captured.length, 3)
}

function hasHand({ frame }: CapturedFrame): boolean {
  return frame.left_hand.length > 0 || frame.right_hand.length > 0
}

function longestGap(captured: CapturedFrame[]): number {
  const withHand = captured.map(hasHand)
  const first = withHand.indexOf(true)
  const last = withHand.lastIndexOf(true)
  let longest = 0
  let run = 0
  for (let i = first; first >= 0 && i <= last; i += 1) {
    run = withHand[i] ? 0 : run + 1
    longest = Math.max(longest, run)
  }
  return longest
}

export function captureStats(captured: CapturedFrame[]): CaptureStats {
  const times = captured.map((c) => c.atMs).filter((t): t is number => t !== undefined)
  const spanMs = times.length > 1 ? times[times.length - 1] - times[0] : 0
  const totalDetect = captured.reduce((sum, c) => sum + c.detectMs, 0)
  return {
    frames: captured.length,
    durationS: round(spanMs / 1000, 2),
    fps: spanMs > 0 ? round(((times.length - 1) * 1000) / spanMs, 1) : 0,
    detectMs: captured.length > 0 ? round(totalDetect / captured.length, 1) : 0,
    pose: share(captured, (c) => c.frame.pose.length > 0),
    face: share(captured, (c) => c.frame.face.length > 0),
    rightHand: share(captured, (c) => c.frame.right_hand.length > 0),
    leftHand: share(captured, (c) => c.frame.left_hand.length > 0),
    anyHand: share(captured, hasHand),
    longestHandGap: longestGap(captured),
  }
}

const percent = (value: number) => `%${Math.round(value * 100)}`

/** Plain-Turkish warnings for the team testing the kiosk; empty when nothing looks off. */
export function captureWarnings(stats: CaptureStats): string[] {
  if (stats.frames === 0) {
    return ['Hiç kare alınamadı.']
  }
  const warnings: string[] = []
  if (stats.fps > 0 && stats.fps < LOW_FPS) {
    warnings.push(
      `Kare hızı düşük: ${stats.fps} fps (model ${REFERENCE_FPS} fps kayıtlarla eğitildi). ` +
        `MediaPipe kare başına ${stats.detectMs} ms harcıyor.`,
    )
  }
  if (stats.anyHand < MIN_HAND_SHARE) {
    warnings.push(`Eller karelerin yalnızca ${percent(stats.anyHand)} kadarında görüldü: kadraj veya ışık.`)
  }
  if (stats.pose < MIN_POSE_SHARE) {
    warnings.push(`Vücut karelerin yalnızca ${percent(stats.pose)} kadarında görüldü: omuzlar kadrajda olmalı.`)
  }
  if (stats.longestHandGap >= MAX_HAND_GAP) {
    warnings.push(`İşaretin ortasında el ${stats.longestHandGap} kare boyunca kayboldu (hareket bulanıklığı?).`)
  }
  if (stats.rightHand === 0 && stats.leftHand > 0) {
    warnings.push(
      'Yalnızca SOL el görüldü. Sağ elinizle işaret yaptıysanız kamera görüntüyü aynalıyor olabilir ' +
        '(sağ ve sol el yer değiştirir).',
    )
  }
  return warnings
}
