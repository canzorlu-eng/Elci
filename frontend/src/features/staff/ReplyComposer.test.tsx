import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { REPLY, REQUEST } from '../replies/fixtures'
import type { StaffReply } from '../replies/replyApi'
import { RequestApiError } from '../requests/requestApi'
import { MAX_RECORD_MS, ReplyComposer, type ReplyActions } from './ReplyComposer'

const AUDIO = new Blob(['ses'], { type: 'audio/webm' })

function setup(overrides: Partial<ReplyActions> = {}) {
  const stop = vi.fn(async () => AUDIO)
  const actions: ReplyActions = {
    startRecording: vi.fn(async () => ({ stop })),
    sendSpeech: vi.fn(async () => REPLY),
    sendText: vi.fn(async (): Promise<StaffReply> => ({ ...REPLY, source: 'text' })),
    ...overrides,
  }
  render(<ReplyComposer requestId={REQUEST} summary="Dün cüzdan kayboldu." actions={actions} />)
  return { actions, stop }
}

afterEach(() => {
  vi.useRealTimers()
})

describe('ReplyComposer', () => {
  it('records, transcribes and shows staff what the citizen will see', async () => {
    const user = userEvent.setup()
    const { actions, stop } = setup()

    await user.click(screen.getByRole('button', { name: 'Konuş' }))
    expect(screen.getByRole('button', { name: 'Bitir ve gönder' })).toHaveAttribute('aria-pressed', 'true')
    await user.click(screen.getByRole('button', { name: 'Bitir ve gönder' }))

    expect(stop).toHaveBeenCalledOnce()
    expect(actions.sendSpeech).toHaveBeenCalledWith(REQUEST, AUDIO)
    expect(await screen.findByText('Bölgenizde arıza var.')).toBeInTheDocument()
    expect(screen.getByText(/Vatandaşın ekranında/)).toBeInTheDocument()
  })

  it('stops by itself at the recording limit', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime })
    const { actions, stop } = setup()

    await user.click(screen.getByRole('button', { name: 'Konuş' }))
    await act(async () => {
      await vi.advanceTimersByTimeAsync(MAX_RECORD_MS)
    })

    expect(stop).toHaveBeenCalledOnce()
    expect(actions.sendSpeech).toHaveBeenCalledOnce()
  })

  it('sends a typed reply through the same path', async () => {
    const user = userEvent.setup()
    const { actions } = setup()

    await user.type(screen.getByLabelText('Yazarak yanıtla'), '  Yarın gelin.  ')
    await user.click(screen.getByRole('button', { name: 'Gönder' }))

    expect(actions.sendText).toHaveBeenCalledWith(REQUEST, 'Yarın gelin.')
    expect(await screen.findByText('Bölgenizde arıza var.')).toBeInTheDocument()
    expect(screen.getByLabelText('Yazarak yanıtla')).toHaveValue('')
  })

  it('tells staff when the local language model wrote the wording', async () => {
    const user = userEvent.setup()
    setup({ sendText: vi.fn(async (): Promise<StaffReply> => ({ ...REPLY, simplified_by: 'llm' })) })

    await user.type(screen.getByLabelText('Yazarak yanıtla'), 'Yarın gelin.')
    await user.click(screen.getByRole('button', { name: 'Gönder' }))

    expect(await screen.findByText(/Yerel dil modeliyle sadeleştirildi/)).toBeInTheDocument()
  })

  it('cannot send an empty typed reply', () => {
    setup()

    expect(screen.getByRole('button', { name: 'Gönder' })).toBeDisabled()
  })

  it('offers typing when the microphone is refused', async () => {
    const user = userEvent.setup()
    setup({ startRecording: vi.fn(async () => Promise.reject(new DOMException('denied', 'NotAllowedError'))) })

    await user.click(screen.getByRole('button', { name: 'Konuş' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Mikrofona erişilemedi')
    expect(screen.getByRole('button', { name: 'Konuş' })).toBeEnabled()
  })

  it('shows the server reason when transcription fails', async () => {
    const user = userEvent.setup()
    setup({ sendSpeech: vi.fn(async () => Promise.reject(new RequestApiError('Konuşma algılanamadı.'))) })

    await user.click(screen.getByRole('button', { name: 'Konuş' }))
    await user.click(screen.getByRole('button', { name: 'Bitir ve gönder' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Konuşma algılanamadı.')
  })
})
