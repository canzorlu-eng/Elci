import { existsSync, readdirSync } from 'node:fs'
import { join } from 'node:path'

import { expect, test } from './offlineGuard.ts'

/**
 * Live-camera diagnosis (docs/LIVE_CHECK.md §2), not a regular e2e test: runs only with
 * LIVE_CHECK=1. Every video exported by `make live-check ARGS=export` goes through the stage's
 * `?video=1` mode — the browser's MediaPipe, the same as the camera — and the session is saved
 * for `make live-check ARGS="score …"` / `compare`.
 *
 *   LIVE_CHECK=1 LIVE_CHECK_MODE=every npx playwright test liveCheck   # every frame, like Python
 *   LIVE_CHECK=1 LIVE_CHECK_MODE=live  npx playwright test liveCheck   # real-time playback
 *
 * LIVE_CHECK_VIDEOS picks another folder under data/live_check/; LIVE_CHECK_LIMIT the first N.
 * MediaPipe's own telemetry call (odml.pa.googleapis.com) is blocked and reported by the
 * offline guard; the session file is saved before that check runs.
 */
const VIDEO_DIR = `../data/live_check/${process.env.LIVE_CHECK_VIDEOS ?? 'videos'}`
const MODE = process.env.LIVE_CHECK_MODE === 'live' ? 'live' : 'every'
const LIMIT = Number(process.env.LIVE_CHECK_LIMIT ?? 1000)

test.skip(process.env.LIVE_CHECK !== '1' || !existsSync(VIDEO_DIR), 'diagnosis only: set LIVE_CHECK=1')

test(`AUTSL test videos through the browser path (${MODE})`, async ({ page }) => {
  const videos = readdirSync(VIDEO_DIR).filter((name) => name.endsWith('.mp4')).sort().slice(0, LIMIT)
  test.setTimeout(videos.length * 90_000 + 60_000)
  await page.goto(MODE === 'every' ? '/sahne?video=1&every=1' : '/sahne?video=1')
  const panel = page.getByRole('region', { name: 'Teşhis paneli' })
  const start = page.getByRole('button', { name: 'Başlat' })

  for (const [index, name] of videos.entries()) {
    await page.getByLabel('Video dosyası seç').setInputFiles(join(VIDEO_DIR, name))
    // Wait for this file's source, not the previous one, before starting the capture.
    await expect(page.getByLabel('Kamera görüntüsü')).toHaveAttribute('data-ready-file', name, { timeout: 60_000 })
    await expect(start).toBeEnabled()
    await start.click()
    await expect(panel).toHaveAttribute('data-captures', String(index + 1), { timeout: 85_000 })
  }

  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Kayıtları indir (JSON)' }).click()
  await (await download).saveAs(`../data/live_check/browser_${process.env.LIVE_CHECK_VIDEOS ?? 'videos'}_${MODE}.json`)
})
