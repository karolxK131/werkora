import { expect, test } from '@playwright/test'
import { GRID, clickPage, collectErrors, elements, openPdf, pageToScreen, setView, state } from './helpers'

test.beforeEach(async ({ page }) => {
  await openPdf(page, 'plan-a3.pdf')
})

test('wstawienie symbolu kliknięciem: pozycja w przestrzeni strony niezależna od zoomu i obrotu widoku', async ({ page }) => {
  const errors = await collectErrors(page)
  await page.getByTestId('lib-el.gn.1').click()
  const cases: [number, 0 | 90 | 180 | 270][] = [[0.25, 0], [1, 0], [4, 0], [1, 90], [2, 180], [4, 270]]
  let i = 0
  for (const [zoom, rotation] of cases) {
    await setView(page, { zoom, rotation })
    // punkt na siatce, widoczny przy każdym zoomie (blisko środka strony)
    const target = { x: GRID * (80 + i * 2), y: GRID * 60 }
    // przy dużym zoomie centrujemy widok na punkcie
    await page.evaluate(([x, y]) => {
      const st = (window as any).__planer.getState()
      const s = (window as any).__planerPageToScreen(x, y)
      const ws = document.querySelector('[data-testid="workspace"]')!.getBoundingClientRect()
      const v = st.views[st.currentPage]
      st.setView({ ...v, panX: v.panX + (ws.left + ws.width / 2 - s.x), panY: v.panY + (ws.top + ws.height / 2 - s.y) })
    }, [target.x, target.y])
    await clickPage(page, target.x, target.y)
    const els = await elements(page)
    expect(els).toHaveLength(i + 1)
    const el = els[i]
    expect(el.x).toBeCloseTo(target.x, 6)
    expect(el.y).toBeCloseTo(target.y, 6)
    expect(el.symbolId).toBe('el.gn.1')
    i++
  }
  expect(errors).toEqual([])
})

test('przeciągnięcie symbolu z biblioteki na plan', async ({ page }) => {
  const target = await pageToScreen(page, GRID * 50, GRID * 40)
  const src = page.getByTestId('lib-el.l.sch')
  const dt = await page.evaluateHandle(() => new DataTransfer())
  await src.dispatchEvent('dragstart', { dataTransfer: dt })
  await page.getByTestId('interaction-layer').dispatchEvent('dragover', { dataTransfer: dt, clientX: target.x, clientY: target.y })
  await page.getByTestId('interaction-layer').dispatchEvent('drop', { dataTransfer: dt, clientX: target.x, clientY: target.y })
  const els = await elements(page)
  expect(els).toHaveLength(1)
  expect(els[0].symbolId).toBe('el.l.sch')
  expect(els[0].x).toBeCloseTo(GRID * 50, 6)
  expect(els[0].number).toBe('Ł1')
})

test('przesuwanie myszą z przyciąganiem, obrót klawiszem R, cofnij/ponów', async ({ page }) => {
  await page.getByTestId('lib-el.gn.1').click()
  await setView(page, { zoom: 2, rotation: 0 })
  await clickPage(page, GRID * 60, GRID * 40)
  await page.keyboard.press('Escape') // wyjście z wstawiania
  await expect.poll(() => state(page, 's => s.tool')).toBe('select')
  const a = await pageToScreen(page, GRID * 60, GRID * 39.5)
  // cel z dala od ścian rysunku (gniazdo przykleiłoby się do ściany działowej y ≈ 315 pt)
  const b = await pageToScreen(page, GRID * 70.2, GRID * 41.6)
  await page.mouse.move(a.x, a.y)
  await page.mouse.down()
  await page.mouse.move(b.x, b.y, { steps: 8 })
  await page.mouse.up()
  let el = (await elements(page))[0]
  expect(el.x).toBeCloseTo(GRID * 70, 6)
  expect(el.y).toBeCloseTo(GRID * 42, 6)
  await page.keyboard.press('r')
  el = (await elements(page))[0]
  expect(el.rotation).toBe(90)
  await page.keyboard.press('Control+z')
  expect((await elements(page))[0].rotation).toBe(0)
  await page.keyboard.press('Control+z')
  expect((await elements(page))[0].x).toBeCloseTo(GRID * 60, 6)
  await page.keyboard.press('Control+y')
  await page.keyboard.press('Control+y')
  el = (await elements(page))[0]
  expect(el.x).toBeCloseTo(GRID * 70, 6)
  expect(el.rotation).toBe(90)
})

test('zaznaczanie ramką, kopiuj/wklej, duplikuj, usuń', async ({ page }) => {
  await page.getByTestId('lib-el.gn.2').click()
  await setView(page, { zoom: 1.5, rotation: 0 })
  for (const k of [0, 1, 2]) await clickPage(page, GRID * (50 + k * 10), GRID * 50)
  await page.keyboard.press('Escape')
  // ramka od lewej do prawej obejmuje dwa pierwsze
  const a = await pageToScreen(page, GRID * 45, GRID * 40)
  const b = await pageToScreen(page, GRID * 65, GRID * 55)
  await page.mouse.move(a.x, a.y)
  await page.mouse.down()
  await page.mouse.move(b.x, b.y, { steps: 5 })
  await page.mouse.up()
  expect(await state<string[]>(page, 's => s.selection')).toHaveLength(2)
  await page.keyboard.press('Control+c')
  await page.keyboard.press('Control+v')
  let els = await elements(page)
  expect(els).toHaveLength(5)
  expect(els.map((e) => e.number)).toEqual(['G1', 'G2', 'G3', 'G4', 'G5'])
  await page.keyboard.press('Control+d')
  expect(await elements(page)).toHaveLength(7)
  await page.keyboard.press('Delete')
  els = await elements(page)
  expect(els).toHaveLength(5)
  await page.keyboard.press('Control+a')
  await page.keyboard.press('Delete')
  expect(await elements(page)).toHaveLength(0)
  await page.keyboard.press('Control+z')
  expect(await elements(page)).toHaveLength(5)
})

test('uchwyt obrotu i skali na zaznaczonym symbolu', async ({ page }) => {
  await page.getByTestId('lib-el.o.oprawa').click()
  await setView(page, { zoom: 4, rotation: 0 })
  const c = { x: GRID * 80, y: GRID * 60 }
  await page.evaluate(([x, y]) => {
    const st = (window as any).__planer.getState()
    const s = (window as any).__planerPageToScreen(x, y)
    const ws = document.querySelector('[data-testid="workspace"]')!.getBoundingClientRect()
    const v = st.views[st.currentPage]
    st.setView({ ...v, panX: v.panX + (ws.left + ws.width / 2 - s.x), panY: v.panY + (ws.top + ws.height / 2 - s.y) })
  }, [c.x, c.y])
  await clickPage(page, c.x, c.y)
  await page.keyboard.press('Escape')
  await clickPage(page, c.x, c.y)
  const h = (await page.getByTestId('handle-rotate').boundingBox())!
  const center = await pageToScreen(page, c.x, c.y)
  await page.mouse.move(h.x + h.width / 2, h.y + h.height / 2)
  await page.mouse.down()
  // przeciągnięcie uchwytu na prawo od środka = obrót o 90°
  await page.mouse.move(center.x + 80, center.y, { steps: 10 })
  await page.mouse.up()
  expect((await elements(page))[0].rotation).toBe(90)
  const sh = (await page.getByTestId('handle-scale').boundingBox())!
  const sx = sh.x + sh.width / 2
  const sy = sh.y + sh.height / 2
  await page.mouse.move(sx, sy)
  await page.mouse.down()
  await page.mouse.move(center.x + (sx - center.x) * 2, center.y + (sy - center.y) * 2, { steps: 10 })
  await page.mouse.up()
  expect((await elements(page))[0].scale).toBeCloseTo(2, 1)
})

test('panel właściwości: numer ręczny, pozycja, obwód, pomieszczenie, parametr dodatkowy', async ({ page }) => {
  await page.getByTestId('lib-el.gn.1').click()
  await setView(page, { zoom: 1.5, rotation: 0 })
  await clickPage(page, GRID * 50, GRID * 50)
  await clickPage(page, GRID * 60, GRID * 50)
  await page.keyboard.press('Escape')
  await clickPage(page, GRID * 50, GRID * 49.5)
  await expect(page.getByTestId('props-symbol')).toBeVisible()
  await page.getByTestId('prop-number').fill('G10')
  await page.getByTestId('prop-number').press('Enter')
  await page.getByTestId('prop-x').fill('300')
  await page.getByTestId('prop-x').press('Enter')
  await page.getByTestId('prop-circuit').fill('O3')
  await page.getByTestId('prop-circuit').press('Enter')
  await page.getByTestId('prop-room').fill('Kuchnia')
  await page.getByTestId('prop-room').press('Enter')
  await page.getByTestId('prop-height').fill('110')
  await page.getByTestId('prop-height').press('Enter')
  await page.getByTestId('custom-new-key').fill('Producent')
  await page.getByTestId('custom-add').click()
  await page.getByTestId('custom-Producent').fill('Kontakt-Simon')
  await page.getByTestId('custom-Producent').press('Enter')
  const el = (await elements(page))[0]
  expect(el).toMatchObject({ number: 'G10', numberManual: true, x: 300 })
  expect(el.props).toMatchObject({ mountingHeightCm: 110, custom: { Producent: 'Kontakt-Simon' } })
  const proj = await state<any>(page, 's => ({ circuits: s.project.circuits, rooms: s.project.rooms })')
  expect(proj.circuits[0].label).toBe('O3')
  expect(proj.rooms[0].name).toBe('Kuchnia')
  expect(el.props.circuitId).toBe(proj.circuits[0].id)
  // przenumerowanie nie rusza numeru ręcznego
  await page.keyboard.press('Escape')
  await page.getByTestId('btn-renumber').click()
  const nums = (await elements(page)).map((e) => e.number)
  expect(nums).toEqual(['G10', 'G1'])
})

test('ukryta warstwa nie jest renderowana ani zaznaczana, zablokowana nie jest edytowalna', async ({ page }) => {
  await page.getByTestId('lib-el.gn.1').click()
  await clickPage(page, GRID * 50, GRID * 50)
  await page.keyboard.press('Escape')
  await page.getByTestId('tab-layers').click()
  await expect(page.getByTestId('el-symbol')).toHaveCount(1)
  await page.getByTestId('layer-vis-L-elektryka').click()
  await expect(page.getByTestId('el-symbol')).toHaveCount(0)
  await page.getByTestId('layer-vis-L-elektryka').click()
  await page.getByTestId('layer-lock-L-elektryka').click()
  await clickPage(page, GRID * 50, GRID * 49.5)
  expect(await state<string[]>(page, 's => s.selection')).toHaveLength(0)
})
