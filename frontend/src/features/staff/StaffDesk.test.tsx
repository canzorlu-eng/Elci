import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import type { RequestStatus, ServiceRequest } from '../requests/requestApi'
import { RequestApiError } from '../requests/requestApi'
import { StaffDesk, type StaffApi } from './StaffDesk'
import { REPLY } from '../replies/fixtures'
import { CATEGORIES, WAITING } from './fixtures'
import type { ReplyActions } from './ReplyComposer'

const APPROVED: ServiceRequest = { ...WAITING, status: 'APPROVED', staff_approved: true }

function fakeApi(lists: Partial<Record<RequestStatus, ServiceRequest[] | Error>>): StaffApi {
  const state = { ...lists }
  return {
    listRequests: vi.fn(async (status: RequestStatus) => {
      const result = state[status] ?? []
      if (result instanceof Error) {
        throw result
      }
      return result
    }),
    approveRequest: vi.fn(async (id: string) => {
      // After saving, the request leaves the queue and joins the saved list.
      state.CITIZEN_CONFIRMED = []
      state.APPROVED = [{ ...WAITING, id, status: 'APPROVED', staff_approved: true }]
      return state.APPROVED[0]
    }),
    listCategories: vi.fn(async () => CATEGORIES),
  }
}

function fakeReplies(): ReplyActions {
  return {
    startRecording: vi.fn(),
    sendSpeech: vi.fn(),
    sendText: vi.fn(async () => REPLY),
  }
}

function setup(api: StaffApi, replies: ReplyActions = fakeReplies()) {
  render(<StaffDesk api={api} replies={replies} pollMs={60_000} />)
  return userEvent.setup()
}

describe('StaffDesk', () => {
  it('opens the first citizen-confirmed request for review', async () => {
    const api = fakeApi({ CITIZEN_CONFIRMED: [WAITING] })
    setup(api)

    const queue = await screen.findByRole('list', { name: 'Onay bekleyen talepler' })
    expect(within(queue).getByText('Dün cüzdan ve kimlik kayboldu.')).toBeInTheDocument()
    expect(await screen.findByRole('heading', { name: 'Dün cüzdan ve kimlik kayboldu.' })).toBeInTheDocument()
    expect(api.listRequests).toHaveBeenCalledWith('CITIZEN_CONFIRMED', expect.anything())
  })

  it('saves the reviewed request and moves it to the saved list', async () => {
    const api = fakeApi({ CITIZEN_CONFIRMED: [WAITING] })
    const user = setup(api)

    await user.click(await screen.findByRole('button', { name: 'Talebi Kaydet' }))

    expect(api.approveRequest).toHaveBeenCalledWith(WAITING.id, {})
    expect(await screen.findByRole('status')).toHaveTextContent('Kaydedildi: Dün cüzdan ve kimlik kayboldu.')
    const saved = await screen.findByRole('list', { name: 'Kaydedilen talepler' })
    expect(within(saved).getByText('Kayıp Eşya Bürosu')).toBeInTheDocument()
    expect(screen.getByText('Onay bekleyen talep yok.')).toBeInTheDocument()
  })

  it('keeps answering the citizen after saving their request', async () => {
    const api = fakeApi({ CITIZEN_CONFIRMED: [WAITING] })
    const replies = fakeReplies()
    const user = setup(api, replies)

    await user.click(await screen.findByRole('button', { name: 'Talebi Kaydet' }))
    await screen.findByText('Onay bekleyen talep yok.')
    await user.type(screen.getByLabelText('Yazarak yanıtla'), 'Yarın gelin.')
    await user.click(screen.getByRole('button', { name: 'Gönder' }))

    expect(screen.getByText('Talep: Dün cüzdan ve kimlik kayboldu.')).toBeInTheDocument()
    expect(replies.sendText).toHaveBeenCalledWith(WAITING.id, 'Yarın gelin.')
  })

  it('says so when nothing is waiting', async () => {
    setup(fakeApi({ APPROVED: [APPROVED] }))

    expect(await screen.findByText('Onay bekleyen talep yok.')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Talebi Kaydet' })).not.toBeInTheDocument()
  })

  it('shows a load error', async () => {
    setup(fakeApi({ CITIZEN_CONFIRMED: new RequestApiError('Sunucuya ulaşılamadı.') }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Sunucuya ulaşılamadı.')
  })
})
