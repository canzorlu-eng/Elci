import { afterEach, describe, expect, it, vi } from 'vitest'

import { REPLY, REQUEST } from './fixtures'
import { listReplies, sendSpeech, sendText } from './replyApi'

function mockFetch(status: number, body: unknown) {
  const fetchMock = vi.fn(
    async (_url: string, _init?: RequestInit) =>
      new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } }),
  )
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('replyApi', () => {
  it('uploads the recording as multipart without forcing a JSON content type', async () => {
    const fetchMock = mockFetch(201, { reply: REPLY, latency_ms: { stt_ms: 900, simplify_ms: 1 } })

    const reply = await sendSpeech(REQUEST, new Blob(['ses'], { type: 'audio/webm' }))

    const [url, init] = fetchMock.mock.calls[0]
    const form = init?.body as FormData
    expect(url).toBe('/api/v1/speech/transcribe')
    expect(init?.headers).toBeUndefined()
    expect(form.get('request_id')).toBe(REQUEST)
    expect((form.get('audio') as File).type).toBe('audio/webm')
    expect(reply.pictograms).toEqual(['fault', 'clock'])
  })

  it('sends a typed reply as JSON', async () => {
    const fetchMock = mockFetch(201, { reply: { ...REPLY, source: 'text' }, latency_ms: {} })

    await sendText(REQUEST, 'Yarın gelin.')

    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('/api/v1/speech/replies')
    expect(JSON.parse(init?.body as string)).toEqual({ request_id: REQUEST, text: 'Yarın gelin.' })
  })

  it('polls the replies of one request', async () => {
    const fetchMock = mockFetch(200, { items: [REPLY] })

    const items = await listReplies(REQUEST)

    expect(fetchMock.mock.calls[0][0]).toBe(`/api/v1/speech/replies?request_id=${REQUEST}`)
    expect(items).toEqual([REPLY])
  })

  it('surfaces the Turkish reason when speech recognition is unavailable', async () => {
    mockFetch(503, { error_code: 'STT_UNAVAILABLE', message: 'Ses tanıma kullanılamıyor.', details: {} })

    await expect(sendSpeech(REQUEST, new Blob())).rejects.toThrow('Ses tanıma kullanılamıyor.')
  })
})
