import { useEffect, useMemo, useState } from 'react'
import { Hand, Pause, Play, RotateCcw } from 'lucide-react'

import { LetterTile } from './LetterTile'
import { SignerFrame } from './TidDrawing'
import { frameBox, toSteps, type SignBook, type Step } from './signReply'

const FRAME_MS = 1000 / 30 // AUTSL clips are 30 fps
const LETTER_MS = 1100
const NUMBER_MS = 1500
const HOLD_MS = 450 // pause between words, so each one reads as its own sign
const SPEEDS = [0.75, 1, 1.5, 2] as const // playback rates offered; 1 is the recording's own pace
const DEFAULT_SPEED = 1.5

let bookPromise: Promise<SignBook> | null = null

/** The recorded word signs; empty (spell everything) when the file is missing. */
function loadBook(): Promise<SignBook> {
  bookPromise ??= fetch('/replay/signs.json')
    .then((response) => (response.ok ? response.json() : { signs: {} }))
    .then((data: { signs?: SignBook }) => data.signs ?? {})
    .catch(() => ({}))
  return bookPromise
}

function useSignBook(): SignBook | null {
  const [book, setBook] = useState<SignBook | null>(null)
  useEffect(() => {
    let live = true
    void loadBook().then((loaded) => live && setBook(loaded))
    return () => {
      live = false
    }
  }, [])
  return book
}

const lengthOf = (step: Step) => (step.kind === 'sign' ? step.sign.frames.length : step.kind === 'spell' ? step.letters.length : 1)
const tickOf = (step: Step) => (step.kind === 'sign' ? FRAME_MS : step.kind === 'spell' ? LETTER_MS : NUMBER_MS)

type Cursor = { step: number; sub: number }

/** Staff reply played back in TİD: recorded signs where Elçi has them, otherwise letter by letter. */
export function ReplySigner({ sentences }: { sentences: string[] }) {
  const book = useSignBook()
  const steps = useMemo(() => (book ? toSteps(sentences, book) : []), [book, sentences])
  const [cursor, setCursor] = useState<Cursor>({ step: 0, sub: 0 })
  const [isPlaying, setIsPlaying] = useState(true)
  const [speed, setSpeed] = useState<number>(DEFAULT_SPEED)
  const isDone = steps.length > 0 && cursor.step >= steps.length
  const step = steps[Math.min(cursor.step, steps.length - 1)] as Step | undefined

  useEffect(() => {
    if (!isPlaying || isDone || step === undefined) {
      return undefined
    }
    const last = cursor.sub >= lengthOf(step) - 1
    const delay = (tickOf(step) + (last ? HOLD_MS : 0)) / speed
    const timer = window.setTimeout(
      () => setCursor(({ step: s, sub }) => (last ? { step: s + 1, sub: 0 } : { step: s, sub: sub + 1 })),
      delay,
    )
    return () => window.clearTimeout(timer)
  }, [cursor, isDone, isPlaying, speed, step])

  const box = useMemo(() => (step?.kind === 'sign' ? frameBox(step.sign.frames) : null), [step])

  const restart = () => {
    setCursor({ step: 0, sub: 0 })
    setIsPlaying(true)
  }
  const jump = (index: number) => {
    setCursor({ step: index, sub: 0 })
    setIsPlaying(true)
  }

  if (book === null) {
    return <p className="elci-pulse text-[1.3em] font-bold text-gri-yazi">İşaretler hazırlanıyor…</p>
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-[0.9em]">
      {/* Takes the height left over, so the words and the speed controls below stay on screen. */}
      <div className="relative flex min-h-[9em] flex-1 items-stretch overflow-hidden rounded-[1.1em] bg-gece text-white" aria-live="off">
        {step && !isDone ? (
          <>
            <div className="flex aspect-square h-full max-w-[55%] shrink-0 items-center justify-center p-[0.6em]">
              {step.kind === 'sign' && box && (
                <SignerFrame frame={step.sign.frames[Math.min(cursor.sub, step.sign.frames.length - 1)]} box={box} />
              )}
              {step.kind === 'spell' && (
                <LetterTile key={`${cursor.step}-${cursor.sub}`} letter={step.letters[cursor.sub]} className="elci-in aspect-square h-full" />
              )}
              {step.kind === 'number' && <span className="text-[6em] font-bold text-sari">{step.word}</span>}
            </div>
            <div className="flex min-w-0 flex-1 flex-col justify-center gap-[0.3em] pr-[1.2em]">
              <p className="text-[0.85em] font-bold tracking-[0.14em] text-white/60 uppercase">
                {step.kind === 'sign' ? 'İşaret' : step.kind === 'spell' ? 'Harf harf' : 'Sayı'}
              </p>
              {step.kind === 'spell' ? (
                <>
                  <p className="text-[2.4em] leading-tight font-bold tracking-[0.04em] break-all">
                    {step.letters.map((letter, i) => (
                      <span key={i} className={i === cursor.sub ? 'text-sari underline decoration-[0.12em] underline-offset-[0.2em]' : i < cursor.sub ? 'text-white' : 'text-white/35'}>
                        {letter.char}
                      </span>
                    ))}
                  </p>
                </>
              ) : (
                <p className="text-[2.4em] leading-tight font-bold break-words hyphens-auto" lang="tr">{step.word}</p>
              )}
            </div>
          </>
        ) : (
          <div className="flex flex-1 flex-col items-center justify-center gap-[0.6em]">
            <p className="text-[2em] font-bold">{steps.length === 0 ? 'Gösterilecek işaret yok.' : 'Yanıt bitti.'}</p>
            {steps.length > 0 && (
              <button type="button" onClick={restart} className="flex h-[2.6em] items-center gap-[0.4em] rounded-full bg-sari px-[1.2em] text-[1.3em] font-bold text-gece">
                <RotateCcw aria-hidden="true" className="size-[1em]" />
                Tekrar izle
              </button>
            )}
          </div>
        )}
      </div>

      <ol className="flex shrink-0 flex-wrap gap-[0.45em]" aria-label="Yanıtın kelimeleri">
        {steps.map((s, i) => (
          <li key={i}>
            <button
              type="button"
              onClick={() => jump(i)}
              aria-current={i === cursor.step && !isDone ? 'step' : undefined}
              className={`flex h-[2.2em] items-center gap-[0.35em] rounded-full px-[0.8em] text-[1.15em] font-bold transition-colors ${
                i === cursor.step && !isDone ? 'bg-sari text-gece' : i < cursor.step ? 'bg-gece-2 text-white' : 'bg-cizgi text-gri-yazi'
              }`}
            >
              {s.kind === 'sign' && <Hand aria-hidden="true" className="size-[0.9em]" />}
              {s.word}
            </button>
          </li>
        ))}
      </ol>

      <div className="flex shrink-0 flex-wrap items-center gap-[0.6em]">
        <button
          type="button"
          onClick={() => (isDone ? restart() : setIsPlaying((p) => !p))}
          aria-label={isPlaying && !isDone ? 'Duraklat' : 'Oynat'}
          className="flex size-[3em] items-center justify-center rounded-full bg-gece text-white hover:bg-gece-2"
        >
          {isPlaying && !isDone ? <Pause aria-hidden="true" className="size-[1.3em]" /> : <Play aria-hidden="true" className="size-[1.3em]" />}
        </button>
        <button type="button" onClick={restart} className="flex h-[2.4em] items-center gap-[0.4em] rounded-full border-[1.5px] border-gri-yazi px-[0.9em] text-[1em] font-bold">
          <RotateCcw aria-hidden="true" className="size-[1em]" />
          Baştan
        </button>
        <div role="group" aria-label="Oynatma hızı" className="flex h-[2.4em] items-center rounded-full border-[1.5px] border-gri-yazi p-[0.2em]">
          {SPEEDS.map((rate) => (
            <button
              key={rate}
              type="button"
              aria-pressed={speed === rate}
              aria-label={`${rate} kat hız`}
              onClick={() => setSpeed(rate)}
              className="h-full rounded-full px-[0.6em] text-[0.9em] font-bold text-gri-yazi tabular-nums aria-pressed:bg-gece aria-pressed:text-white"
            >
              {String(rate).replace('.', ',')}×
            </button>
          ))}
        </div>
        <p className="ml-auto flex items-center gap-[0.35em] text-[0.9em] text-gri-yazi">
          <Hand aria-hidden="true" className="size-[1em]" /> gerçek işaret kaydı · diğerleri harf harf
        </p>
      </div>
    </div>
  )
}
