import { expect, type Browser, type Page, test } from '@playwright/test'

// Zadania po MVP: tablica Kanban (przeciąganie) i kalendarz terminów. Dane: seed.py (projekt P-1 z trzema zadaniami).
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

test('kierownik przeciąga zadanie na tablicy, a zmiana zostaje po odświeżeniu', async ({ browser }) => {
  const page = await as(browser, 'manager')
  await page.goto('/projekty')
  await page.getByText('Hala A').first().click()
  await page.getByText('Tablica', { exact: true }).click()
  const review = page.getByTestId('column-review')
  await expect(page.getByTestId('column-todo').getByText('Pomiary')).toBeVisible()
  await page.getByTestId('column-todo').getByText('Pomiary').dragTo(review)
  await expect(review.getByText('Pomiary')).toBeVisible()
  await page.reload()
  await page.getByText('Tablica', { exact: true }).click()
  await expect(page.getByTestId('column-review').getByText('Pomiary')).toBeVisible()
  await expect(page.getByTestId('column-todo').getByText('Pomiary')).toHaveCount(0)
  // kolejność w kolumnie: „Montaż rozdzielnicy” przed „Pomiary” po upuszczeniu na kartę
  await page.getByTestId('column-todo').getByText('Montaż rozdzielnicy')
    .dragTo(page.getByTestId('column-review').getByText('Pomiary'))
  await expect(page.getByTestId('column-review').getByTestId('board-card').first()).toContainText('Montaż rozdzielnicy')
})

test('pracownik widzi termin zadania w kalendarzu', async ({ browser }) => {
  const page = await as(browser, 'employee')
  await page.goto('/moje-zadania')
  await page.getByText('Kalendarz', { exact: true }).click()
  const due = new Date(Date.now() + 2 * 86_400_000)   // seed: termin za 2 dni
  if (due.getMonth() !== new Date().getMonth()) await page.getByRole('button', { name: 'Następny miesiąc' }).click()
  const item = page.getByTestId('calendar-item').filter({ hasText: 'Dokumentacja' })
  await expect(item).toBeVisible()
  await item.click()
  await expect(page.getByText('Wykonawca: Jan Kowalski')).toBeVisible()
})
