import { expect, test, type Page } from '@playwright/test'
import { GRID, clickPage, elements, openFile, openPdf, pageToScreen, setView } from './helpers'

// plan-a3.pdf (scripts/make-fixtures.mjs): ściana działowa pionowa x ≈ 343,46 pt, pozioma y ≈ 315,12 pt (od x ≈ 343,46)
const INNER_X = 60 + (5000 * 72) / 25.4 / 50
const INNER_Y = 60 + (4500 * 72) / 25.4 / 50

test.beforeEach(async ({ page }, info) => {
  if (info.title.includes('zdjęci')) return
  await openPdf(page, 'plan-a3.pdf')
  await setView(page, { zoom: 1.4, rotation: 0 })
  await wallsDetected(page)
})

/** Czeka na zakończenie wykrywania ścian na bieżącej stronie (w tle, po otwarciu). */
async function wallsDetected(page: Page) {
  await expect.poll(() => page.evaluate(() => (window as any).__planerWalls((window as any).__planer.getState().currentPage)), { timeout: 15000 }).toBeGreaterThan(4)
}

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
  // przyklejone do lica ściany (kreska 1,5 pt – lico 0,75 pt od osi), od strony kursora
  expect(s[0]!.x - INNER_X).toBeGreaterThan(0.2)
  expect(s[0]!.x - INNER_X).toBeLessThan(1.3)
  expect(s[0]!.y).toBeCloseTo(200, 0)
  expect(INNER_X - s[1]!.x).toBeGreaterThan(0.2)
  expect(INNER_X - s[1]!.x).toBeLessThan(1.3)
  expect(Math.abs(s[2]!.y - INNER_Y)).toBeLessThan(1.3)
  expect(s.map((e) => e.rotation)).toEqual([90, 270, 0, 180])
})

test('symbol upuszczony z biblioteki na plan przykleja się do ściany jak kliknięcie', async ({ page }) => {
  const dt = await page.evaluateHandle(() => new DataTransfer())
  const target = await pageToScreen(page, INNER_X + 6, 200)
  await page.getByTestId('lib-el.gn.1').dispatchEvent('dragstart', { dataTransfer: dt })
  await page.getByTestId('interaction-layer').dispatchEvent('dragover', { dataTransfer: dt, clientX: target.x, clientY: target.y })
  await page.getByTestId('interaction-layer').dispatchEvent('drop', { dataTransfer: dt, clientX: target.x, clientY: target.y })
  const s = await symbols(page)
  expect(s).toHaveLength(1)
  expect(s[0]!.x - INNER_X).toBeGreaterThan(0.2)
  expect(s[0]!.x - INNER_X).toBeLessThan(1.3)
  expect(s[0]!.rotation).toBe(90)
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

test('zdjęcie planu (przechylone, z cieniem): ściany wykryte z obrazu, gniazdo przyklejone i obrócone', async ({ page }) => {
  // e2e/fixtures/plan-zdjecie.jpg: plan-a3.pdf w 100 dpi obrócony o 1,5° w lewo, rozmyty, z cieniem i szumem.
  // Ściana działowa w punkcie (469,1; 287,0) px, pozioma w (690,6; 441,2) px; 1 px = 1 pt strony.
  await page.goto('/')
  await openFile(page, 'plan-zdjecie.jpg')
  await expect(page.getByTestId('pdf-base')).toHaveAttribute('data-rendering', '0')
  await setView(page, { zoom: 1, rotation: 0 })
  await wallsDetected(page)
  await page.getByTestId('lib-el.gn.1').click()
  await placeAt(page, 469.1 + 6, 287) // ściana działowa od strony kuchni
  await placeAt(page, 690.6, 441.2 - 6) // ściana pozioma od strony kuchni
  const s = await symbols(page)
  expect(s).toHaveLength(2)
  // ściana pionowa przechylona o 1,5° – obrót ok. 90°, symbol na licu ściany
  expect(Math.abs(s[0]!.rotation - 88.5)).toBeLessThan(1.6)
  expect(Math.abs(s[0]!.x - 469.1)).toBeLessThan(3)
  expect(Math.abs(s[1]!.rotation - 358.5) % 358).toBeLessThan(1.6)
  expect(Math.abs(s[1]!.y - 441.2)).toBeLessThan(3)
})

test('Przyklej zaznaczone do ścian: punkty wstawione luzem trafiają na lico i obracają się do pomieszczenia', async ({ page }) => {
  await page.getByTestId('lib-el.gn.1').click()
  await placeAt(page, INNER_X + 12, 220, false, true) // Alt – luzem, 12 pt od ściany (kuchnia)
  await placeAt(page, INNER_X - 14, 260, false, true) // luzem po stronie salonu
  await page.keyboard.press('Escape')
  expect((await symbols(page)).map((e) => e.rotation)).toEqual([0, 0])
  await page.keyboard.press('Control+a')
  const p = await pageToScreen(page, INNER_X + 12, 220)
  await page.mouse.click(p.x, p.y, { button: 'right' })
  await page.getByTestId('ctx-snap-walls').click()
  const s = await symbols(page)
  expect(s.map((e) => e.rotation)).toEqual([90, 270])
  expect(s[0]!.x - INNER_X).toBeGreaterThan(0.2)
  expect(s[0]!.x - INNER_X).toBeLessThan(1.3)
  expect(INNER_X - s[1]!.x).toBeGreaterThan(0.2)
  expect(INNER_X - s[1]!.x).toBeLessThan(1.3)
  await expect(page.getByTestId('status')).toContainText('Przyklejono do ścian: 2')
  // jedno Ctrl+Z cofa całość
  await page.keyboard.press('Control+z')
  expect((await symbols(page)).map((e) => e.rotation)).toEqual([0, 0])
  // ten sam przycisk w panelu właściwości
  await page.getByTestId('prop-snap-walls').click()
  expect((await symbols(page)).map((e) => e.rotation)).toEqual([90, 270])
})

test('trasa od gniazda do gniazda (dwa kliknięcia) prowadzi się po ścianach przez narożnik', async ({ page }) => {
  await page.getByTestId('lib-el.gn.1').click()
  await placeAt(page, INNER_X + 6, 200) // lewa ściana kuchni
  await placeAt(page, 450, INNER_Y - 6) // dolna ściana kuchni
  await page.keyboard.press('Escape')
  await page.keyboard.press('Escape')
  const ports = await page.evaluate(() => {
    const s = (window as any).__planer.getState()
    return s.project.order.map((id: string) => s.project.elements[id]).filter((e: any) => e.type === 'symbol').map((e: any) => (window as any).__planerPort(e.id))
  })
  await page.keyboard.press('t')
  await clickPage(page, ports[0].x, ports[0].y)
  await clickPage(page, ports[1].x, ports[1].y)
  await page.keyboard.press('Enter')
  const route = (await elements(page)).find((e) => e.type === 'line')
  expect(route.points.length).toBeGreaterThanOrEqual(3)
  // droga przechodzi przy narożniku kuchni (ściana działowa × ściana pozioma)
  expect(route.points.some((p: { x: number; y: number }) => Math.abs(p.x - INNER_X) < 4 && Math.abs(p.y - INNER_Y) < 4)).toBe(true)
  // wyłączone „Trasy po ścianach” – prosto
  await page.keyboard.press('Escape')
  await page.getByTestId('snap-wall-route').click()
  await page.keyboard.press('t')
  await clickPage(page, ports[0].x, ports[0].y)
  await clickPage(page, ports[1].x, ports[1].y)
  await page.keyboard.press('Enter')
  const routes = (await elements(page)).filter((e) => e.type === 'line')
  expect(routes[1].points).toHaveLength(2)
})
