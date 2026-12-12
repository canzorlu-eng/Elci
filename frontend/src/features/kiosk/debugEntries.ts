import type { CaptureStats } from './captureStats'
import type { LandmarkFrame, RecognizeResponse } from './signApi'

/** One capture as the team tested it: what was meant, what MediaPipe saw, what the API said. */
export interface DebugEntry {
  /** The sign the tester meant, as a gloss (e.g. CUZDAN); empty if not given. */
  label: string
  stats: CaptureStats
  decision: RecognizeResponse['decision'] | 'error'
  /** Glosses shown to the citizen, best first (one if confident, three if ambiguous). */
  shown: string[]
  confidence: number | null
  frames: LandmarkFrame[]
}

export const SESSION_KIND = 'elci_capture_session'

export function toDebugEntry(
  label: string,
  stats: CaptureStats,
  frames: LandmarkFrame[],
  outcome: RecognizeResponse | Error,
): DebugEntry {
  const base = { label: normalizeGloss(label), stats, frames }
  if (outcome instanceof Error) {
    return { ...base, decision: 'error', shown: [], confidence: null }
  }
  if (outcome.decision === 'confident') {
    const { gloss, confidence } = outcome.selected
    return { ...base, decision: 'confident', shown: [gloss], confidence }
  }
  const shown = outcome.candidates.map((c) => c.gloss)
  return { ...base, decision: outcome.decision, shown, confidence: outcome.candidates[0]?.confidence ?? null }
}

/** Same rule as data/vocab_ibb.json glosses: ASCII upper case, Turkish letters folded. */
export function normalizeGloss(text: string): string {
  const folded: Record<string, string> = { ç: 'C', ğ: 'G', ı: 'I', i: 'I', ö: 'O', ş: 'S', ü: 'U' }
  return text
    .trim()
    .toLocaleLowerCase('tr')
    .replace(/[çğıiöşü]/g, (letter) => folded[letter])
    .toUpperCase()
}

export interface Tally {
  labelled: number
  top1: number
  top3: number
}

/** Top-1 counts the first gloss shown; Top-3 counts any shown gloss (Top-3 only exists if ambiguous). */
export function tally(entries: DebugEntry[]): Tally {
  const labelled = entries.filter((e) => e.label !== '')
  return {
    labelled: labelled.length,
    top1: labelled.filter((e) => e.shown[0] === e.label).length,
    top3: labelled.filter((e) => e.shown.includes(e.label)).length,
  }
}
