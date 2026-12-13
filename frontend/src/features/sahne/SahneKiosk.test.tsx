import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createRef } from 'react'
import { describe, expect, it, vi } from 'vitest'

import type { CaptureSource, CapturedFrame } from '../kiosk/captureSource'
import type { LandmarkFrame, RecognizeResponse } from '../kiosk/signApi'
import { REPLY, REQUEST } from '../replies/fixtures'
import type { Draft, ServiceRequest } from '../requests/requestApi'
import { SahneKiosk, type Stage } from './SahneKiosk'

const HAND_FRAME: LandmarkFrame = {
  pose: [],
  face: [],
  left_hand: [],
  right_hand: Array.from({ length: 21 }, () => [0.5, 0.5]),
}

const latency = { slr_ms: 163 }

const CONFIDENT: RecognizeResponse = {
  decision: 'confident',
  selected: { gloss: 'CUZDAN', label_tr: 'Cüzdan', confidence: 0.93, icon: 'wallet' },
  candidates: [],
  latency_ms: latency,
}

const AMBIGUOUS: RecognizeResponse = {
  decision: 'ambiguous',
  selected: null,
  candidates: [
    { rank: 1, gloss: 'KIMLIK', label_tr: 'Kimlik', confidence: 0.41, icon: 'id_card' },
    { rank: 2, gloss: 'ANAHTAR', label_tr: 'Anahtar', confidence: 0.33, icon: 'key' },
    { rank: 3, gloss: 'PARA', label_tr: 'Para', confidence: 0.18, icon: 'money' },
  ],
  latency_ms: latency,
}

const REJECTED: RecognizeResponse = {
  decision: 'rejected',
  selected: null,
  candidates: [],
  fallback_options: ['retry_sign', 'text_input', 'remote_interpreter'],
  message_tr: 'İşaret net anlaşılamadı.',
  latency_ms: latency,
}

function fakeSource(): CaptureSource {
  return {
    start(onFrame: (captured: CapturedFrame) => void) {
      onFrame({ frame: HAND_FRAME, detectMs: 30 })
      return () => {}
    },
    close() {},
  }
}

/** A body at the kiosk: shoulders at y 0.4, 0.2 wide; one hand's wrist at `wristY`, or none. */
function body(wristY: number | null): LandmarkFrame {
  const pose = Array.from({ length: 33 }, () => [0.5, 0.5])
  pose[11] = [0.6, 0.4]
  pose[12] = [0.4, 0.4]
  const hand = wristY === null ? [] : Array.from({ length: 21 }, () => [0.5, wristY])
  return { pose, face: [], left_hand: [], right_hand: hand }
}

/** Rest → raise and sign → lower, twice: two signs without touching the screen. */
function signingSource(): CaptureSource {
  const rest = Array.from({ length: 10 }, () => body(0.8))
  const sign = Array.from({ length: 20 }, () => body(0.45))
  const frames = [...rest, ...sign, ...rest, ...sign, ...rest]
  return {
    start(onFrame: (captured: CapturedFrame) => void) {
      frames.forEach((frame) => onFrame({ frame, detectMs: 20 }))
      return () => {}
    },
    close() {},
  }
}

function setupWith(source: CaptureSource, ...responses: RecognizeResponse[]) {
  const queue = [...responses]
  const recognize = vi.fn(async () => queue.shift() ?? CONFIDENT)
  const requests = {
    createDraft: vi.fn(async (): Promise<Draft> => ({
      request_id: REQUEST,
      status: 'DRAFT' as const,
      citizen_confirmation: { question_tr: 'Cüzdan kayboldu. Doğru mu?', pictograms: ['wallet'] },
    })),
    answerDraft: vi.fn(async () => ({}) as ServiceRequest),
  }
  const listReplies = vi.fn(async () => [REPLY])
  const stages: Stage[] = []
  const onLatency = vi.fn()
  render(
    <SahneKiosk
      source={source}
      video={createRef<HTMLVideoElement>()}
      recognize={recognize}
      requests={requests}
      listReplies={listReplies}
      kioskPoint="pilot_1"
      replyPollMs={50}
      onStage={(stage) => stages.push(stage)}
      onLatency={onLatency}
    />,
  )
  return { recognize, requests, stages, onLatency, user: userEvent.setup() }
}

const setup = (...responses: RecognizeResponse[]) => setupWith(fakeSource(), ...responses)

async function signOnce(user: ReturnType<typeof userEvent.setup>) {
  const manual = screen.getByRole('button', { name: 'Bitir düğmesiyle' })
  if (manual.getAttribute('aria-pressed') !== 'true') {
    await user.click(manual)
  }
  await user.click(screen.getByRole('button', { name: /^(Başlat|Sıradaki işaret)$/ }))
  await user.click(screen.getByRole('button', { name: 'Bitir' }))
}

const tray = () => screen.getByRole('list', { name: 'Seçilen işaretler' })

describe('SahneKiosk', () => {
  it('splits signs when the hands go down, without Bitir', async () => {
    const { recognize, user } = setupWith(signingSource(), CONFIDENT, CONFIDENT)

    await user.click(screen.getByRole('button', { name: 'Başlat' }))

    await vi.waitFor(() => expect(recognize).toHaveBeenCalledTimes(2))
    expect(await within(tray()).findAllByText('Cüzdan')).toHaveLength(2)
    expect(screen.getByRole('button', { name: 'Durdur' })).toBeEnabled()
  })

  it('adds a confident sign to the sentence strip and reports the latency', async () => {
    const { onLatency, user } = setup(CONFIDENT)

    await signOnce(user)

    expect(await screen.findByText('Anlaşıldı')).toBeInTheDocument()
    expect(within(tray()).getByText('Cüzdan')).toBeInTheDocument()
    expect(screen.getByText('Emin · %93')).toBeInTheDocument()
    expect(onLatency).toHaveBeenCalledWith(163)
  })

  it('asks instead of guessing when unsure, and adds the chosen sign', async () => {
    const { user } = setup(AMBIGUOUS)

    await signOnce(user)
    expect(await screen.findByRole('heading', { name: 'Hangisini demek istediniz?' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Talebi gönder' })).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /Kimlik/ }))

    expect(within(tray()).getByText('Kimlik')).toBeInTheDocument()
    expect(screen.getByText('Eklendi: Kimlik')).toBeInTheDocument()
  })

  it('offers a way out instead of a guess when the sign is not understood', async () => {
    const { user } = setup(REJECTED)

    await signOnce(user)

    expect(await screen.findByRole('alert')).toHaveTextContent('Bu işareti anlayamadım.')
    expect(within(tray()).queryAllByRole('listitem')).toHaveLength(1) // only the hint
    await user.click(screen.getByRole('button', { name: 'Tekrar dene' }))
    expect(screen.getByRole('button', { name: 'Başlat' })).toBeEnabled()
  })

  it('sends nothing to staff until the citizen says yes, then shows the reply', async () => {
    const { requests, stages, user } = setup(CONFIDENT)

    await signOnce(user)
    await user.click(await screen.findByRole('button', { name: 'Talebi gönder' }))

    expect(await screen.findByText('Cüzdan kayboldu. Doğru mu?')).toBeInTheDocument()
    expect(requests.answerDraft).not.toHaveBeenCalled()
    expect(stages.at(-1)).toBe(2)

    await user.click(screen.getByRole('button', { name: 'Evet, doğru' }))

    expect(requests.answerDraft).toHaveBeenCalledWith(REQUEST, true)
    // The reply opens in sign language; text and pictures are one tap away.
    expect(await screen.findByRole('button', { name: /İşaret dili/ })).toHaveAttribute('aria-pressed', 'true')
    await user.click(screen.getByRole('button', { name: 'Yazı ve resim' }))
    expect(screen.getByText('Bölgenizde arıza var.')).toBeInTheDocument()
    expect(stages).toContain(3)
    expect(stages.at(-1)).toBe(4)

    await user.click(screen.getByRole('button', { name: 'Anladım' }))
    expect(stages.at(-1)).toBe(1)
    expect(within(tray()).getByText('İşaret yaptıkça kelimeler buraya dizilir.')).toBeInTheDocument()
  })

  it('offers other readings when unsure and drafts the one the citizen picks', async () => {
    const { requests, user } = setup(CONFIDENT)
    requests.createDraft.mockResolvedValueOnce({
      request_id: REQUEST,
      status: 'DRAFT' as const,
      citizen_confirmation: {
        question_tr: 'Köprü ile ilgili bir sorun var. Doğru mu?',
        pictograms: ['bridge'],
        alternatives: [{ intent: 'lost_item', sentence_tr: 'Para kayboldu.' }],
      },
    })

    await signOnce(user)
    await user.click(await screen.findByRole('button', { name: 'Talebi gönder' }))
    await user.click(await screen.findByRole('button', { name: 'Para kayboldu.' }))

    expect(requests.answerDraft).toHaveBeenCalledWith(REQUEST, false)
    expect(requests.createDraft).toHaveBeenLastCalledWith(expect.any(String), expect.any(Array), 'lost_item')
    expect(await screen.findByText('Cüzdan kayboldu. Doğru mu?')).toBeInTheDocument()
  })
})
