import { expect, HAS_ASSETS, test } from './offlineGuard.ts'

test.skip(!HAS_ASSETS, 'needs the PoET export and replay fixtures (make export-slr, make replay-fixtures)')

const STAFF_REPLY = 'Cüzdanınız bulununca size haber vereceğiz.'

test('sign → citizen confirms → staff approves and replies → kiosk shows it → dashboard counts it', async ({
  page: kiosk,
  context,
}) => {
  await kiosk.goto('/sahne?replay=cuzdan')
  await kiosk.getByRole('button', { name: 'Başlat' }).click()
  await expect(kiosk.getByRole('status').filter({ hasText: 'Anlaşıldı' })).toContainText('Cüzdan')

  await kiosk.getByRole('button', { name: 'Talebi gönder' }).click()
  await expect(kiosk.getByRole('region', { name: 'Talebiniz bu mu?' })).toBeVisible()
  await kiosk.getByRole('button', { name: 'Evet, doğru' }).click()
  await expect(kiosk.getByText('Talebiniz görevliye gitti.')).toBeVisible()

  const staff = await context.newPage()
  await staff.goto('/staff')
  const queue = staff.getByRole('list', { name: 'Onay bekleyen talepler' })
  await expect(queue.getByRole('listitem')).toHaveCount(1)
  await staff.getByRole('button', { name: 'Talebi Kaydet' }).click()
  await expect(staff.getByRole('list', { name: 'Kaydedilen talepler' }).getByRole('listitem')).toHaveCount(1)
  await expect(staff.getByText('Onay bekleyen talep yok.')).toBeVisible()

  await staff.getByLabel('Yazarak yanıtla').fill(STAFF_REPLY)
  await staff.getByRole('button', { name: 'Gönder' }).click()
  const reply = kiosk.getByRole('region', { name: 'Görevliden yanıt' })
  await expect(reply).toBeVisible()
  await reply.getByRole('button', { name: 'Yazı ve resim' }).click()
  await expect(reply).toContainText('Cüzdan')

  const dashboard = await context.newPage()
  await dashboard.goto('/dashboard')
  const live = dashboard.getByRole('region', { name: 'Bu cihazda canlı kullanım' })
  await expect(live.getByText('Kaydedilen talep').locator('xpath=following-sibling::p[1]')).toHaveText('1')
  await expect(live.getByRole('list', { name: 'Konulara göre talepler' })).toContainText('Kayıp Eşya Bürosu')
  await expect(live.getByRole('row', { name: /Talep taslağı \(toplam\)/ })).not.toContainText('henüz yok')
})
