import { expect, test, type Page } from '@playwright/test'
import { GRID, clickPage, elements, openPdf, pageToScreen, setView } from './helpers'

// plan-a3.pdf (scripts/make-fixtures.mjs): ściana działowa pionowa x ≈ 343,46 pt, pozioma y ≈ 315,12 pt (od x ≈ 343,46)
const INNER_X = 60 + (5000 * 72) / 25.4 / 50
const INNER_Y = 60 + (4500 * 72) / 25.4 / 50

test.beforeEach(async ({ page }) => {
  await openPdf(page, 'plan-a3.pdf')
  await setView(page, { zoom: 1.4, rotation: 0 })
})

/** Najeżdża kursorem (podgląd przykleja się do ściany) i klika. */
async function placeAt(page: Page, x: number, y: number, expectWall = true, alt = false) {
  const p = await pageToScreen(page, x, y)
  await page.mouse.move(p.x - 5, p.y - 5)
  await page.mouse.move(p.x, p.y)
  if (expectWall) await expect(page.getByTestId('snap-wall')).toHaveCount(1)
  if (alt) await page.keyboard.down('Alt')
  await page.mouse.click(p.x, p.y)
  if (alt) await page.keyboard.up('Alt')
}

const symbols = async (page: Page) => (await elements(page)).filter((e) => e.type === 'symbol') as { x: number; y: number; rotation: number }[]

test('gniazdo przykleja się do ściany z rysunku PDF i obraca do pomieszczenia', async ({ page }) => {
  await page.getByTestId('lib-el.gn.1').click()
  await placeAt(page, INNER_X + 6, 200) // ściana działowa od strony kuchni
  await placeAt(page, INNER_X - 6, 200) // ta sama ściana od strony salonu
  await placeAt(page, 450, INNER_Y - 6) // ściana pozioma od strony kuchni (nad nią)
  await placeAt(page, 450, INNER_Y + 6) // od strony sypialni
  const s = await symbols(page)
  expect(s).toHaveLength(4)
  expect(s[0]!.x).toBeCloseTo(INNER_X, 1)
  expect(s[0]!.y).toBeCloseTo(200, 1)
  expect(s[1]!.x).toBeCloseTo(INNER_X, 1)
  expect(s[2]!.y).toBeCloseTo(INNER_Y, 1)
  expect(s.map((e) => e.rotation)).toEqual([90, 270, 0, 180])
})

test('Alt wstawia symbol bez przyklejania; przycisk Ściany wyłącza przyklejanie', async ({ page }) => {
  await page.getByTestId('lib-el.gn.1').click()
  await placeAt(page, INNER_X + 6, 250, true, true)
  await page.getByTestId('snap-walls').click()
  await placeAt(page, INNER_X + 6, 280, false)
  await expect(page.getByTestId('snap-wall')).toHaveCount(0)
  const s = await symbols(page)
  expect(s.map((e) => e.rotation)).toEqual([0, 0])
  expect(s.every((e) => Math.abs(e.x - INNER_X) > 3)).toBe(true)
})

test('przeciągnięty łącznik przykleja się do obrysu pomieszczenia', async ({ page }) => {
  // obrys narysowany w programie (w kuchni, z dala od ścian PDF): x 425..567 pt, y 113..227 pt
  await page.keyboard.press('u')
  for (const [x, y] of [[60, 16], [80, 16], [80, 32], [60, 32]] as const) await clickPage(page, GRID * x, GRID * y)
  await page.keyboard.press('Enter')
  await page.keyboard.press('Escape')
  await page.keyboard.press('Escape')
  await page.getByTestId('lib-el.l.1').click()
  await placeAt(page, 500, 170, false, true) // swobodnie w środku pomieszczenia
  await page.keyboard.press('Escape')
  await page.keyboard.press('Escape')
  await page.keyboard.press('v')
  const from = await pageToScreen(page, 500, 165.5) // w środek symbolu (rysowany w stronę −y)
  const to = await pageToScreen(page, GRID * 80 - 5, 200)
  await page.mouse.move(from.x, from.y)
  await page.mouse.down()
  await page.mouse.move((from.x + to.x) / 2, (from.y + to.y) / 2, { steps: 4 })
  await page.mouse.move(to.x, to.y, { steps: 4 })
  await expect(page.getByTestId('snap-wall')).toHaveCount(1)
  await page.mouse.up()

  const [s] = await symbols(page)
  expect(s!.x).toBeCloseTo(GRID * 80, 1)
  expect(s!.rotation).toBe(270) // prawa ściana – symbol skierowany w lewo, do pomieszczenia
  await page.keyboard.press('Control+z')
  expect((await symbols(page))[0]!.rotation).toBe(0)
})
