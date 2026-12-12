import { act, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { FingerspellPlayer } from './FingerspellPlayer'

const LETTER_MS = 100
const WORD_PAUSE_MS = 700

const currentWord = () =>
  within(screen.getByRole('list', { name: 'Yanıtın kelimeleri' })).queryByText(
    (_, element) => element?.getAttribute('aria-current') === 'step',
  )?.textContent

function shownLetters(word: string) {
  return within(screen.getByRole('list', { name: `${word} kelimesinin harfleri` }))
    .getAllByRole('listitem')
    .filter((item) => item.querySelector('img, span.bg-ink') !== null)
    .map((item) => item.textContent)
}

describe('FingerspellPlayer', () => {
  beforeEach(() => vi.useFakeTimers())
  afterEach(() => vi.useRealTimers())

  it('signs the words one after another, letter by letter', () => {
    render(<FingerspellPlayer sentences={['Su var.']} letterMs={LETTER_MS} />)

    expect(currentWord()).toBe('Su')
    expect(shownLetters('Su')).toEqual(['S'])
    expect(screen.getByText('Su', { selector: 'p' })).toBeInTheDocument()

    act(() => vi.advanceTimersByTime(LETTER_MS))
    expect(shownLetters('Su')).toEqual(['S', 'U'])

    // The end of a word holds a little longer before the next word comes.
    act(() => vi.advanceTimersByTime(LETTER_MS))
    expect(currentWord()).toBe('Su')
    act(() => vi.advanceTimersByTime(WORD_PAUSE_MS))
    expect(currentWord()).toBe('var.')
    expect(shownLetters('var.')).toEqual(['V'])
  })

  it('offers a replay once the whole reply is signed', () => {
    render(<FingerspellPlayer sentences={['Su']} letterMs={LETTER_MS} />)

    act(() => vi.advanceTimersByTime(LETTER_MS))
    act(() => vi.advanceTimersByTime(LETTER_MS))
    fireEvent.click(screen.getByRole('button', { name: 'Tekrar göster' }))

    expect(shownLetters('Su')).toEqual(['S'])
    expect(screen.getByRole('button', { name: 'Durdur' })).toBeInTheDocument()
  })

  it('pauses and resumes', () => {
    render(<FingerspellPlayer sentences={['Su']} letterMs={LETTER_MS} />)

    fireEvent.click(screen.getByRole('button', { name: 'Durdur' }))
    act(() => vi.advanceTimersByTime(LETTER_MS * 5))
    expect(shownLetters('Su')).toEqual(['S'])

    fireEvent.click(screen.getByRole('button', { name: 'Devam et' }))
    act(() => vi.advanceTimersByTime(LETTER_MS))
    expect(shownLetters('Su')).toEqual(['S', 'U'])
  })

  it('renders nothing when there is nothing to sign', () => {
    const { container } = render(<FingerspellPlayer sentences={['—']} />)

    expect(container).toBeEmptyDOMElement()
  })
})
