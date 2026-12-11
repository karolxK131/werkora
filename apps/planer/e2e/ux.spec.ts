import { expect, test } from '@playwright/test'
import { GRID, clickPage, elements, fixture, openPdf, pageToScreen, setView } from './helpers'

test('menu kontekstowe: obrót, duplikowanie, zaznaczenie wszystkich tego typu, usuwanie', async ({ page }) => {
  await openPdf(page, 'plan-a3.pdf')
  await setView(page, { zoom: 1.4, rotation: 0 })
  await page.getByTestId('lib-el.gn.1').click()
  await clickPage(page, GRID * 60, GRID * 50)
  await clickPage(page, GRID * 70, GRID * 50)
  await page.keyboard.press('Escape')
  await page.keyboard.press('Escape')
  const p = await pageToScreen(page, GRID * 60, GRID * 49.6)
  await page.mouse.click(p.x, p.y, { button: 'right' })
  await page.getByTestId('ctx-rotate').click()
  expect((await elements(page))[0].rotation).toBe(90)
  await page.mouse.click(p.x, p.y, { button: 'right' })
  await page.getByTestId('ctx-duplicate').click()
  expect(await elements(page)).toHaveLength(3)
  await page.mouse.click(p.x, p.y, { button: 'right' })
  await page.getByTestId('ctx-select-type').click()
  await page.mouse.click(p.x, p.y, { button: 'right' })
  await page.getByTestId('ctx-delete').click()
  expect(await elements(page)).toHaveLength(0)
})

test('okno skrótów klawiaturowych (F1)', async ({ page }) => {
  await page.goto('/')
  await expect(page.locator('html')).toHaveAttribute('data-ready', '1')
  await page.keyboard.press('F1')
  await expect(page.getByTestId('shortcuts-help')).toContainText('Cofnij')
  await expect(page.getByTestId('shortcuts-help')).toContainText('Trasa przewodu')
})

test('ekran startowy: przycisk otwierania i wskazówki pierwszych kroków', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByTestId('empty-state')).toContainText('Skalibruj')
  const chooser = page.waitForEvent('filechooser')
  await page.getByTestId('empty-open').click()
  await (await chooser).setFiles(fixture('plan-a3.pdf'))
  await expect(page.getByTestId('pdf-base')).toHaveAttribute('data-rendering', '0')
  await expect(page.getByTestId('empty-state')).toHaveCount(0)
})

test('pasek stanu pokazuje aktywne narzędzie i podpowiedź; przyciski narzędzi mają dostępne nazwy', async ({ page }) => {
  await openPdf(page, 'plan-a3.pdf')
  await expect(page.getByTestId('status-tool')).toContainText('Zaznaczanie')
  await page.keyboard.press('t')
  await expect(page.getByTestId('status-tool')).toContainText('Trasa przewodu')
  await expect(page.getByTestId('tool-route')).toHaveAttribute('aria-pressed', 'true')
  await expect(page.getByRole('button', { name: 'Obrys pomieszczenia' })).toBeVisible()
})
