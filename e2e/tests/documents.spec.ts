import { expect, type Browser, type Page, test } from '@playwright/test'

// Dokumenty pracownika: administrator dodaje badania z plikiem w kartotece, termin widać w „Terminach dokumentów”,
// a pracownik widzi dokument na swoim koncie. Dane: seed.py (Jan Kowalski).
const PASSWORD = 'E2e-Haslo-2026!'
const PDF = Buffer.from('%PDF-1.4\n%e2e\n')

async function as(browser: Browser, role: string): Promise<Page> {
  const page = await (await browser.newContext()).newPage()
  await page.goto('/login')
  await page.locator('input[type=email]').fill(`${role}@e2e.pl`)
  await page.locator('input[type=password]').fill(PASSWORD)
  await page.locator('button[type=submit]').click()
  await expect(page.getByText('Dzień dobry')).toBeVisible()
  return page
}

test('administrator dodaje badania z plikiem, a termin pojawia się na liście', async ({ browser }) => {
  const page = await as(browser, 'admin')
  await page.goto('/pracownicy')
  await page.getByText('Kowalski').first().click()
  await page.getByRole('button', { name: 'Dodaj dokument' }).click()
  await page.getByLabel('Nazwa').fill('Badania okresowe')
  const soon = new Date(Date.now() + 10 * 86_400_000).toISOString().slice(0, 10)
  await page.getByLabel('Ważny do').fill(soon)
  await page.locator('input[type=file]').setInputFiles({ name: 'badania.pdf', mimeType: 'application/pdf', buffer: PDF })
  await page.getByRole('button', { name: 'Zapisz' }).click()
  const row = page.getByTestId('document-row').filter({ hasText: 'Badania okresowe' })
  await expect(row).toContainText('kończy się')
  await expect(row.getByRole('link', { name: 'badania.pdf' })).toBeVisible()
  await page.goto('/dokumenty')
  await expect(page.getByTestId('expiring-row').filter({ hasText: 'Jan Kowalski' })).toContainText('Badania okresowe')
})

test('pracownik widzi swój dokument na koncie', async ({ browser }) => {
  const page = await as(browser, 'employee')
  await page.goto('/konto')
  await expect(page.getByText('Moje dokumenty')).toBeVisible()
  await expect(page.getByRole('link', { name: 'badania.pdf' })).toBeVisible()
})
