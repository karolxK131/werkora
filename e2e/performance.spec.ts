import { expect, test } from '@playwright/test'
import { openFile, state } from './helpers'

test('duży dokument (50 stron A1): pierwsza strona < 3 s, przełączanie stron płynne', async ({ page }) => {
  await page.goto('/')
  const t0 = Date.now()
  await openFile(page, 'large-50xA1.pdf')
  await expect(page.getByTestId('page-indicator')).toHaveText('1 / 50')
  await expect(page.getByTestId('pdf-base')).toHaveAttribute('data-rendering', '0')
  const firstPage = Date.now() - t0
  console.log(`Pierwsza strona: ${firstPage} ms`)
  expect(firstPage).toBeLessThan(3000)
  const t1 = Date.now()
  for (let i = 0; i < 5; i++) await page.keyboard.press('PageDown')
  await expect(page.getByTestId('page-indicator')).toHaveText('6 / 50')
  await expect(page.getByTestId('pdf-base')).toHaveAttribute('data-rendering', '0')
  console.log(`5 przełączeń stron: ${Date.now() - t1} ms`)
  expect(Date.now() - t1).toBeLessThan(5000)
})

test('2000 symboli na stronie: przesuwanie widoku ≥ 30 FPS, cofanie natychmiastowe', async ({ page }) => {
  await page.goto('/')
  await openFile(page, 'plan-a3.pdf')
  await expect(page.getByTestId('pdf-base')).toHaveAttribute('data-rendering', '0')
  const ids = ['el.gn.1', 'el.gn.2', 'el.l.1', 'el.l.sch', 'el.o.wyp', 'el.o.oprawa', 'el.t.lan', 'el.c.dym']
  const tAdd = await page.evaluate(async (ids) => {
    const st = (window as any).__planer.getState()
    const t = performance.now()
    st.exec('masowe', (d: any) => {
      for (let i = 0; i < 2000; i++) {
        const id = `perf${i}`
        d.elements[id] = { id, type: 'symbol', symbolId: ids[i % ids.length], page: st.currentPage, layerId: 'L-elektryka', x: 40 + (i % 50) * 22, y: 40 + Math.floor(i / 50) * 19, rotation: (i % 4) * 90, scale: 1, numberManual: true, number: `P${i}`, props: { custom: {} } }
        d.order.push(id)
      }
    })
    await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)))
    return performance.now() - t
  }, ids)
  console.log(`Dodanie i render 2000 symboli: ${tAdd.toFixed(0)} ms`)
  await expect(page.getByTestId('el-symbol')).toHaveCount(2000)
  const fps = await page.evaluate(async () => {
    const st = (window as any).__planer.getState()
    let frames = 0
    const start = performance.now()
    await new Promise<void>((resolve) => {
      const step = () => {
        const s = (window as any).__planer.getState()
        const v = s.views[s.currentPage]
        st.setView({ ...v, panX: v.panX + 3, panY: v.panY + 1 })
        frames++
        if (performance.now() - start < 1500) requestAnimationFrame(step)
        else resolve()
      }
      requestAnimationFrame(step)
    })
    return (frames * 1000) / (performance.now() - start)
  })
  console.log(`Przesuwanie widoku z 2000 symbolami: ${fps.toFixed(1)} FPS`)
  expect(fps).toBeGreaterThanOrEqual(30)
  // powiększanie klatka po klatce – tak działa szczypanie dwoma palcami na tablecie
  const zoomFps = await page.evaluate(async () => {
    const st = (window as any).__planer.getState()
    let frames = 0
    const start = performance.now()
    await new Promise<void>((resolve) => {
      const step = () => {
        const t = performance.now() - start
        st.zoomBy(t < 750 ? 1.01 : 1 / 1.01, { x: 400, y: 300 })
        frames++
        if (t < 1500) requestAnimationFrame(step)
        else resolve()
      }
      requestAnimationFrame(step)
    })
    return (frames * 1000) / (performance.now() - start)
  })
  console.log(`Powiększanie (szczypanie) z 2000 symbolami: ${zoomFps.toFixed(1)} FPS`)
  expect(zoomFps).toBeGreaterThanOrEqual(30)
  const tUndo = await page.evaluate(async () => {
    const t = performance.now()
    ;(window as any).__planer.getState().undo()
    await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)))
    return performance.now() - t
  })
  console.log(`Cofnięcie 2000 symboli: ${tUndo.toFixed(0)} ms`)
  expect(tUndo).toBeLessThan(1000)
  expect(await state<number>(page, 's => Object.keys(s.project.elements).length')).toBe(0)
})
