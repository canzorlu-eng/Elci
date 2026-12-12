import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import type { RequestStatus, ServiceRequest } from '../requests/requestApi'
import { RequestApiError } from '../requests/requestApi'
import { StaffDesk, type StaffApi } from './StaffDesk'
import { CATEGORIES, WAITING } from './fixtures'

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

function setup(api: StaffApi) {
  render(<StaffDesk api={api} pollMs={60_000} />)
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
