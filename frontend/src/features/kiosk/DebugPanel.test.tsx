import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { captureStats } from './captureStats'
import { DebugPanel } from './DebugPanel'
import { normalizeGloss, tally, toDebugEntry } from './debugEntries'
import type { RecognizeResponse } from './signApi'

const STATS = captureStats([])
const sign = (gloss: string, confidence: number) => ({ gloss, label_tr: gloss, confidence, icon: 'x' })
const latency = { slr_ms: 3 }

const confident = (gloss: string): RecognizeResponse => ({
  decision: 'confident',
  selected: sign(gloss, 0.9),
  candidates: [],
  latency_ms: latency,
})
const ambiguous = (...glosses: string[]): RecognizeResponse => ({
  decision: 'ambiguous',
  selected: null,
  candidates: glosses.map((g, i) => ({ ...sign(g, 0.4 - i * 0.1), rank: i + 1 })),
  latency_ms: latency,
})

describe('normalizeGloss', () => {
  it('folds Turkish letters the way the vocabulary glosses do', () => {
    expect(normalizeGloss(' cüzdan ')).toBe('CUZDAN')
    expect(normalizeGloss('Işık')).toBe('ISIK')
    expect(normalizeGloss('köprü')).toBe('KOPRU')
    expect(normalizeGloss('Kimlik')).toBe('KIMLIK')
  })
})

describe('tally', () => {
  it('counts Top-1 and Top-3 over labelled captures only', () => {
    const entries = [
      toDebugEntry('cüzdan', STATS, [], confident('CUZDAN')),
      toDebugEntry('kimlik', STATS, [], ambiguous('PARA', 'KIMLIK', 'EV')),
      toDebugEntry('dün', STATS, [], new Error('ağ')),
      toDebugEntry('', STATS, [], confident('EV')),
    ]
    expect(tally(entries)).toEqual({ labelled: 3, top1: 1, top3: 2 })
  })
})

describe('DebugPanel', () => {
  it('shows the accuracy and the last capture warnings', () => {
    const entries = [toDebugEntry('CUZDAN', STATS, [], confident('TELEFON'))]
    render(<DebugPanel entries={entries} label="" onLabelChange={() => {}} onClear={() => {}} />)
    expect(screen.getByText(/Top-1 0%/)).toBeInTheDocument()
    expect(screen.getByRole('alert')).toHaveTextContent('Hiç kare alınamadı')
  })
})
