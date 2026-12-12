import { describe, expect, it } from 'vitest'

import { LETTER_FILES, spellSentences } from './alphabet'

describe('spellSentences', () => {
  it('splits sentences into words and Turkish upper-case letters', () => {
    const words = spellSentences(['Bölgenizde arıza var.'])

    expect(words.map((w) => w.word)).toEqual(['Bölgenizde', 'arıza', 'var.'])
    expect(words[1].letters.map((l) => l.char)).toEqual(['A', 'R', 'I', 'Z', 'A'])
    expect(words[2].letters.map((l) => l.char)).toEqual(['V', 'A', 'R']) // punctuation is not signed
  })

  it('keeps dotted and dotless i apart', () => {
    const [word] = spellSentences(['için ılık'])

    expect(word.letters.map((l) => l.char)).toEqual(['İ', 'Ç', 'İ', 'N'])
    expect(word.letters[0].src).toBe('/tid-alfabe/i-dot.webp')
    expect(spellSentences(['ılık'])[0].letters[0].src).toBe('/tid-alfabe/i-dotless.webp')
  })

  it('shows digits as text, with no sign card', () => {
    const [word] = spellSentences(["6'ya"])

    expect(word.letters).toEqual([
      { char: '6', src: null },
      { char: 'Y', src: '/tid-alfabe/y.webp' },
      { char: 'A', src: '/tid-alfabe/a.webp' },
    ])
  })

  it('drops tokens with nothing to sign', () => {
    expect(spellSentences(['Tamam — teşekkürler !'])).toHaveLength(2)
  })

  it('covers all 29 letters of the Turkish alphabet', () => {
    expect(Object.keys(LETTER_FILES).sort((a, b) => a.localeCompare(b, 'tr'))).toEqual(
      [...'ABCÇDEFGĞHIİJKLMNOÖPRSŞTUÜVYZ'],
    )
  })
})
