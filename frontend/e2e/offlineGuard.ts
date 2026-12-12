import { existsSync } from 'node:fs'

import { expect, test as base, type Request } from '@playwright/test'

const LOCAL_HOSTS = new Set(['localhost', '127.0.0.1', '[::1]'])
const FRAME_KEYS = ['face', 'left_hand', 'pose', 'right_hand']
const RECOGNIZE_KEYS = ['frames', 'kiosk_point', 'mediapipe_ms', 'session_id']

/** The PoET export and replay fixtures are gitignored local assets (make export-slr / replay-fixtures). */
export const HAS_ASSETS =
  existsSync('../models/poet/poet_autsl.pt2') &&
  ['cuzdan', 'ambiguous', 'no_hands'].every((name) => existsSync(`public/replay/${name}.json`))

function isLocal(url: string): boolean {
  const { protocol, hostname } = new URL(url)
  return ['data:', 'blob:'].includes(protocol) || LOCAL_HOSTS.has(hostname)
}

/** AC-003: a sign leaves the browser as landmark numbers only — no image, video or extra field. */
function checkRecognizeBody(request: Request): void {
  const body: unknown = request.postDataJSON()
  expect(body).toEqual(expect.any(Object))
  const payload = body as Record<string, unknown>
  expect(Object.keys(payload).sort()).toEqual(RECOGNIZE_KEYS)
  expect(request.headers()['content-type']).toContain('application/json')
  const frames = payload.frames as Record<string, unknown>[]
  expect(frames.length).toBeGreaterThan(0)
  for (const frame of frames) {
    expect(Object.keys(frame).sort()).toEqual(FRAME_KEYS)
  }
  expect(request.postData()).not.toMatch(/data:|base64|image\/|video\//)
}

/**
 * Every spec gets a page that may only talk to this machine (AC-001): anything else is
 * recorded, aborted, and fails the test. Recognize payloads are checked for AC-003.
 */
export const test = base.extend<{ outbound: string[]; recognized: Request[] }>({
  outbound: [
    async ({ context }, use) => {
    const outbound: string[] = []
    await context.route(
      (url) => !isLocal(url.href),
      (route) => {
        outbound.push(route.request().url())
        return route.abort('blockedbyclient')
      },
    )
    await use(outbound)
    expect(outbound, 'requests that tried to leave the machine').toEqual([])
    },
    { auto: true },
  ],
  recognized: [
    async ({ context }, use) => {
    const recognized: Request[] = []
    context.on('request', (request) => {
      if (request.method() === 'POST' && request.url().endsWith('/sign/recognize')) recognized.push(request)
    })
    await use(recognized)
    recognized.forEach(checkRecognizeBody)
    },
    { auto: true },
  ],
})

export { expect }
