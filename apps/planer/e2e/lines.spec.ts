import { expect, test } from '@playwright/test'
import { GRID, clickPage, elements, openPdf, pageToScreen, setView, state } from './helpers'

test.beforeEach(async ({ page }) => {
  await openPdf(page, 'plan-a3.pdf')
  await setView(page, { zoom: 1.4, rotation: 0 })
})

async function place(page: any, id: string, pts: [number, number][]) {
  await page.getByTestId(`lib-${id}`).click()
  for (const [x, y] of pts) await clickPage(page, GRID * x, GRID * y)
  await page.keyboard.press('Escape') // wyjście z narzędzia
  await page.keyboard.press('Escape') // odznaczenie
}

test('trasa od punktu do punktu przykleja się do symboli i dziedziczy obwód; połączenie podąża przy przesuwaniu', async ({ page }) => {
  await place(page, 'el.gn.1', [[60, 50], [90, 50]])
  // obwód dla pierwszego gniazda
  await clickPage(page, GRID * 60, GRID * 49.6)
  await page.getByTestId('prop-circuit').fill('O1')
  await page.getByTestId('prop-circuit').press('Enter')
  await page.keyboard.press('Escape')
  const els0 = await elements(page)
  const port = async (id: string) => state<{ x: number; y: number }>(page, `s => { const e = s.project.elements['${id}']; return { x: e.x, y: e.y } }`)
  void port
  // trasa: start przy porcie G1, punkt pośredni, koniec przy porcie G2
  await page.keyboard.press('t')
  const portY = GRID * 50 - (2.6 * 72) / 25.4 // port gniazda ~ środek granic
  await clickPage(page, GRID * 60, portY + 1)
  await clickPage(page, GRID * 75, GRID * 40)
  await clickPage(page, GRID * 90, portY + 1)
  await page.keyboard.press('Enter')
  let els = await elements(page)
  const route = els.find((e) => e.type === 'line')
  expect(route.kind).toBe('route')
  expect(route.points).toHaveLength(3)
  expect(route.fromElementId).toBe(els0[0].id)
  expect(route.toElementId).toBe(els0[1].id)
  expect(route.circuitId).toBeTruthy()
  // połączenie logiczne narzędziem C
  await page.keyboard.press('c')
  await clickPage(page, GRID * 60, GRID * 49.6)
  await clickPage(page, GRID * 90, GRID * 49.6)
  els = await elements(page)
  const conn = els.find((e) => e.type === 'line' && e.kind === 'connection')
  expect(conn).toBeTruthy()
  await page.keyboard.press('Escape')
  // przesunięcie G2 strzałką – końce trasy i połączenia idą za nim
  await clickPage(page, GRID * 90, GRID * 49.6)
  await page.keyboard.press('Shift+ArrowDown')
  els = await elements(page)
  const g2 = els.find((e) => e.id === els0[1].id)
  expect(g2.y).toBeCloseTo(GRID * 60, 6)
  const r2 = els.find((e) => e.id === route.id)
  const c2 = els.find((e) => e.id === conn.id)
  expect(r2.points[2].y - route.points[2].y).toBeCloseTo(GRID * 10, 6)
  expect(r2.points[1]).toEqual(route.points[1])
  expect(c2.points[1].y - conn.points[1].y).toBeCloseTo(GRID * 10, 6)
})

test('linia pomocnicza z Shift (kąt 15°), styl i cofanie', async ({ page }) => {
  await page.keyboard.press('l')
  await clickPage(page, GRID * 50, GRID * 50)
  const p = await pageToScreen(page, GRID * 80, GRID * 52)
  await page.keyboard.down('Shift')
  await page.mouse.click(p.x, p.y)
  await page.keyboard.up('Shift')
  await page.keyboard.press('Enter')
  let line = (await elements(page))[0]
  expect(line.kind).toBe('auxiliary')
  expect(line.points[1].y).toBeCloseTo(GRID * 50, 6) // przyciągnięte do poziomu
  await page.getByTestId('prop-line-dash').selectOption('dotted')
  await page.getByTestId('prop-line-width').fill('2')
  await page.getByTestId('prop-line-width').press('Enter')
  line = (await elements(page))[0]
  expect(line.style).toMatchObject({ dash: 'dotted', width: 2 })
  await page.keyboard.press('Escape')
  await page.keyboard.press('Control+z')
  await page.keyboard.press('Control+z')
  expect((await elements(page))[0].style.dash).toBe('dashed')
  await page.keyboard.press('Control+z')
  expect(await elements(page)).toHaveLength(0)
})

test('kalibracja dwupunktowa na podziałce 5 m i pomiary dokładne', async ({ page }) => {
  await setView(page, { zoom: 0.75, rotation: 0 })
  // podziałka w fixture: od x=60 do x=60+5000 mm w 1:50 = 283,46 pt, y = 60 + 8000 mm w 1:50 + 40
  const MM = 72 / 25.4
  const y = 60 + (8000 * MM) / 50 + 40
  await page.getByTestId('btn-calibrate').click()
  await clickPage(page, 60, y, ['Alt'])
  await clickPage(page, 60 + (5000 * MM) / 50, y, ['Alt'])
  await page.getByTestId('calibration-length').fill('5')
  await page.getByTestId('calibration-length').press('Enter')
  await page.getByTestId('calibration-apply').click()
  await expect(page.getByTestId('scale-accuracy')).toHaveText(/dokładny/)
  const mmPerPt = await state<number>(page, 's => s.project.pages[s.currentPage].calibration.mmPerPt')
  expect(mmPerPt).toBeCloseTo((50 * 25.4) / 72, 1)
  // pomiar 10 m (dwie podziałki)
  await page.keyboard.press('m')
  await clickPage(page, 60, 300, ['Alt'])
  await clickPage(page, 60 + (10000 * MM) / 50, 300, ['Alt'])
  await page.keyboard.press('Enter')
  await expect(page.getByTestId('measure-value')).toHaveText(/^10,0\d m$/)
  // pole 5 × 4 m
  await page.keyboard.press('Escape')
  await page.keyboard.press('p')
  const w = (5000 * MM) / 50
  const h = (4000 * MM) / 50
  for (const [x, yy] of [[100, 100], [100 + w, 100], [100 + w, 100 + h], [100, 100 + h]]) await clickPage(page, x!, yy!, ['Alt'])
  await page.keyboard.press('Enter')
  await expect(page.getByTestId('measure-value')).toHaveText(/^(19,9\d|20,0\d) m²$/)
})

test('skala deklarowana oznacza wyniki jako szacunkowe', async ({ page }) => {
  await setView(page, { zoom: 0.75, rotation: 0 })
  await page.getByTestId('declared-scale').fill('50')
  await page.getByTestId('declared-scale').press('Enter')
  await expect(page.getByTestId('scale-accuracy')).toHaveText(/szacunkowy/)
  await page.keyboard.press('m')
  await clickPage(page, 100, 300, ['Alt'])
  await clickPage(page, 100 + 72, 300, ['Alt'])
  await page.keyboard.press('Enter')
  await expect(page.getByTestId('measure-value')).toHaveText('≈ 1,27 m')
})

test('legenda pokazuje użyte symbole z liczbą sztuk i aktualizuje się', async ({ page }) => {
  await place(page, 'el.gn.1', [[60, 50], [70, 50]])
  await place(page, 'el.l.1', [[80, 50]])
  await page.getByTestId('btn-legend').click()
  const legend = page.getByTestId('el-legend')
  await expect(legend).toContainText('Gniazdo pojedyncze z uziemieniem (2 szt.)')
  await expect(legend).toContainText('Łącznik jednobiegunowy (1 szt.)')
  await page.keyboard.press('Escape')
  await place(page, 'el.gn.1', [[100, 50]])
  await expect(legend).toContainText('(3 szt.)')
})
