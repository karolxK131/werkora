import { expect, test, type Page } from '@playwright/test'
import { elements, openPdf, pageToScreen, setView } from './helpers'

// plan-dom.pdf (scripts/make-fixtures.mjs, drawHouse): rzut 1:50 jak z biura projektów – ściany to dwa kontury
// 1,44 pt z kreskowaniem, do tego meble, grzejniki, wymiary, osie. 1 cm = 10·72/25,4/50 pt, początek (140; 120) pt.
const CM = (10 * 72) / 25.4 / 50
const X = (cm: number) => 140 + cm * CM
const Y = (cm: number) => 120 + cm * CM
const HALF = 1.44 / 2 // lico = krawędź konturu od strony pomieszczenia
// ściana nośna 25 cm na x = 600 cm: lico od kuchni i od pokoju dziennego
const KITCHEN_FACE = X(612.5) + HALF
const LIVING_FACE = X(587.5) - HALF

test.beforeEach(async ({ page }) => {
  await openPdf(page, 'plan-dom.pdf')
  await setView(page, { zoom: 1.4, rotation: 0 })
  await expect.poll(() => page.evaluate(() => (window as any).__planerWalls((window as any).__planer.getState().currentPage)), { timeout: 15000 }).toBeGreaterThan(10)
  await page.getByTestId('lib-el.gn.1').click()
})

async function hover(page: Page, x: number, y: number) {
  const p = await pageToScreen(page, x, y)
  await page.mouse.move(p.x - 4, p.y - 4)
  await page.mouse.move(p.x, p.y)
  return p
}

const symbols = async (page: Page) => (await elements(page)).filter((e) => e.type === 'symbol') as { x: number; y: number; rotation: number }[]

test('ściana z dwóch konturów: gniazdo kliknięte ok. 25 cm od ściany trafia na lico i patrzy do pomieszczenia', async ({ page }) => {
  // podgląd wykrytych ścian widoczny przy wstawianiu
  await expect(page.getByTestId('detected-walls-strong')).toHaveCount(1)
  const p = await hover(page, KITCHEN_FACE + 15, Y(200))
  await expect(page.getByTestId('snap-wall')).toHaveCount(1)
  await page.mouse.click(p.x, p.y)
  // kursor w murze (bliżej lica od kuchni) – symbol i tak skierowany do kuchni, nie w stronę kursora
  const q = await hover(page, KITCHEN_FACE - 3, Y(250))
  await page.mouse.click(q.x, q.y)
  // pokój dzienny, ok. 18 cm nad dolną ścianą zewnętrzną
  const r = await hover(page, X(300), Y(860))
  await page.mouse.click(r.x, r.y)
  const s = await symbols(page)
  expect(s).toHaveLength(3)
  expect(Math.abs(s[0]!.x - KITCHEN_FACE)).toBeLessThan(0.3)
  expect(s[0]!.rotation).toBe(90)
  expect(Math.abs(s[1]!.x - KITCHEN_FACE)).toBeLessThan(0.3)
  expect(s[1]!.rotation).toBe(90)
  expect(Math.abs(s[2]!.y - (Y(877.5) - HALF))).toBeLessThan(0.3)
  expect(s[2]!.rotation).toBe(0)
  expect(LIVING_FACE).toBeLessThan(KITCHEN_FACE)
})

test('meble i wymiary nie są ścianami', async ({ page }) => {
  // przy kanapie (cienki kontur mebla), przy linii wymiarowej w pokoju, przy łóżku – brak przyklejenia
  for (const [x, y] of [
    [X(300), Y(300) - 5],
    [X(400), Y(700) - 4],
    [X(1100) + 3, Y(700)],
  ] as const) {
    await hover(page, x, y)
    await expect(page.getByTestId('snap-wall')).toHaveCount(0)
  }
  const p = await hover(page, X(300), Y(300) - 5)
  await page.mouse.click(p.x, p.y)
  await expect(page.getByTestId('status')).toContainText('Brak ściany w pobliżu')
})
