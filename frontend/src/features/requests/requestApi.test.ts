import { afterEach, describe, expect, it, vi } from 'vitest'

import {
  answerDraft,
  approveRequest,
  createDraft,
  listRequests,
  RequestApiError,
  type ServiceRequest,
} from './requestApi'

const ID = `req_${'a'.repeat(32)}`

const STORED: ServiceRequest = {
  id: ID,
  created_at: '2026-12-12T10:00:00+00:00',
  status: 'CITIZEN_CONFIRMED',
  source_glosses: ['CUZDAN', 'DUN'],
  turkish_summary: 'Dün cüzdan kayboldu.',
  intent: 'lost_item',
  category: 'kayip_esya',
  department: 'Kayıp Eşya Bürosu',
  urgency: 'medium',
  location: null,
  duration: 'since_yesterday',
  rag_references: null,
  citizen_confirmed: true,
  staff_approved: false,
  staff_edited: false,
}

function mockFetch(status: number, body: unknown) {
  // A fresh Response per call: a body can only be read once.
  const fetchMock = vi.fn(
    async (_url: string, _init?: RequestInit) =>
      new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } }),
  )
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

function sent(fetchMock: ReturnType<typeof mockFetch>): [string, RequestInit] {
  const [url, init] = fetchMock.mock.calls[0]
  return [url, init ?? {}]
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('requestApi', () => {
  it('posts the confirmed glosses as a draft', async () => {
    const fetchMock = mockFetch(201, {
      request_id: ID,
      status: 'DRAFT',
      citizen_confirmation: { question_tr: 'Dün cüzdan kayboldu. Doğru mu?', pictograms: ['wallet'] },
      classification: { category: 'kayip_esya' },
    })

    const draft = await createDraft('s1', ['CUZDAN', 'DUN'])

    const [url, init] = sent(fetchMock)
    expect(url).toBe('/api/v1/requests/draft')
    expect(JSON.parse(init.body as string)).toEqual({
      session_id: 's1',
      glosses: ['CUZDAN', 'DUN'],
      use_llm: true,
    })
    expect(draft.citizen_confirmation.pictograms).toEqual(['wallet'])
  })

  it('sends the reading the citizen picked', async () => {
    const fetchMock = mockFetch(201, {
      request_id: ID,
      status: 'DRAFT',
      citizen_confirmation: {
        question_tr: 'Para kayboldu. Doğru mu?',
        pictograms: ['money'],
        alternatives: [],
      },
    })

    await createDraft('s1', ['KOPRU', 'PARA'], 'lost_item')

    const [, init] = sent(fetchMock)
    expect(JSON.parse(init.body as string)).toMatchObject({ intent: 'lost_item' })
  })

  it('sends the citizen answer and the staff edits to their endpoints', async () => {
    const fetchMock = mockFetch(200, STORED)

    await answerDraft(ID, true)
    await approveRequest(ID, { urgency: 'high' })

    expect(fetchMock.mock.calls[0][0]).toBe(`/api/v1/requests/${ID}/citizen-confirm`)
    expect(fetchMock.mock.calls[1][0]).toBe(`/api/v1/requests/${ID}/staff-approve`)
    expect(JSON.parse(fetchMock.mock.calls[1][1]?.body as string)).toEqual({ urgency: 'high' })
  })

  it('lists requests by status', async () => {
    const fetchMock = mockFetch(200, { items: [STORED] })

    const items = await listRequests('CITIZEN_CONFIRMED')

    expect(sent(fetchMock)[0]).toBe('/api/v1/requests?status=CITIZEN_CONFIRMED')
    expect(items).toEqual([STORED])
  })

  it('surfaces the Turkish message of an error envelope', async () => {
    mockFetch(409, { error_code: 'CITIZEN_CONFIRMATION_REQUIRED', message: 'Vatandaş onayı olmadan talep kaydedilemez.', details: {} })

    await expect(approveRequest(ID, {})).rejects.toThrow('Vatandaş onayı olmadan talep kaydedilemez.')
  })

  it('refuses a response that breaks the contract', async () => {
    mockFetch(200, { items: [{ ...STORED, urgency: 'whenever' }] })

    await expect(listRequests('APPROVED')).rejects.toBeInstanceOf(RequestApiError)
  })

  it('reports an unreachable server in Turkish', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))

    await expect(listRequests('APPROVED')).rejects.toThrow('Sunucuya ulaşılamadı')
  })
})
