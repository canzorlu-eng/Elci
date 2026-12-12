import { useEffect, useState } from 'react'

import { spellSentences, type SpelledLetter } from './alphabet'

type Props = {
  sentences: readonly string[]
  /** How long each letter stays up at normal speed. */
  letterMs?: number
}

const SLOW_FACTOR = 1.8
const WORD_PAUSE_MS = 700 // a beat between words, like the pause a signer makes

type Step = { word: number; letter: number }

const BUTTON = 'min-h-16 rounded-xl border-4 border-ink px-6 text-kiosk-sm font-bold hover:bg-ink hover:text-paper'

function LetterCard({ letter, size }: { letter: SpelledLetter; size: 'lg' | 'sm' }) {
  const box = size === 'lg' ? 'w-72 aspect-[9/8]' : 'w-24 aspect-[9/8]'
  if (letter.src === null) {
    // Digits and letters outside the Turkish alphabet have no card: show the character itself.
    return (
      <span
        className={`${box} flex items-center justify-center rounded-xl bg-ink font-black text-paper ${
          size === 'lg' ? 'text-[8rem]' : 'text-kiosk-lg'
        }`}
      >
        {letter.char}
      </span>
    )
  }
  return <img src={letter.src} alt="" draggable={false} className={`${box} rounded-xl object-cover`} />
}

/**
 * The staff reply in Turkish Sign Language fingerspelling: the words come one after another,
 * and each word's letters are signed in order underneath it (TİD manual alphabet).
 */
export function FingerspellPlayer({ sentences, letterMs = 900 }: Props) {
  // Spelled once per reply; the parent keys this component by reply id, so polling can't restart it.
  const [words] = useState(() => spellSentences(sentences))
  const [steps] = useState<Step[]>(() =>
    words.flatMap((spelled, word) => spelled.letters.map((_, letter) => ({ word, letter }))),
  )
  const [step, setStep] = useState(0)
  const [isPaused, setIsPaused] = useState(false)
  const [isSlow, setIsSlow] = useState(false)

  const isDone = step >= steps.length

  useEffect(() => {
    if (isPaused || isDone) {
      return
    }
    const next = steps[step + 1]
    const wordEnds = next !== undefined && next.word !== steps[step].word
    const wait = letterMs * (isSlow ? SLOW_FACTOR : 1) + (wordEnds ? WORD_PAUSE_MS : 0)
    const timer = window.setTimeout(() => setStep((current) => current + 1), wait)
    return () => window.clearTimeout(timer)
  }, [step, steps, isPaused, isDone, isSlow, letterMs])

  if (steps.length === 0) {
    return null
  }

  // When finished, the last word stays on screen fully spelled.
  const shown = steps[Math.min(step, steps.length - 1)]
  const word = words[shown.word]
  const letter = word.letters[shown.letter]

  const replay = () => {
    setStep(0)
    setIsPaused(false)
  }

  return (
    <section aria-labelledby="fingerspell-heading" className="space-y-6 rounded-xl border-4 border-ink bg-paper p-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h3 id="fingerspell-heading" className="text-kiosk-sm font-semibold uppercase tracking-widest">
          İşaret diliyle
        </h3>
        <div className="flex flex-wrap gap-3">
          {isDone ? (
            <button type="button" onClick={replay} className={BUTTON}>
              Tekrar göster
            </button>
          ) : (
            <button type="button" onClick={() => setIsPaused((paused) => !paused)} className={BUTTON}>
              {isPaused ? 'Devam et' : 'Durdur'}
            </button>
          )}
          <button
            type="button"
            aria-pressed={isSlow}
            onClick={() => setIsSlow((slow) => !slow)}
            className={`${BUTTON} aria-pressed:bg-ink aria-pressed:text-paper`}
          >
            Yavaş
          </button>
        </div>
      </div>

      <ol aria-label="Yanıtın kelimeleri" className="flex flex-wrap gap-3">
        {words.map((spelled, index) => {
          const state = isDone || index < shown.word ? 'past' : index === shown.word ? 'current' : 'future'
          return (
            <li
              // Index is part of the key: a reply may repeat a word.
              key={`${index}-${spelled.word}`}
              aria-current={state === 'current' && !isDone ? 'step' : undefined}
              className={`rounded-lg px-4 py-2 text-kiosk-sm font-bold ${
                state === 'current' && !isDone
                  ? 'bg-signal text-paper'
                  : state === 'past'
                    ? 'bg-ink text-paper'
                    : 'border-2 border-ink/25 text-ink/50'
              }`}
            >
              {spelled.word}
            </li>
          )
        })}
      </ol>

      <div className="flex flex-wrap items-start gap-8">
        <figure className="space-y-2">
          <LetterCard letter={letter} size="lg" />
          <figcaption className="text-center text-kiosk-xl leading-none font-black">{letter.char}</figcaption>
        </figure>
        <div className="min-w-0 grow basis-64 space-y-4">
          <p className="text-kiosk-lg leading-tight font-black">{word.word}</p>
          <ol aria-label={`${word.word} kelimesinin harfleri`} className="flex flex-wrap gap-3">
            {word.letters.map((item, index) => {
              const isShown = isDone || index <= shown.letter
              const isCurrent = !isDone && index === shown.letter
              return (
                <li
                  key={`${index}-${item.char}`}
                  aria-current={isCurrent ? 'step' : undefined}
                  className={`space-y-1 rounded-xl p-1 ${isCurrent ? 'ring-4 ring-signal' : ''}`}
                >
                  {isShown ? (
                    <LetterCard letter={item} size="sm" />
                  ) : (
                    <span aria-hidden="true" className="block aspect-[9/8] w-24 rounded-xl border-4 border-dashed border-ink/25" />
                  )}
                  <span className={`block text-center text-kiosk-sm font-bold ${isShown ? '' : 'text-ink/30'}`}>
                    {item.char}
                  </span>
                </li>
              )
            })}
          </ol>
        </div>
      </div>
    </section>
  )
}
