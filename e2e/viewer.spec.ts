import { expect, test } from '@playwright/test'
import { collectErrors, openFile, openPdf, state } from './helpers'

test('aplikacja startuje bez błędów', async ({ page }) => {
  const errors = await collectErrors(page)
  await page.goto('/')
  await expect(page.getByText('Przeciągnij tutaj plik PDF')).toBeVisible()
  expect(errors).toEqual([])
})

test('import jednostronicowego PDF i renderowanie', async ({ page }) => {
  const errors = await collectErrors(page)
  await openPdf(page, 'plan-a3.pdf')
  await expect(page.getByTestId('page-indicator')).toHaveText('1 / 1')
  const pages = await state<{ w: number; h: number }[]>(page, 's => Object.values(s.project.pages).map(p => ({w: p.width, h: p.height}))')
  expect(pages).toHaveLength(1)
  expect(pages[0]!.w).toBeCloseTo(1190.55, 1)
  // canvas ma niebiałe piksele (rzut został narysowany)
  const dark = await page.getByTestId('pdf-base').evaluate((c: HTMLCanvasElement) => {
    const d = c.getContext('2d')!.getImageData(0, 0, c.width, c.height).data
    let n = 0
    for (let i = 0; i < d.length; i += 4) if (d[i]! < 100) n++
    return n
  })
  expect(dark).toBeGreaterThan(1000)
  expect(errors).toEqual([])
})

test('oryginalne bajty PDF pozostają nienaruszone (SHA-256)', async ({ page }) => {
  await openPdf(page, 'plan-a3.pdf')
  const { createHash } = await import('node:crypto')
  const { readFileSync } = await import('node:fs')
  const { fixture } = await import('./helpers')
  const expected = createHash('sha256').update(readFileSync(fixture('plan-a3.pdf'))).digest('hex')
  const got = await state<string>(page, 's => s.project.sources[0].sha256')
  expect(got).toBe(expected)
  const len = await state<number>(page, 's => Object.values(s.sources)[0].bytes.byteLength')
  expect(len).toBe(readFileSync(fixture('plan-a3.pdf')).byteLength)
})

test('wielostronicowy PDF: przełączanie stron przyciskami, klawiszami i miniaturami', async ({ page }) => {
  await openPdf(page, 'multipage.pdf')
  await expect(page.getByTestId('page-indicator')).toHaveText('1 / 3')
  await page.getByTestId('btn-next-page').click()
  await expect(page.getByTestId('page-indicator')).toHaveText('2 / 3')
  await page.keyboard.press('PageDown')
  await expect(page.getByTestId('page-indicator')).toHaveText('3 / 3')
  await expect(page.getByTestId('btn-next-page')).toBeDisabled()
  const keys = await state<string[]>(page, 's => s.project.pageOrder')
  await page.getByTestId('tab-pages').click()
  await page.getByTestId(`thumb-${keys[0]}`).click()
  await expect(page.getByTestId('page-indicator')).toHaveText('1 / 3')
  // strona 3 ma inny rozmiar (A4 pionowo)
  const w3 = await state<number>(page, 's => s.project.pages[s.project.pageOrder[2]].width')
  expect(w3).toBeCloseTo(595.28, 1)
})

test('zoom, dopasowanie i obrót widoku', async ({ page }) => {
  await openPdf(page, 'plan-a3.pdf')
  const ws = page.getByTestId('workspace')
  const z0 = Number(await ws.getAttribute('data-zoom'))
  await page.getByTestId('btn-zoom-in').click()
  await expect.poll(async () => Number(await ws.getAttribute('data-zoom'))).toBeCloseTo(z0 * 1.25, 3)
  // kółko myszy zoomuje do kursora
  const box = (await ws.boundingBox())!
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2)
  await page.mouse.wheel(0, -400)
  await expect.poll(async () => Number(await ws.getAttribute('data-zoom'))).toBeGreaterThan(z0 * 1.5)
  await page.getByTestId('btn-fit').click()
  await expect.poll(async () => Number(await ws.getAttribute('data-zoom'))).toBeCloseTo(z0, 3)
  await page.getByTestId('btn-rot-right').click()
  await expect(ws).toHaveAttribute('data-rotation', '90')
  await page.keyboard.press('Shift+L')
  await expect(ws).toHaveAttribute('data-rotation', '0')
})

test('przesuwanie widoku środkowym przyciskiem i rączką', async ({ page }) => {
  await openPdf(page, 'plan-a3.pdf')
  const getPan = () => state<number[]>(page, 's => { const v = s.views[s.currentPage]; return [v.panX, v.panY] }')
  const [x0, y0] = await getPan()
  const box = (await page.getByTestId('workspace').boundingBox())!
  await page.mouse.move(box.x + 300, box.y + 300)
  await page.mouse.down({ button: 'middle' })
  await page.mouse.move(box.x + 400, box.y + 350, { steps: 5 })
  await page.mouse.up({ button: 'middle' })
  const [x1, y1] = await getPan()
  expect(x1! - x0!).toBeCloseTo(100, 0)
  expect(y1! - y0!).toBeCloseTo(50, 0)
  await page.keyboard.press('h')
  await page.mouse.move(box.x + 400, box.y + 350)
  await page.mouse.down()
  await page.mouse.move(box.x + 350, box.y + 350, { steps: 3 })
  await page.mouse.up()
  const [x2] = await getPan()
  expect(x2! - x1!).toBeCloseTo(-50, 0)
})

test('duże powiększenie renderuje warstwę detalu w pełnej rozdzielczości', async ({ page }) => {
  await openPdf(page, 'plan-a3.pdf')
  await page.evaluate(() => {
    const st = (window as any).__planer.getState()
    st.setZoom(8)
  })
  const detail = page.locator('[data-testid="pdf-detail"] canvas')
  await expect(detail).toHaveCount(1)
  const ratio = await detail.evaluate((c: HTMLCanvasElement) => c.width / parseFloat(c.style.width))
  expect(ratio).toBeGreaterThanOrEqual(7.9) // ≥ zoom × DPR
})

test('strona z /Rotate 90 i przesuniętym CropBox wyświetla się w orientacji dokumentu', async ({ page }) => {
  await openPdf(page, 'rotated.pdf')
  const p = await state<{ width: number; height: number; rotate: number }>(page, 's => s.project.pages[s.currentPage]')
  expect(p.rotate).toBe(90)
  expect(p.width).toBeCloseTo(420, 3)
  expect(p.height).toBeCloseTo(600, 3)
})

test('niepoprawny plik daje czytelny komunikat', async ({ page }) => {
  await page.goto('/')
  const chooser = page.waitForEvent('filechooser')
  await page.getByTestId('btn-open').click()
  await (await chooser).setFiles({ name: 'zly.pdf', mimeType: 'application/pdf', buffer: Buffer.from('to nie jest pdf') })
  await expect(page.getByTestId('status')).toContainText('nie jest poprawnym dokumentem PDF')
})

test('ponowny import tego samego pliku nie dubluje stron', async ({ page }) => {
  await openPdf(page, 'multipage.pdf')
  await openFile(page, 'multipage.pdf')
  await expect(page.getByTestId('status')).toContainText('już w projekcie')
  expect(await state<number>(page, 's => s.project.pageOrder.length')).toBe(3)
})
