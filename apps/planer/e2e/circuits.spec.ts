import { expect, test } from '@playwright/test'
import { GRID, clickPage, elements, openPdf, pageToScreen, setView, state } from './helpers'

const MM = 72 / 25.4

test.beforeEach(async ({ page }) => {
  await openPdf(page, 'plan-a3.pdf')
  await setView(page, { zoom: 1.4, rotation: 0 })
})

test('obwód: aktywny obwód, zasilanie z rozdzielnicy i mostek, przewód z obwodu, liczenie w panelu', async ({ page }) => {
  // obwód gniazd z podpowiedzią przewodu i zabezpieczenia
  await page.getByTestId('tab-circuits').click()
  await page.getByTestId('circuit-new-kind').selectOption('sockets')
  await page.getByTestId('btn-circuit-add').click()
  await expect(page.getByTestId('circuit-active-label')).toHaveText('O1 Gniazda')
  await expect(page.getByTestId('active-circuit')).toHaveValue(/.+/)
  const circuit = await state<{ id: string; cableType: string; protection: string }>(page, 's => s.project.circuits[0]')
  expect(circuit).toMatchObject({ cableType: 'YDYp 3×2,5', protection: 'B16' })

  // rozdzielnica (bez obwodu) i dwa gniazda (dostają aktywny obwód)
  await page.getByTestId('lib-el.r.rg').click()
  await clickPage(page, GRID * 40, GRID * 50)
  await page.getByTestId('lib-el.gn.1').click()
  await clickPage(page, GRID * 60, GRID * 50)
  await clickPage(page, GRID * 90, GRID * 50)
  await page.keyboard.press('Escape')
  await page.keyboard.press('Escape')
  const syms = (await elements(page)).filter((e) => e.type === 'symbol')
  expect(syms.map((s) => s.props.circuitId ?? null)).toEqual([null, circuit.id, circuit.id])

  // bez aktywnego obwodu trasa i tak trafia do obwodu punktu (zasilanie RG → G1, mostek G1 → G2)
  await page.getByTestId('active-circuit').selectOption('')
  const gPort = GRID * 50 - 2.6 * MM + 1
  await page.keyboard.press('t')
  await clickPage(page, GRID * 40, GRID * 50 - 2 * MM)
  await clickPage(page, GRID * 50, GRID * 40)
  await clickPage(page, GRID * 60, gPort)
  await page.keyboard.press('Enter')
  await clickPage(page, GRID * 60, gPort)
  await clickPage(page, GRID * 90, gPort)
  await page.keyboard.press('Enter')
  await page.keyboard.press('Escape')
  const routes = (await elements(page)).filter((e) => e.type === 'line')
  expect(routes).toHaveLength(2)
  expect(routes.map((r) => r.circuitId)).toEqual([circuit.id, circuit.id])
  expect(routes[0].fromElementId).toBe(syms[0].id)
  expect(routes[0].toElementId).toBe(syms[1].id)
  // mostek zaczyna się od portu G1, choć kończy się tam już trasa zasilania
  expect(routes[1].fromElementId).toBe(syms[1].id)
  expect(routes[1].toElementId).toBe(syms[2].id)

  await page.getByTestId('tab-circuits').click()
  const stats = page.getByTestId('circuit-stats-O1')
  await expect(stats).toContainText('YDYp 3×2,5 · B16 · 2 pkt')
  await expect(stats).toContainText('do RG1')
  // trasa bez własnego przewodu pokazuje przewód obwodu
  await page.getByTestId('tab-props').click()
  await clickPage(page, GRID * 75, gPort)
  await expect(page.getByTestId('prop-line-cable')).toHaveAttribute('placeholder', 'YDYp 3×2,5 (z obwodu)')
  await page.screenshot({ path: test.info().outputPath('obwody.png') })
})

test('UX obwodów: opisy tras, długość przy rysowaniu, wyróżnienie, zaznacz obwód, punkty bez obwodu, klawisze , .', async ({ page }) => {
  // skala 1:50 (jak z okna kalibracji)
  await page.evaluate(() => {
    const st = (window as any).__planer.getState()
    st.exec('Skala', (d: any) => { d.pages[st.currentPage].calibration = { p1: { x: 0, y: 0 }, p2: { x: 0, y: 0 }, realLengthMm: 0, mmPerPt: 50 * 25.4 / 72, method: 'declared-scale', scaleDenominator: 50 } })
  })
  await page.getByTestId('tab-circuits').click()
  await expect(page.getByTestId('circuit-howto')).toBeVisible()
  await page.getByTestId('circuit-new-kind').selectOption('sockets')
  await page.getByTestId('btn-circuit-add').click()
  await page.getByTestId('circuit-new-kind').selectOption('lighting')
  await page.getByTestId('btn-circuit-add').click()
  const cs = await state<{ id: string; label: string }[]>(page, 's => s.project.circuits')
  await page.getByTestId('active-circuit').selectOption(cs[0]!.id)

  // dwa gniazda w O1, jedno luzem
  await page.getByTestId('lib-el.gn.1').click()
  await clickPage(page, GRID * 60, GRID * 50)
  await clickPage(page, GRID * 90, GRID * 50)
  await page.keyboard.press('Escape')
  await page.getByTestId('active-circuit').selectOption('')
  await page.getByTestId('lib-el.gn.1').click()
  await clickPage(page, GRID * 120, GRID * 50)
  await page.keyboard.press('Escape')
  await page.keyboard.press('Escape')
  await page.getByTestId('tab-circuits').click()
  await expect(page.getByTestId('circuit-count')).toHaveText('2')
  await expect(page.getByTestId('unassigned-count')).toHaveText('1')
  await page.getByTestId('select-unassigned').click()
  expect(await state<number>(page, 's => s.selection.length')).toBe(1)
  await page.keyboard.press('Escape')

  // przy rysowaniu trasy widać długość przy kursorze
  await page.getByTestId('active-circuit').selectOption(cs[0]!.id)
  const gPort = GRID * 50 - 2.6 * MM + 1
  await page.keyboard.press('t')
  await clickPage(page, GRID * 60, gPort)
  const mid = await pageToScreen(page, GRID * 75, gPort)
  await page.mouse.move(mid.x, mid.y)
  await expect(page.getByTestId('draft-length')).toContainText(' m')
  await clickPage(page, GRID * 90, gPort)
  await page.keyboard.press('Enter')
  await page.keyboard.press('Escape')

  // opis trasy na planie i jego wyłączenie
  await expect(page.getByTestId('route-label')).toContainText('O1')
  await page.getByTestId('tab-circuits').click()
  await page.getByTestId('toggle-route-labels').uncheck()
  await expect(page.getByTestId('route-label')).toHaveCount(0)
  await page.getByTestId('toggle-route-labels').check()

  // wyróżnienie: przy aktywnym O2 elementy O1 i luźne przygaszone
  await page.getByTestId('active-circuit').selectOption(cs[1]!.id)
  await expect(page.locator('[data-dimmed="1"]')).toHaveCount(4)
  await page.getByTestId('toggle-circuit-focus').click()
  await expect(page.locator('[data-dimmed="1"]')).toHaveCount(0)
  await page.getByTestId('toggle-circuit-focus').click()

  // klawisze , . przełączają aktywny obwód
  await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur())
  await page.keyboard.press(',')
  await expect(page.getByTestId('active-circuit')).toHaveValue(cs[0]!.id)
  await page.keyboard.press('.')
  await expect(page.getByTestId('active-circuit')).toHaveValue(cs[1]!.id)

  // ⌖ zaznacza punkty i trasy obwodu
  await page.getByTestId('circuit-select-O1').click()
  expect(await state<number>(page, 's => s.selection.length')).toBe(3)
  await page.screenshot({ path: test.info().outputPath('obwody-ux.png') })
})
