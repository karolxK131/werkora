import { expect, test } from '@playwright/test'
import { GRID, clickPage, elements, openPdf, pageToScreen, setView, state } from './helpers'

test.beforeEach(async ({ page }) => {
  await openPdf(page, 'plan-a3.pdf')
  await setView(page, { zoom: 1.4, rotation: 0 })
})

async function place(page: any, id: string, pts: [number, number][]) {
  await page.getByTestId(`lib-${id}`).click()
  for (const [x, y] of pts) await clickPage(page, GRID * x, GRID * y)
  await page.keyboard.press('Escape')
  await page.keyboard.press('Escape')
}

async function drawRoom(page: any, pts: [number, number][]) {
  await page.keyboard.press('u')
  for (const [x, y] of pts) await clickPage(page, GRID * x, GRID * y)
  await page.keyboard.press('Enter')
}

test('obrys pomieszczenia przypisuje punkty, nazwa i powierzchnia trafiają do zestawienia', async ({ page }) => {
  await place(page, 'el.gn.1', [[60, 50], [70, 45], [150, 50]])
  // skala deklarowana 1:50 – powierzchnia szacunkowa
  await page.evaluate(() => (window as any).__planer.getState().exec('Skala', (d: any) => { const k = d.pageOrder[0]; d.pages[k].calibration = { p1: { x: 0, y: 0 }, p2: { x: 0, y: 0 }, realLengthMm: 0, mmPerPt: 50 * 25.4 / 72, method: 'declared-scale', scaleDenominator: 50 } }))
  await drawRoom(page, [[50, 30], [100, 30], [100, 60], [50, 60]])
  await expect(page.getByTestId('props-room')).toBeVisible()
  await expect(page.getByTestId('el-room')).toHaveCount(1)
  await page.getByTestId('prop-room-name').fill('Kuchnia')
  await page.getByTestId('prop-room-name').press('Enter')
  await expect(page.getByTestId('room-name')).toHaveText('Kuchnia')
  await expect(page.getByTestId('prop-room-points')).toHaveText('2')
  // 50 × 30 kratek po 2,5 mm na papierze w 1:50 = 6,25 m × 3,75 m = 23,44 m²
  await expect(page.getByTestId('prop-room-area')).toHaveText('≈ 23,44 m²')
  const rooms = await state<{ name: string }[]>(page, 's => s.project.rooms')
  expect(rooms.map((r) => r.name)).toEqual(['Kuchnia'])
  const syms = (await elements(page)).filter((e) => e.type === 'symbol')
  expect(syms.filter((s) => s.props.roomId).length).toBe(2)
  // zestawienie
  await page.keyboard.press('Escape')
  await page.getByRole('tab', { name: 'Zestawienie' }).click()
  const row = page.getByTestId('report-rooms').locator('tr', { hasText: 'Kuchnia' })
  await expect(row).toContainText('≈23,44')
  await expect(row.locator('td').last()).toHaveText('2')
})

test('przeciągnięcie wierzchołka obrysu obejmuje kolejny punkt; cofnięcie przywraca', async ({ page }) => {
  await place(page, 'el.gn.1', [[60, 50], [112, 50]])
  await drawRoom(page, [[50, 30], [100, 30], [100, 60], [50, 60]])
  await page.keyboard.press('Escape') // wyjście z narzędzia, zaznaczenie zostaje
  await expect(page.getByTestId('handle-vertex')).toHaveCount(4)
  const from = await pageToScreen(page, GRID * 100, GRID * 60)
  const to = await pageToScreen(page, GRID * 120, GRID * 60)
  const from2 = await pageToScreen(page, GRID * 100, GRID * 30)
  const to2 = await pageToScreen(page, GRID * 120, GRID * 30)
  for (const [a, b] of [[from, to], [from2, to2]] as const) {
    await page.mouse.move(a.x, a.y)
    await page.mouse.down()
    await page.mouse.move((a.x + b.x) / 2, b.y, { steps: 3 })
    await page.mouse.move(b.x, b.y, { steps: 3 })
    await page.mouse.up()
  }
  const outline = (await elements(page)).find((e) => e.type === 'room')
  expect(outline.points[2].x).toBeCloseTo(GRID * 120, 4)
  await expect(page.getByTestId('prop-room-points')).toHaveText('2')
  await page.keyboard.press('Control+z')
  await page.keyboard.press('Control+z')
  await expect(page.getByTestId('prop-room-points')).toHaveText('1')
})

test('ustawienia projektu: wysokość tras i naddatek zmieniają zestawienie materiałów; skala symboli', async ({ page }) => {
  // kalibracja 1 pt = 10 mm
  await page.evaluate(() => (window as any).__planer.getState().exec('Skala', (d: any) => { const k = d.pageOrder[0]; d.pages[k].calibration = { p1: { x: 0, y: 0 }, p2: { x: 100, y: 0 }, realLengthMm: 1000, mmPerPt: 10, method: 'two-point' } }))
  await place(page, 'el.gn.1', [[60, 50], [90, 50]])
  // trasa od portu do portu
  await page.keyboard.press('t')
  const portY = GRID * 50 - (2.6 * 72) / 25.4
  await clickPage(page, GRID * 60, portY + 1)
  await clickPage(page, GRID * 90, portY + 1)
  await page.keyboard.press('Enter')
  await page.getByTestId('prop-line-cable').fill('YDYp 3×2,5')
  await page.getByTestId('prop-line-cable').press('Enter')
  await page.keyboard.press('Escape')
  await page.keyboard.press('Escape')
  await expect(page.getByTestId('project-settings')).toBeVisible()
  await page.getByTestId('set-route-height').fill('30')
  await page.getByTestId('set-route-height').press('Enter')
  await page.getByTestId('set-end-reserve').fill('0')
  await page.getByTestId('set-end-reserve').press('Enter')
  await page.getByTestId('set-waste').fill('0')
  await page.getByTestId('set-waste').press('Enter')
  // trasa na wysokości gniazd: brak pionów; długość w rzucie = 30 kratek × 2,5 mm × 72/25,4 pt × 10 mm
  const len = (30 * GRID * 10) / 1000
  await page.getByRole('tab', { name: 'Zestawienie' }).click()
  const mat = page.getByTestId('report-materials').locator('tr', { hasText: 'YDYp 3×2,5' })
  await expect(mat).toContainText(`${Math.ceil(len)} m`)
  // trasa pod stropem 250 cm: + 2 × 2,2 m pionów
  await page.getByRole('tab', { name: 'Właściwości' }).click()
  await page.getByTestId('set-route-height').fill('250')
  await page.getByTestId('set-route-height').press('Enter')
  await page.getByRole('tab', { name: 'Zestawienie' }).click()
  await expect(mat).toContainText(`${Math.ceil(len + 4.4)} m`)
  await expect(page.getByTestId('report-materials')).toContainText('Puszka instalacyjna')
  // skala symboli
  await page.getByRole('tab', { name: 'Właściwości' }).click()
  await page.getByTestId('set-symbol-scale').fill('0.7')
  await page.getByTestId('set-symbol-scale').press('Enter')
  await page.getByTestId('btn-apply-scale').click()
  const scales = (await elements(page)).filter((e) => e.type === 'symbol').map((e) => e.scale)
  expect(scales).toEqual([0.7, 0.7])
  await place(page, 'el.gn.1', [[120, 50]])
  const last = (await elements(page)).filter((e) => e.type === 'symbol').pop()
  expect(last.scale).toBe(0.7)
})
