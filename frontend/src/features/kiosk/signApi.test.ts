import { afterEach, describe, expect, it, vi } from 'vitest'

import { recognizeSign, SignApiError, type RecognizeRequest } from './signApi'

const REQUEST: RecognizeRequest = {
  session_id: 'sess_01',
  kiosk_point: 'beyaz_masa_pilot_1',
  mediapipe_ms: 120,
  frames: [{ pose: [[0.5, 0.4]], face: [], left_hand: [], right_hand: [[0.6, 0.5]] }],
}

const AMBIGUOUS = {
  decision: 'ambiguous',
  selected: null,
  candidates: [
    { rank: 1, gloss: 'CUZDAN', label_tr: 'Cüzdan', confidence: 0.35, icon: 'wallet' },
    { rank: 2, gloss: 'KIMLIK', label_tr: 'Kimlik', confidence: 0.3, icon: 'id_card' },
    { rank: 3, gloss: 'PARA', label_tr: 'Para', confidence: 0.18, icon: 'money' },
  ],
  latency_ms: { slr_ms: 25.1 },
}

function mockFetch(status: number, body: unknown) {
  const fetchMock = vi.fn().mockResolvedValue(
    new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } }),
  )
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('recognizeSign', () => {
  it('posts landmarks as JSON to the recognize endpoint', async () => {
    const fetchMock = mockFetch(200, AMBIGUOUS)

    await recognizeSign(REQUEST)

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect(url).toBe('/api/v1/sign/recognize')
    expect(init.method).toBe('POST')
    expect(JSON.parse(init.body as string)).toEqual(REQUEST)
  })

  it('returns a validated ambiguous decision with three ranked candidates', async () => {
    mockFetch(200, AMBIGUOUS)

    const result = await recognizeSign(REQUEST)

    expect(result.decision).toBe('ambiguous')
    expect(result.candidates.map((c) => c.gloss)).toEqual(['CUZDAN', 'KIMLIK', 'PARA'])
  })

  it('surfaces the server error envelope message', async () => {
    mockFetch(422, { error_code: 'INVALID_LANDMARKS', message: 'Kare sayısı çok fazla.', details: {} })

    await expect(recognizeSign(REQUEST)).rejects.toThrow(new SignApiError('Kare sayısı çok fazla.'))
  })

  it('rejects a response that breaks the contract', async () => {
    mockFetch(200, { ...AMBIGUOUS, candidates: AMBIGUOUS.candidates.slice(0, 2) })

    await expect(recognizeSign(REQUEST)).rejects.toBeInstanceOf(SignApiError)
  })

  it('reports an unreachable backend in Turkish', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))

    await expect(recognizeSign(REQUEST)).rejects.toThrow(/sunucuya ulaşılamadı/i)
  })
})
