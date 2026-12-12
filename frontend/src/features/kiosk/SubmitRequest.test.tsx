import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import type { Draft, ServiceRequest } from '../requests/requestApi'
import { RequestApiError } from '../requests/requestApi'
import { SubmitRequest, type RequestActions } from './SubmitRequest'

const DRAFT: Draft = {
  request_id: `req_${'b'.repeat(32)}`,
  status: 'DRAFT',
  citizen_confirmation: {
    question_tr: 'Dün cüzdan ve kimlik kayboldu. Doğru mu?',
    pictograms: ['wallet', 'id_card', 'clock'],
  },
}

function setup(glosses: string[] = ['CUZDAN', 'KIMLIK', 'YOK', 'DUN'], draft: Draft | Error = DRAFT) {
  const actions: RequestActions = {
    createDraft: vi.fn(async () => {
      if (draft instanceof Error) {
        throw draft
      }
      return draft
    }),
    answerDraft: vi.fn(async () => ({}) as ServiceRequest),
  }
  const onSent = vi.fn()
  render(<SubmitRequest glosses={glosses} sessionId="s1" actions={actions} onSent={onSent} />)
  return { actions, onSent, user: userEvent.setup() }
}

const SEND = { name: 'Talebi Gönder' }

describe('SubmitRequest', () => {
  it('cannot send an empty request', () => {
    setup([])

    expect(screen.getByRole('button', SEND)).toBeDisabled()
  })

  it('drafts the signed glosses and asks the citizen in plain Turkish', async () => {
    const { actions, user } = setup()

    await user.click(screen.getByRole('button', SEND))

    expect(actions.createDraft).toHaveBeenCalledWith('s1', ['CUZDAN', 'KIMLIK', 'YOK', 'DUN'])
    expect(await screen.findByText('Dün cüzdan ve kimlik kayboldu. Doğru mu?')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'EVET, Doğru' })).toBeEnabled()
    expect(screen.getByRole('button', { name: 'HAYIR, Düzelt' })).toBeEnabled()
  })

  it('sends a confirmed request to staff and clears the signs', async () => {
    const { actions, onSent, user } = setup()

    await user.click(screen.getByRole('button', SEND))
    await user.click(await screen.findByRole('button', { name: 'EVET, Doğru' }))

    expect(actions.answerDraft).toHaveBeenCalledWith(DRAFT.request_id, true)
    expect(onSent).toHaveBeenCalledExactlyOnceWith(DRAFT.request_id)
    expect(await screen.findByRole('status')).toHaveTextContent('Talebiniz görevliye iletildi')
  })

  it('keeps the signs for correction when the citizen says no', async () => {
    const { actions, onSent, user } = setup()

    await user.click(screen.getByRole('button', SEND))
    await user.click(await screen.findByRole('button', { name: 'HAYIR, Düzelt' }))

    expect(actions.answerDraft).toHaveBeenCalledWith(DRAFT.request_id, false)
    expect(onSent).not.toHaveBeenCalled()
    expect(await screen.findByRole('button', SEND)).toBeEnabled()
    expect(screen.getByRole('status')).toHaveTextContent('Son işareti silip')
  })

  it('shows the server message when drafting fails', async () => {
    const { user } = setup(undefined, new RequestApiError('Sunucuya ulaşılamadı.'))

    await user.click(screen.getByRole('button', SEND))

    expect(await screen.findByRole('alert')).toHaveTextContent('Sunucuya ulaşılamadı.')
    expect(screen.getByRole('button', SEND)).toBeEnabled()
  })
})
