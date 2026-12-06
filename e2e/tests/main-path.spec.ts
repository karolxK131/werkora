import { expect, type Browser, type Page, test } from '@playwright/test'

// Główna ścieżka MVP: karta tygodniowa → zatwierdzenie → blokada miesiąca → ewidencja → koszt pracy.
// Dane startowe: seed.py (pracownik od 19.10.2026, 50 zł/h, tydzień 19.10 zatwierdzony).
const PASSWORD = 'E2e-Haslo-2026!'

async function as(browser: Browser, role: string): Promise<Page> {
  const page = await (await browser.newContext()).newPage()
  await page.goto('/login')
  await page.locator('input[type=email]').fill(`${role}@e2e.pl`)
  await page.locator('input[type=password]').fill(PASSWORD)
  await page.locator('button[type=submit]').click()
  await expect(page.getByText('Dzień dobry')).toBeVisible()
  return page
}

test.describe.configure({ mode: 'serial' })

test('pracownik wypełnia tydzień wg harmonogramu i wysyła kartę', async ({ browser }) => {
  const page = await as(browser, 'employee')
  await page.goto('/karta/2026-10-26')
  await page.getByRole('button', { name: 'Wypełnij wg harmonogramu' }).click()
  await expect(page.getByText('40:00 h').first()).toBeVisible()
  await page.getByRole('button', { name: 'Wyślij do zatwierdzenia' }).click()
  await expect(page.getByText('Karta czeka na zatwierdzenie.')).toBeVisible()
})

test('kierownik zatwierdza kartę', async ({ browser }) => {
  const page = await as(browser, 'manager')
  await page.goto('/zatwierdzanie')
  await page.getByText('Jan Kowalski').first().waitFor()
  await page.getByLabel('Zaznacz karty bez ostrzeżeń').check()
  await page.getByRole('button', { name: /Zatwierdź zaznaczone/ }).click()
  await expect(page.getByText('Brak kart czekających na zatwierdzenie.')).toBeVisible()
})

test('pracownik nie widzi kosztów ani zarządzania miesiącem', async ({ browser }) => {
  const page = await as(browser, 'employee')
  await expect(page.getByRole('link', { name: 'Koszty pracy' })).toHaveCount(0)
  const r = await page.request.get('/api/v1/costs/2026-10')
  expect(r.status()).toBe(403)
})

test('administrator blokuje październik, ewidencja powstaje i zostaje potwierdzona', async ({ browser }) => {
  const page = await as(browser, 'admin')
  await page.goto('/miesiac/2026-10')
  await page.getByRole('button', { name: 'Zablokuj miesiąc' }).click()
  await page.getByRole('button', { name: 'Zablokuj', exact: true }).click()
  await expect(page.getByRole('button', { name: 'Odblokuj' })).toBeVisible()
  await page.getByRole('button', { name: /Potwierdź wszystkie/ }).click()
  await expect(page.getByRole('button', { name: /Potwierdź wszystkie/ })).toHaveCount(0)
})

test('szef widzi zamrożony koszt 80 h × 50 zł i pulpit', async ({ browser }) => {
  const page = await as(browser, 'owner')
  await expect(page.getByTestId('dashboard')).toBeVisible()
  await page.goto('/koszty/2026-10')
  await expect(page.getByText('Zamrożone')).toBeVisible()
  await expect(page.getByText(/4\s?000,00 PLN/).first()).toBeVisible()
})

test('pracownik pobiera swoją potwierdzoną ewidencję', async ({ browser }) => {
  const page = await as(browser, 'employee')
  const link = page.getByRole('link', { name: /październik 2026 \(PDF\)/ })
  await expect(link).toBeVisible()
  const r = await page.request.get((await link.getAttribute('href'))!)
  expect(r.status()).toBe(200)
  expect(r.headers()['content-type']).toContain('application/pdf')
})
