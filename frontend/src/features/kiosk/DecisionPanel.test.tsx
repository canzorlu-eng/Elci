import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { DecisionPanel } from './DecisionPanel'
import type { RecognizeResponse } from './signApi'

const CANDIDATES = [
  { rank: 1, gloss: 'CUZDAN', label_tr: 'Cüzdan', confidence: 0.35, icon: 'wallet' },
  { rank: 2, gloss: 'KIMLIK', label_tr: 'Kimlik', confidence: 0.3, icon: 'id_card' },
  { rank: 3, gloss: 'PARA', label_tr: 'Para', confidence: 0.18, icon: 'money' },
]

const AMBIGUOUS: RecognizeResponse = {
  decision: 'ambiguous',
  selected: null,
  candidates: CANDIDATES,
  latency_ms: { slr_ms: 25 },
}

const CONFIDENT: RecognizeResponse = {
  decision: 'confident',
  selected: { gloss: 'CUZDAN', label_tr: 'Cüzdan', confidence: 0.91, icon: 'wallet' },
  candidates: [],
  latency_ms: { slr_ms: 24 },
}

const REJECTED: RecognizeResponse = {
  decision: 'rejected',
  selected: null,
  candidates: [],
  fallback_options: ['retry_sign', 'text_input', 'remote_interpreter'],
  message_tr: 'İşaret net anlaşılamadı.',
  latency_ms: { slr_ms: 23 },
}

function renderPanel(result: RecognizeResponse) {
  const onSelect = vi.fn()
  const onFallback = vi.fn()
  render(<DecisionPanel result={result} onSelect={onSelect} onFallback={onFallback} />)
  return { onSelect, onFallback }
}

describe('DecisionPanel', () => {
  it('offers exactly three ranked choices when the sign is ambiguous', () => {
    renderPanel(AMBIGUOUS)

    const choices = screen.getAllByRole('button')
    expect(choices).toHaveLength(3)
    expect(choices[0]).toHaveAccessibleName('Cüzdan %35')
    expect(choices[2]).toHaveAccessibleName('Para %18')
  })

  it('reports the chosen candidate', async () => {
    const user = userEvent.setup()
    const { onSelect } = renderPanel(AMBIGUOUS)

    await user.click(screen.getByRole('button', { name: 'Kimlik %30' }))

    expect(onSelect).toHaveBeenCalledWith(CANDIDATES[1])
  })

  it('announces a confident sign without asking', () => {
    renderPanel(CONFIDENT)

    expect(screen.getByRole('status')).toHaveTextContent('Cüzdan')
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
  })

  it('shows the safety net and never offers a guess when rejected', async () => {
    const user = userEvent.setup()
    const { onSelect, onFallback } = renderPanel(REJECTED)

    expect(screen.getByRole('alert')).toHaveTextContent('İşaret net anlaşılamadı.')
    await user.click(screen.getByRole('button', { name: 'Tercüman çağır' }))

    expect(onFallback).toHaveBeenCalledWith('remote_interpreter')
    expect(onSelect).not.toHaveBeenCalled()
    expect(screen.queryByText('Cüzdan')).not.toBeInTheDocument()
  })
})
