import { letterFor, type Letter } from './fingerspell'
import type { SignFrame } from './TidDrawing'

/** A recorded word sign from `public/replay/signs.json` (written by `ml.reply_signs`). */
export type WordSign = { label_tr: string; frames: SignFrame[] }
export type SignBook = Record<string, WordSign>

export type Step =
  | { kind: 'sign'; word: string; gloss: string; sign: WordSign }
  | { kind: 'spell'; word: string; letters: Letter[] }
  | { kind: 'number'; word: string }

const lower = (text: string) => text.toLocaleLowerCase('tr-TR')

/** The word's stem before an apostrophe suffix (“10'da” → “10”), punctuation stripped. */
function clean(raw: string): string {
  return raw.split(/['’]/)[0].replace(/[^\p{L}\p{N}]/gu, '')
}

/** Turkish softens a final p, ç, t, k before a vowel suffix: kimlik → kimliğiniz, kitap → kitabı. */
const SOFT: Record<string, string> = { p: 'b', ç: 'c', t: 'd', k: 'ğ' }

function stems(label: string): string[] {
  const soft = SOFT[label.at(-1) ?? '']
  return soft ? [label, label.slice(0, -1) + soft] : [label]
}

/**
 * The sign for a Turkish word: its label exactly, or the label plus a suffix (“cüzdanınız”).
 * Labels of two letters (“ev”) only match exactly, so “evet” is not read as EV.
 */
export function findSign(word: string, book: SignBook): [string, WordSign] | null {
  const w = lower(word)
  let best: [string, WordSign] | null = null
  for (const [gloss, sign] of Object.entries(book)) {
    const label = lower(sign.label_tr)
    const hit =
      w === label ||
      (label.length >= 3 && stems(label).some((stem) => w.startsWith(stem) && w.length - stem.length <= 6))
    if (hit && (best === null || label.length > lower(best[1].label_tr).length)) {
      best = [gloss, sign]
    }
  }
  return best
}

/** The staff reply as TİD steps: a recorded sign where Elçi has one, else letter by letter. */
export function toSteps(sentences: string[], book: SignBook): Step[] {
  const steps: Step[] = []
  for (const raw of sentences.join(' ').split(/\s+/)) {
    const word = clean(raw)
    if (!word) {
      continue
    }
    if (/^\p{N}+$/u.test(word)) {
      steps.push({ kind: 'number', word })
      continue
    }
    const found = findSign(word, book)
    if (found) {
      steps.push({ kind: 'sign', word, gloss: found[0], sign: found[1] })
      continue
    }
    const letters = [...word].map(letterFor).filter((letter): letter is Letter => letter !== null)
    if (letters.length > 0) {
      steps.push({ kind: 'spell', word, letters })
    }
  }
  return steps
}

/** A square around every point of a recorded sign, so the signer fills the stage. */
export function frameBox(frames: SignFrame[]): { x: number; y: number; w: number; h: number } {
  const points = frames.flatMap((f) => [...f.b.slice(0, 7), ...f.l, ...f.r])
  if (points.length === 0) {
    return { x: 0, y: 0, w: 1, h: 1 }
  }
  const xs = points.map(([x]) => x)
  const ys = points.map(([, y]) => y)
  const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)]
  const side = Math.max(x1 - x0, y1 - y0) * 1.18
  return { x: (x0 + x1) / 2 - side / 2, y: (y0 + y1) / 2 - side / 2, w: side, h: side }
}
