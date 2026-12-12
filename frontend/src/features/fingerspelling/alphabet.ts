/**
 * TİD fingerspelling: Turkish text → per-word letter signs. The letter cards are cropped
 * from a CC BY-SA 4.0 Wikimedia Commons photo (public/tid-alfabe/ATTRIBUTION.md) and served
 * locally, so this works in Airplane Mode.
 */

const BASE = '/tid-alfabe'

/** The 29 letters of the Turkish alphabet, each with its sign card. */
export const LETTER_FILES: Readonly<Record<string, string>> = {
  A: 'a', B: 'b', C: 'c', Ç: 'c-cedilla', D: 'd', E: 'e', F: 'f', G: 'g', Ğ: 'g-breve',
  H: 'h', I: 'i-dotless', İ: 'i-dot', J: 'j', K: 'k', L: 'l', M: 'm', N: 'n', O: 'o',
  Ö: 'o-umlaut', P: 'p', R: 'r', S: 's', Ş: 's-cedilla', T: 't', U: 'u', Ü: 'u-umlaut',
  V: 'v', Y: 'y', Z: 'z',
}

export interface SpelledLetter {
  /** The letter as signed: Turkish upper case ("i" → "İ", "ı" → "I"). */
  char: string
  /** Sign card URL; null for characters without one (digits, Q/W/X), shown as text instead. */
  src: string | null
}

export interface SpelledWord {
  /** The word as staff wrote it, punctuation included. */
  word: string
  letters: SpelledLetter[]
}

const SIGNABLE = /[\p{L}\p{N}]/u

export function letterSrc(char: string): string | null {
  const file = LETTER_FILES[char]
  return file ? `${BASE}/${file}.webp` : null
}

/** Splits sentences into words and each word into the letters to fingerspell, in order. */
export function spellSentences(sentences: readonly string[]): SpelledWord[] {
  return sentences
    .flatMap((sentence) => sentence.split(/\s+/))
    .map((word) => ({
      word,
      letters: [...word.toLocaleUpperCase('tr-TR')]
        .filter((char) => SIGNABLE.test(char))
        .map((char) => ({ char, src: letterSrc(char) })),
    }))
    .filter((spelled) => spelled.letters.length > 0)
}
