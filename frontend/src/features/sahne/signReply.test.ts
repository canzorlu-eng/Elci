import { describe, expect, it } from 'vitest'

import { findSign, toSteps, type SignBook } from './signReply'

const sign = (label_tr: string) => ({ label_tr, frames: [] })
const BOOK: SignBook = { KIMLIK: sign('Kimlik'), EV: sign('Ev'), HASTA: sign('Hasta'), HASTANE: sign('Hastane'), YARIN: sign('Yarın') }

describe('findSign', () => {
  it('matches a label with Turkish suffixes, including the softened k', () => {
    expect(findSign('Kimliğinizle', BOOK)?.[0]).toBe('KIMLIK')
    expect(findSign('yarın', BOOK)?.[0]).toBe('YARIN')
  })

  it('prefers the longest label and keeps two-letter labels exact', () => {
    expect(findSign('hastaneye', BOOK)?.[0]).toBe('HASTANE')
    expect(findSign('evet', BOOK)).toBeNull()
    expect(findSign('ev', BOOK)?.[0]).toBe('EV')
  })
})

describe('toSteps', () => {
  it('signs known words, spells the rest and shows numbers', () => {
    const steps = toSteps(["Kimliğiniz bulundu.", "Yarın 10'da gelin."], BOOK)

    expect(steps.map((s) => s.kind)).toEqual(['sign', 'spell', 'sign', 'number', 'spell'])
    const spelled = steps[1]
    expect(spelled.kind === 'spell' && spelled.letters.map((l) => l.char).join('')).toBe('BULUNDU')
  })
})
