import { expect, test } from '@playwright/test'
import { GRID, clickPage, collectErrors, elements, openPdf, pageToScreen } from './helpers'

test.beforeEach(async ({ page }) => {
  await openPdf(page, 'plan-a3.pdf')
})

test('pasek ulubionych: dodanie gwiazdką, wstawienie kliknięciem i klawiszem, usunięcie, zapis po odświeżeniu', async ({ page }) => {
  const errors = await collectErrors(page)
  const bar = page.getByTestId('fav-bar')
  await expect(bar.getByTestId('fav-el.gn.1')).toBeVisible()

  // symbol z grupy PN-EN 60617 – wyszukiwanie, gwiazdka
  await page.getByTestId('lib-search').fill('nadprądowy')
  await page.getByTestId('lib-fav-pn.a.mcb').click()
  await expect(bar.getByTestId('fav-pn.a.mcb')).toBeVisible()
  await expect(page.getByTestId('lib-fav-pn.a.mcb')).toHaveAttribute('aria-pressed', 'true')

  // kliknięcie na pasku włącza wstawianie
  await bar.getByTestId('fav-pn.a.mcb').click()
  await clickPage(page, GRID * 40, GRID * 40)
  let els = await elements(page)
  expect(els.at(-1).symbolId).toBe('pn.a.mcb')

  // klawisz 1 = pierwszy ulubiony
  await page.keyboard.press('Escape')
  await page.keyboard.press('1')
  await clickPage(page, GRID * 60, GRID * 40)
  els = await elements(page)
  expect(els.at(-1).symbolId).toBe('el.gn.1')

  // usunięcie z paska
  await page.keyboard.press('Escape')
  await bar.getByTestId('fav-el.gn.1').hover()
  await bar.getByTestId('fav-remove-el.gn.1').click()
  await expect(bar.getByTestId('fav-el.gn.1')).toHaveCount(0)

  await page.reload()
  await expect(page.getByTestId('fav-bar').getByTestId('fav-pn.a.mcb')).toBeVisible()
  await expect(page.getByTestId('fav-bar').getByTestId('fav-el.gn.1')).toHaveCount(0)
  expect(errors).toEqual([])
})

test('przeciągnięcie z biblioteki na pasek, zmiana kolejności i z paska na plan', async ({ page }) => {
  const bar = page.getByTestId('fav-bar')
  await page.getByTestId('left-tabs').getByText('PN-EN 60617: oświetlenie').click()
  const dt = await page.evaluateHandle(() => new DataTransfer())
  const first = await bar.getByTestId('fav-el.gn.1').boundingBox()
  await page.getByTestId('lib-pn.o.na').dispatchEvent('dragstart', { dataTransfer: dt })
  await bar.dispatchEvent('dragover', { dataTransfer: dt, clientX: first!.x + 2, clientY: first!.y + 5 })
  await bar.dispatchEvent('drop', { dataTransfer: dt, clientX: first!.x + 2, clientY: first!.y + 5 })
  const ids = await bar.locator('[data-testid^="fav-"][draggable]').evaluateAll((xs) => xs.map((x) => x.getAttribute('data-testid')))
  expect(ids[0]).toBe('fav-pn.o.na')

  // przeniesienie lampy sodowej na koniec paska
  const dt2 = await page.evaluateHandle(() => new DataTransfer())
  const box = await bar.boundingBox()
  await bar.getByTestId('fav-pn.o.na').dispatchEvent('dragstart', { dataTransfer: dt2 })
  await bar.dispatchEvent('dragover', { dataTransfer: dt2, clientX: box!.x + box!.width - 4, clientY: box!.y + 10 })
  await bar.dispatchEvent('drop', { dataTransfer: dt2, clientX: box!.x + box!.width - 4, clientY: box!.y + 10 })
  const ids2 = await bar.locator('[data-testid^="fav-"][draggable]').evaluateAll((xs) => xs.map((x) => x.getAttribute('data-testid')))
  expect(ids2.at(-1)).toBe('fav-pn.o.na')
  expect(ids2.filter((x) => x === 'fav-pn.o.na')).toHaveLength(1)

  // z paska na plan
  const target = await pageToScreen(page, GRID * 50, GRID * 50)
  const dt3 = await page.evaluateHandle(() => new DataTransfer())
  await bar.getByTestId('fav-pn.o.na').dispatchEvent('dragstart', { dataTransfer: dt3 })
  await page.getByTestId('interaction-layer').dispatchEvent('dragover', { dataTransfer: dt3, clientX: target.x, clientY: target.y })
  await page.getByTestId('interaction-layer').dispatchEvent('drop', { dataTransfer: dt3, clientX: target.x, clientY: target.y })
  const els = await elements(page)
  expect(els.at(-1).symbolId).toBe('pn.o.na')
  expect(els.at(-1).x).toBeCloseTo(GRID * 50, 6)
})
