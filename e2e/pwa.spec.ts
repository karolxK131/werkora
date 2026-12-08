import { expect, test, type Page } from '@playwright/test'
import { collectErrors, state } from './helpers'

/** Zdjęcie testowe wygenerowane w przeglądarce (ciemna ramka i ukośna linia na jasnym tle). */
async function makeImage(page: Page, type: 'image/jpeg' | 'image/png', w: number, h: number): Promise<Buffer> {
  const b64 = await page.evaluate(([type, w, h]) => {
    const c = document.createElement('canvas')
    c.width = w
    c.height = h
    const g = c.getContext('2d')!
    g.fillStyle = '#eee'
    g.fillRect(0, 0, w, h)
    g.strokeStyle = '#000'
    g.lineWidth = 20
    g.strokeRect(40, 40, w - 80, h - 80)
    g.beginPath()
    g.moveTo(40, 40)
    g.lineTo(w - 40, h - 40)
    g.stroke()
    return c.toDataURL(type as string, 0.92).split(',')[1]!
  }, [type, w, h] as const)
  return Buffer.from(b64, 'base64')
}

async function openBuffer(page: Page, name: string, mimeType: string, buffer: Buffer) {
  const chooser = page.waitForEvent('filechooser')
  await page.getByTestId('btn-open').click()
  await (await chooser).setFiles({ name, mimeType, buffer })
}

test('zdjęcie JPG staje się stroną planu: renderuje się, można je skalibrować i wyeksportować', async ({ page }) => {
  await page.addInitScript(() => ((window as any).__planerNoFsApi = true))
  const errors = await collectErrors(page)
  await page.goto('/')
  const jpg = await makeImage(page, 'image/jpeg', 1600, 1200)
  await openBuffer(page, 'IMG_0001.jpg', 'image/jpeg', jpg)
  await expect(page.getByTestId('pdf-base')).toHaveAttribute('data-rendering', '0')
  const info = await state<{ name: string; src: string; w: number; h: number }>(page, 's => { const p = Object.values(s.project.pages)[0]; return { name: s.project.name, src: s.project.sources[0].fileName, w: p.width, h: p.height } }')
  expect(info).toEqual({ name: 'IMG_0001', src: 'IMG_0001.jpg', w: 1600, h: 1200 })
  // obraz został narysowany (ciemne piksele ramki)
  const dark = await page.getByTestId('pdf-base').evaluate((c: HTMLCanvasElement) => {
    const d = c.getContext('2d')!.getImageData(0, 0, c.width, c.height).data
    let n = 0
    for (let i = 0; i < d.length; i += 4) if (d[i]! < 80) n++
    return n
  })
  expect(dark).toBeGreaterThan(5000)
  // kalibracja: przekątna 2000 px = 5 m
  await page.evaluate(() => {
    const st = (window as any).__planer.getState()
    st.exec('Kalibracja', (d: any) => {
      const p = d.pages[st.currentPage]
      p.calibration = { p1: { x: 0, y: 0 }, p2: { x: 1600, y: 1200 }, realLengthMm: 5000, mmPerPt: 2.5, method: 'two-point' }
    })
  })
  expect(await state(page, 's => s.project.pages[s.currentPage].calibration.mmPerPt')).toBe(2.5)
  // eksport PDF
  await page.getByTestId('btn-export').click()
  const download = page.waitForEvent('download')
  await page.getByTestId('export-go').click()
  const file = await (await download).path()
  const head = (await import('node:fs')).readFileSync(file).subarray(0, 5).toString()
  expect(head).toBe('%PDF-')
  expect(errors).toEqual([])
})

test('PNG z przezroczystością i duże zdjęcie (zmniejszane do 6000 px)', async ({ page }) => {
  await page.goto('/')
  await openBuffer(page, 'szkic.png', 'image/png', await makeImage(page, 'image/png', 800, 500))
  await expect(page.getByTestId('pdf-base')).toHaveAttribute('data-rendering', '0')
  await openBuffer(page, 'duze.jpg', 'image/jpeg', await makeImage(page, 'image/jpeg', 8000, 3000))
  await expect(page.getByTestId('page-indicator')).toHaveText('2 / 2')
  const sizes = await state<number[][]>(page, 's => s.project.pageOrder.map(k => [s.project.pages[k].width, s.project.pages[k].height])')
  expect(sizes).toEqual([[800, 500], [6000, 2250]])
})

test('aplikacja instalowalna: manifest, ikony i praca offline po pierwszym uruchomieniu', async ({ page, context }) => {
  await page.goto('/')
  const manifestHref = await page.locator('link[rel="manifest"]').getAttribute('href')
  const manifest = await (await page.request.get(new URL(manifestHref!, page.url()).href)).json()
  expect(manifest.display).toBe('standalone')
  expect(manifest.icons.map((i: { sizes: string }) => i.sizes)).toEqual(expect.arrayContaining(['192x192', '512x512']))
  for (const icon of manifest.icons) expect((await page.request.get(new URL(icon.src, page.url()).href)).ok()).toBe(true)
  // service worker zainstalowany i kontroluje stronę
  await page.evaluate(() => navigator.serviceWorker.ready)
  await page.reload()
  await expect.poll(() => page.evaluate(() => !!navigator.serviceWorker.controller)).toBe(true)
  // bez internetu program nadal się uruchamia
  await context.setOffline(true)
  await page.reload()
  await expect(page.getByTestId('empty-state')).toBeVisible()
  await expect(page.locator('html')).toHaveAttribute('data-ready', '1')
  await context.setOffline(false)
})
