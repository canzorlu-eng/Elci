import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { CapturedFrame } from './captureSource'
import { openReplaySource, REPLAY_FRAME_MS } from './replaySource'

const FRAME = { pose: [], face: [], left_hand: [], right_hand: [[0.5, 0.5]] }

function serve(body: unknown, ok = true) {
  const fetchMock = vi.fn(async () => ({ ok, json: async () => body }))
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

describe('openReplaySource', () => {
  beforeEach(() => {
    vi.useFakeTimers()
  })

  afterEach(() => {
    vi.useRealTimers()
    vi.unstubAllGlobals()
  })

  it('loads the named fixture from the local replay folder', async () => {
    const fetchMock = serve({ frames: [FRAME] })

    await openReplaySource('cuzdan')

    expect(fetchMock).toHaveBeenCalledWith('/replay/cuzdan.json')
  })

  it('plays every frame at the replay rate, then ends', async () => {
    serve({ frames: [FRAME, FRAME, FRAME] })
    const source = await openReplaySource('cuzdan')
    const frames: CapturedFrame[] = []
    const onEnd = vi.fn()

    source.start((captured) => frames.push(captured), onEnd)
    vi.advanceTimersByTime(REPLAY_FRAME_MS * 2)
    expect(frames).toHaveLength(2)
    expect(onEnd).not.toHaveBeenCalled()
    vi.advanceTimersByTime(REPLAY_FRAME_MS * 2)

    expect(frames).toHaveLength(3)
    expect(onEnd).toHaveBeenCalledOnce()
  })

  it('stops playing when capture stops', async () => {
    serve({ frames: [FRAME, FRAME, FRAME] })
    const source = await openReplaySource('cuzdan')
    const frames: CapturedFrame[] = []

    const stop = source.start((captured) => frames.push(captured), () => {})
    vi.advanceTimersByTime(REPLAY_FRAME_MS)
    stop()
    vi.advanceTimersByTime(REPLAY_FRAME_MS * 5)

    expect(frames).toHaveLength(1)
  })

  it.each(['../secret', 'a/b', 'CUZDAN.json', ''])('refuses the fixture name %j', async (name) => {
    serve({ frames: [FRAME] })

    await expect(openReplaySource(name)).rejects.toThrow('Geçersiz')
  })

  it('refuses a missing or malformed fixture', async () => {
    serve({}, false)
    await expect(openReplaySource('cuzdan')).rejects.toThrow('bulunamadı')

    serve({ frames: [{ pose: 'x' }] })
    await expect(openReplaySource('cuzdan')).rejects.toThrow('geçersiz')
  })
})
