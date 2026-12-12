import { expect, HAS_ASSETS, test } from './offlineGuard.ts'

test.skip(!HAS_ASSETS, 'needs the PoET export and replay fixtures (make export-slr, make replay-fixtures)')

const tray = (page: import('@playwright/test').Page) => page.getByRole('list', { name: 'Seçilen işaretler' })

test('a confident sign joins the request without a question', async ({ page }) => {
  await page.goto('/sahne?replay=cuzdan')
  await page.getByRole('button', { name: 'Başlat' }).click()

  await expect(page.getByRole('status').filter({ hasText: 'Anlaşıldı' })).toContainText('Cüzdan')
  await expect(tray(page)).toContainText('Cüzdan')
  await expect(page.getByRole('heading', { name: 'Hangisini demek istediniz?' })).toHaveCount(0)
})

test('an ambiguous sign asks for one of three and keeps the second choice', async ({ page }) => {
  await page.goto('/sahne?replay=ambiguous')
  await page.getByRole('button', { name: 'Başlat' }).click()

  const choices = page.getByRole('region', { name: 'Hangisini demek istediniz?' }).getByRole('button')
  await expect(choices).toHaveCount(3)
  const second = (await choices.nth(1).innerText()).split('\n')[0].trim()
  await choices.nth(1).click()

  await expect(tray(page)).toContainText(second)
  await expect(choices).toHaveCount(0)
})

test('an unclear sign is not guessed: the citizen can retry or ask for help', async ({ page }) => {
  await page.goto('/sahne?replay=no_hands')
  await page.getByRole('button', { name: 'Bitir düğmesiyle' }).click() // hands-down mode never ends a handless clip
  await page.getByRole('button', { name: 'Başlat' }).click()
  await page.getByRole('button', { name: 'Bitir', exact: true }).click()

  await expect(page.getByRole('alert')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Tercüman' })).toBeVisible()
  await page.getByRole('button', { name: 'Tekrar dene' }).click()
  await expect(page.getByRole('button', { name: 'Başlat' })).toBeEnabled()
  await expect(tray(page)).toHaveText('İşaret yaptıkça kelimeler buraya dizilir.') // nothing was guessed
})

test('the live camera path loads MediaPipe from this machine, never a CDN', async ({ page }) => {
  const assets: string[] = []
  page.on('request', (request) => {
    if (new URL(request.url()).pathname.startsWith('/mediapipe/')) assets.push(request.url())
  })
  await page.goto('/sahne') // Chrome's fake camera (playwright.config.ts) stands in for a webcam

  await expect(page.getByRole('button', { name: 'Başlat' })).toBeEnabled({ timeout: 45_000 })
  expect(assets.some((url) => url.endsWith('/mediapipe/holistic_landmarker.task'))).toBe(true)
  expect(assets.some((url) => url.includes('/mediapipe/wasm/'))).toBe(true)
})
