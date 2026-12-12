import { afterEach, describe, expect, it, vi } from 'vitest'

import { getDashboard } from './dashboardApi'
import { DASHBOARD } from './fixtures'

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('getDashboard', () => {
  it('reads and validates the dashboard', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify(DASHBOARD))))

    await expect(getDashboard()).resolves.toEqual(DASHBOARD)
  })

  it('refuses a payload that does not match the contract', async () => {
    const broken = { ...DASHBOARD, recognition: { confident: 'many' } }
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify(broken))))

    await expect(getDashboard()).rejects.toThrow('Sunucudan geçersiz yanıt alındı.')
  })
})
