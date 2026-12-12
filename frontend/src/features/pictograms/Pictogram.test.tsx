import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import replyRulesJson from '../../../../data/reply_pictograms.json?raw'
import vocabularyJson from '../../../../data/vocab_ibb.json?raw'
import { Pictogram } from './Pictogram'
import { PICTOGRAMS } from './pictogramMap'

interface VocabularyFile {
  signs: { gloss: string; icon: string }[]
}

interface ReplyRulesFile {
  rules: { icon: string }[]
}

describe('Pictogram', () => {
  it('has a pictogram for every icon in the sign vocabulary', () => {
    const vocabulary = JSON.parse(vocabularyJson) as VocabularyFile

    const missing = vocabulary.signs.filter((sign) => !(sign.icon in PICTOGRAMS))

    expect(missing.map((sign) => `${sign.gloss}:${sign.icon}`)).toEqual([])
  })

  it('has a pictogram for every icon a staff reply can show', () => {
    const replyRules = JSON.parse(replyRulesJson) as ReplyRulesFile

    const missing = replyRules.rules.filter((rule) => !(rule.icon in PICTOGRAMS))

    expect(missing.map((rule) => rule.icon)).toEqual([])
  })

  it('is announced as an image with its Turkish label', () => {
    render(<Pictogram name="wallet" label="Cüzdan" />)

    expect(screen.getByRole('img', { name: 'Cüzdan' })).toBeInTheDocument()
  })

  it('is hidden from screen readers when it only decorates visible text', () => {
    const { container } = render(<Pictogram name="wallet" />)

    expect(screen.queryByRole('img')).not.toBeInTheDocument()
    expect(container.querySelector('svg')).not.toBeNull()
  })

  it('falls back to a generic symbol for an unknown name instead of failing', () => {
    render(<Pictogram name="not_a_real_icon" label="Bilinmiyor" />)

    expect(screen.getByRole('img', { name: 'Bilinmiyor' }).querySelector('svg')).not.toBeNull()
  })
})
