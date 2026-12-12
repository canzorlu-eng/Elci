import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { Dashboard, type DashboardApi } from './Dashboard'
import { DASHBOARD } from './fixtures'

const CATEGORIES = [
  { category: 'kayip_esya', department: 'Kayıp Eşya Bürosu', default_urgency: 'medium' as const, notes: [], mandatory_fields: [] },
]

function setup(overrides: Partial<DashboardApi> = {}) {
  const api: DashboardApi = {
    getDashboard: vi.fn(async () => DASHBOARD),
    listCategories: vi.fn(async () => CATEGORIES),
    ...overrides,
  }
  render(<Dashboard api={api} pollMs={60_000} />)
  return api
}

describe('Dashboard', () => {
  it('shows live counts, decisions and stage timings from telemetry', async () => {
    setup()

    const live = await screen.findByRole('region', { name: 'Bu cihazda canlı kullanım' })
    expect(within(live).getByText('Okunan işaret').nextElementSibling).toHaveTextContent('16') // 12 + 3 + 1
    expect(within(live).getByLabelText(/Emin: 12/)).toBeInTheDocument()
    expect(within(live).getByRole('row', { name: /Prosedür arama \(RAG\) 66 ms 95 ms 6/ })).toBeInTheDocument()
    expect(within(live).getByRole('row', { name: /Yerel dil modeli .* — — henüz yok/ })).toBeInTheDocument()
  })

  it('labels topics with the office they route to', async () => {
    setup()

    const topics = await screen.findByRole('list', { name: 'Konulara göre talepler' })
    expect(await within(topics).findByText('Kayıp Eşya Bürosu')).toBeInTheDocument()
    expect(within(topics).getByText('su_tesisat')).toBeInTheDocument() // unknown keys stay readable
  })

  it('shows the latest evaluations with their intervals', async () => {
    setup()

    const slr = await screen.findByRole('region', { name: /İşaret tanıma/ })
    expect(within(slr).getByText('Top-1 (3 işaret)').nextElementSibling).toHaveTextContent('%95,9')
    expect(within(slr).getByText(/%95 GA %90,9 – %98,9 · n=807/)).toBeInTheDocument()
    expect(within(slr).getByText(/Kiosk politikası: %97,5 yanıt, %96,6 doğru/)).toBeInTheDocument()
    const rag = screen.getByRole('region', { name: 'Prosedür arama (RAG)' })
    expect(within(rag).getByRole('row', { name: /full pipeline %100/ })).toBeInTheDocument()
  })

  it('offers every chart as a table', async () => {
    const user = userEvent.setup()
    setup()

    const slr = await screen.findByRole('region', { name: /İşaret tanıma/ })
    const toggles = within(slr).getAllByText('Tablo olarak göster')
    await user.click(toggles[toggles.length - 1]) // the confusion matrix

    expect(within(slr).getByRole('row', { name: 'DAKIKA SAAT 6' })).toBeVisible()
  })

  it('keeps the last numbers on screen when a refresh fails', async () => {
    const getDashboard = vi
      .fn<DashboardApi['getDashboard']>()
      .mockResolvedValueOnce(DASHBOARD)
      .mockRejectedValue(new Error('Sunucuya ulaşılamadı.'))
    vi.useFakeTimers({ shouldAdvanceTime: true })
    render(<Dashboard api={{ getDashboard, listCategories: async () => [] }} pollMs={1000} />)
    expect(await screen.findByRole('region', { name: 'Bu cihazda canlı kullanım' })).toBeInTheDocument()

    await vi.advanceTimersByTimeAsync(1000)

    expect(await screen.findByRole('alert')).toHaveTextContent('Son alınan değerler gösteriliyor.')
    expect(screen.getByRole('region', { name: 'Bu cihazda canlı kullanım' })).toBeInTheDocument()
    vi.useRealTimers()
  })

  it('says how to produce evaluations when there are none', async () => {
    setup({ getDashboard: vi.fn(async () => ({ ...DASHBOARD, snapshots: [] })) })

    expect(await screen.findByText(/Henüz değerlendirme yok/)).toBeInTheDocument()
  })
})
