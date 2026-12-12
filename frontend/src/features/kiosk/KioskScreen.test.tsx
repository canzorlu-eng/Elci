import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { REPLY, REQUEST } from '../replies/fixtures'
import type { CaptureSource, CapturedFrame } from './captureSource'
import { KioskScreen } from './KioskScreen'
import type { LandmarkFrame, RecognizeRequest, RecognizeResponse } from './signApi'
import { SignApiError } from './signApi'

const HAND_FRAME: LandmarkFrame = {
  pose: [],
  face: [],
  left_hand: [],
  right_hand: Array.from({ length: 21 }, () => [0.5, 0.5]),
}

const AMBIGUOUS: RecognizeResponse = {
  decision: 'ambiguous',
  selected: null,
  candidates: [
    { rank: 1, gloss: 'CUZDAN', label_tr: 'Cüzdan', confidence: 0.35, icon: 'wallet' },
    { rank: 2, gloss: 'KIMLIK', label_tr: 'Kimlik', confidence: 0.3, icon: 'id_card' },
    { rank: 3, gloss: 'PARA', label_tr: 'Para', confidence: 0.18, icon: 'money' },
  ],
  latency_ms: { slr_ms: 25 },
}

const CONFIDENT: RecognizeResponse = {
  decision: 'confident',
  selected: { gloss: 'YOK', label_tr: 'Yok', confidence: 0.92, icon: 'ban' },
  candidates: [],
  latency_ms: { slr_ms: 22 },
}

const REJECTED: RecognizeResponse = {
  decision: 'rejected',
  selected: null,
  candidates: [],
  fallback_options: ['retry_sign', 'text_input', 'remote_interpreter'],
  message_tr: 'İşaret net anlaşılamadı.',
  latency_ms: { slr_ms: 20 },
}

/** Delivers `frames` as soon as capture starts; never ends on its own. */
function fakeSource(frames: LandmarkFrame[] = [HAND_FRAME, HAND_FRAME]): CaptureSource {
  return {
    start(onFrame: (captured: CapturedFrame) => void) {
      frames.forEach((frame) => onFrame({ frame, detectMs: 30 }))
      return () => {}
    },
    close() {},
  }
}

function setup(response: RecognizeResponse | Error, source: CaptureSource | null = fakeSource()) {
  const recognize = vi.fn(async (_request: RecognizeRequest) => {
    if (response instanceof Error) {
      throw response
    }
    return response
  })
  const requests = {
    createDraft: vi.fn(async () => ({
      request_id: REQUEST,
      status: 'DRAFT' as const,
      citizen_confirmation: { question_tr: 'Yok. Doğru mu?', pictograms: [] },
    })),
    answerDraft: vi.fn(),
  }
  const listReplies = vi.fn(async () => [REPLY])
  render(
    <KioskScreen
      source={source}
      recognize={recognize}
      requests={requests}
      listReplies={listReplies}
      kioskPoint="pilot_1"
    />,
  )
  return { recognize, listReplies, user: userEvent.setup() }
}

function tray(): HTMLElement {
  return screen.getByRole('list', { name: 'Seçilen işaretler' })
}

async function captureOnce(user: ReturnType<typeof userEvent.setup>) {
  await user.click(screen.getByRole('button', { name: 'Başlat' }))
  await user.click(screen.getByRole('button', { name: 'Bitir' }))
}

describe('KioskScreen', () => {
  it('sends the captured landmarks with the kiosk point and mean MediaPipe time', async () => {
    const { recognize, user } = setup(CONFIDENT)

    await captureOnce(user)

    expect(recognize).toHaveBeenCalledOnce()
    const request = recognize.mock.calls[0][0]
    expect(request.frames).toEqual([HAND_FRAME, HAND_FRAME])
    expect(request.kiosk_point).toBe('pilot_1')
    expect(request.mediapipe_ms).toBe(30)
    expect(request.session_id).toMatch(/^[A-Za-z0-9_-]{1,64}$/)
  })

  it('shows three cards for an ambiguous sign and adds the chosen one to the tray', async () => {
    const { user } = setup(AMBIGUOUS)

    await captureOnce(user)
    const cards = await screen.findAllByRole('button', { name: /%\d+$/ })
    expect(cards).toHaveLength(3)
    await user.click(screen.getByRole('button', { name: /Kimlik/ }))

    expect(within(tray()).getByText('Kimlik')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Cüzdan/ })).not.toBeInTheDocument()
  })

  it('adds a confident sign to the tray without asking', async () => {
    const { user } = setup(CONFIDENT)

    await captureOnce(user)

    expect(await screen.findByText('Anlaşıldı: Yok')).toBeInTheDocument()
    expect(within(tray()).getByText('Yok')).toBeInTheDocument()
  })

  it('shows the staff reply for the request it just sent, until the citizen closes it', async () => {
    const { listReplies, user } = setup(CONFIDENT)

    await captureOnce(user)
    await user.click(await screen.findByRole('button', { name: 'Talebi Gönder' }))
    await user.click(await screen.findByRole('button', { name: 'EVET, Doğru' }))

    expect(await screen.findByText('Bölgenizde arıza var.')).toBeInTheDocument()
    expect(listReplies).toHaveBeenCalledWith(REQUEST, expect.anything())
    expect(within(tray()).queryByText('Yok')).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Kapat' }))
    expect(screen.queryByText('Bölgenizde arıza var.')).not.toBeInTheDocument()
  })

  it('adds nothing for a rejected sign and lets the citizen retry', async () => {
    const { user } = setup(REJECTED)

    await captureOnce(user)
    expect(await screen.findByRole('alert')).toHaveTextContent('İşaret net anlaşılamadı.')
    await user.click(screen.getByRole('button', { name: 'Tekrar dene' }))

    expect(within(tray()).queryAllByRole('listitem')).toHaveLength(0)
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Başlat' })).toBeEnabled()
  })

  it('does not call the server when nothing was captured', async () => {
    const { recognize, user } = setup(CONFIDENT, fakeSource([]))

    await captureOnce(user)

    expect(recognize).not.toHaveBeenCalled()
    expect(screen.getByRole('alert')).toHaveTextContent('Görüntü alınamadı')
  })

  it('shows the server error message', async () => {
    const { user } = setup(new SignApiError('Sunucuya ulaşılamadı.'))

    await captureOnce(user)

    expect(await screen.findByRole('alert')).toHaveTextContent('Sunucuya ulaşılamadı.')
  })

  it('toggles capture with the space bar', async () => {
    const { recognize, user } = setup(CONFIDENT)

    await user.keyboard(' ')
    expect(screen.getByRole('button', { name: 'Bitir' })).toBeInTheDocument()
    await user.keyboard(' ')

    expect(recognize).toHaveBeenCalledOnce()
  })

  it('keeps the start button disabled until the camera is ready', () => {
    setup(CONFIDENT, null)

    expect(screen.getByRole('button', { name: 'Başlat' })).toBeDisabled()
    expect(screen.getByRole('status')).toHaveTextContent('Kamera hazırlanıyor')
  })

  it('removes the last sign from the tray', async () => {
    const { user } = setup(CONFIDENT)
    await captureOnce(user)
    await screen.findByText('Anlaşıldı: Yok')

    await act(() => user.click(screen.getByRole('button', { name: 'Son işareti sil' })))

    expect(within(tray()).queryAllByRole('listitem')).toHaveLength(0)
  })
})
