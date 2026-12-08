import { expect, test, type CDPSession, type Page } from '@playwright/test'
import { GRID, collectErrors, elements, fixture, pageToScreen, setView, state } from './helpers'

// iPad w poziomie: ekran dotykowy, węższy układ z wysuwanymi panelami
test.use({ viewport: { width: 1024, height: 768 }, hasTouch: true })

type Pt = { x: number; y: number }

/** Zdarzenia dotyku przez CDP – Playwright nie ma wielodotyku (szczypania). */
class Touch {
  constructor(private cdp: CDPSession) {}
  static async create(page: Page) {
    return new Touch(await page.context().newCDPSession(page))
  }
  private send(type: 'touchStart' | 'touchMove' | 'touchEnd', pts: Pt[]) {
    return this.cdp.send('Input.dispatchTouchEvent', { type, touchPoints: pts.map((p, i) => ({ x: p.x, y: p.y, id: i, radiusX: 4, radiusY: 4, force: 1 })) })
  }
  async tap(p: Pt) {
    await this.send('touchStart', [p])
    await this.send('touchEnd', [])
  }
  async press(p: Pt, ms: number) {
    await this.send('touchStart', [p])
    await new Promise((r) => setTimeout(r, ms))
    await this.send('touchEnd', [])
  }
  async drag(from: Pt, to: Pt, steps = 8) {
    await this.send('touchStart', [from])
    for (let i = 1; i <= steps; i++) await this.send('touchMove', [{ x: from.x + ((to.x - from.x) * i) / steps, y: from.y + ((to.y - from.y) * i) / steps }])
    await this.send('touchEnd', [])
  }
  async pinch(center: Pt, fromDist: number, toDist: number, steps = 10) {
    const at = (d: number) => [{ x: center.x - d / 2, y: center.y }, { x: center.x + d / 2, y: center.y }]
    await this.send('touchStart', at(fromDist))
    for (let i = 1; i <= steps; i++) await this.send('touchMove', at(fromDist + ((toDist - fromDist) * i) / steps))
    await this.send('touchEnd', [])
  }
}

async function open(page: Page, name = 'plan-a3.pdf') {
  await page.goto('/')
  const chooser = page.waitForEvent('filechooser')
  await page.getByTestId('empty-open').click()
  await (await chooser).setFiles(fixture(name))
  await expect(page.getByTestId('pdf-base')).toHaveAttribute('data-rendering', '0')
}

const view = (page: Page) => state<{ zoom: number; panX: number; panY: number }>(page, 's => s.views[s.currentPage]')

test('układ tabletu: panele wysuwane przyciskami, wybór symbolu chowa bibliotekę', async ({ page }) => {
  const errors = await collectErrors(page)
  await open(page)
  const left = page.locator('.panel-left')
  await expect(page.getByTestId('btn-drawer-left')).toBeVisible()
  // panel schowany poza ekranem
  expect((await left.boundingBox())!.x).toBeLessThan(-100)
  await page.getByTestId('btn-drawer-left').click()
  await expect.poll(async () => (await left.boundingBox())!.x).toBeGreaterThanOrEqual(0)
  await page.getByTestId('lib-el.gn.1').click()
  await expect.poll(async () => (await left.boundingBox())!.x).toBeLessThan(-100)
  // panel właściwości z prawej
  await page.getByTestId('btn-drawer-right').click()
  await expect(page.getByTestId('right-tabs')).toBeInViewport()
  await page.getByTestId('drawer-scrim').click({ position: { x: 20, y: 200 } })
  await expect(page.getByTestId('drawer-scrim')).toHaveCount(0)
  // przyciski narzędzi mają co najmniej 40 px (cel dotyku)
  const btn = await page.getByTestId('btn-undo').boundingBox()
  expect(btn!.height).toBeGreaterThanOrEqual(40)
  expect(errors).toEqual([])
})

test('dotyk: szczypanie powiększa, przeciąganie jednym palcem po pustym miejscu przesuwa widok', async ({ page }) => {
  await open(page)
  const t = await Touch.create(page)
  const ws = (await page.getByTestId('workspace').boundingBox())!
  const c = { x: ws.x + ws.width / 2, y: ws.y + ws.height / 2 }
  const v0 = await view(page)
  await t.pinch(c, 100, 300)
  const v1 = await view(page)
  expect(v1.zoom / v0.zoom).toBeGreaterThan(2.5)
  expect(v1.zoom / v0.zoom).toBeLessThan(3.5)
  await t.pinch(c, 300, 150)
  const v2 = await view(page)
  expect(v2.zoom / v1.zoom).toBeCloseTo(0.5, 1)
  // przesuwanie jednym palcem (narzędzie zaznaczania, puste miejsce)
  await t.drag(c, { x: c.x + 120, y: c.y + 60 })
  const v3 = await view(page)
  expect(v3.panX - v2.panX).toBeCloseTo(120, 0)
  expect(v3.panY - v2.panY).toBeCloseTo(60, 0)
  expect(await elements(page)).toHaveLength(0)
})

test('dotyk: stuknięcie wstawia symbol, przeciągnięcie go przesuwa, przytrzymanie otwiera menu', async ({ page }) => {
  await open(page)
  await setView(page, { zoom: 1, rotation: 0 })
  const t = await Touch.create(page)
  await page.evaluate(() => (window as any).__planer.getState().setActiveSymbol('el.gn.1'))
  const p = await pageToScreen(page, GRID * 100, GRID * 60)
  await t.tap(p)
  await expect.poll(async () => (await elements(page)).length).toBe(1)
  await page.keyboard.press('Escape')
  await expect.poll(() => state(page, 's => s.tool')).toBe('select')
  // przeciągnięcie palcem chwyconego symbolu przesuwa go (a nie widok)
  const v0 = await view(page)
  const el0 = (await elements(page))[0]
  const sp = await pageToScreen(page, el0.x, el0.y - 4)
  await t.drag(sp, { x: sp.x + 60, y: sp.y })
  const el1 = (await elements(page))[0]
  expect(el1.x - el0.x).toBeGreaterThan(40)
  expect((await view(page)).panX).toBe(v0.panX)
  // przytrzymanie – menu kontekstowe z zaznaczonym elementem
  const sp2 = await pageToScreen(page, el1.x, el1.y - 4)
  await t.press(sp2, 750)
  await expect(page.getByTestId('context-menu')).toBeVisible()
  expect(await state(page, 's => s.selection.length')).toBe(1)
})

test('dotyk: trasa stuknięciami, podwójne stuknięcie kończy', async ({ page }) => {
  await open(page)
  await setView(page, { zoom: 1, rotation: 0 })
  const t = await Touch.create(page)
  await page.keyboard.press('t')
  for (const [x, y] of [[60, 40], [90, 40]] as const) {
    await t.tap(await pageToScreen(page, GRID * x, GRID * y))
    await page.waitForTimeout(450) // pojedyncze stuknięcia (bez wykrycia podwójnego)
  }
  const end = await pageToScreen(page, GRID * 90, GRID * 70)
  await t.tap(end)
  await page.waitForTimeout(80)
  await t.tap(end)
  await expect.poll(async () => (await elements(page)).filter((e) => e.type === 'line').length).toBe(1)
  const route = (await elements(page)).find((e) => e.type === 'line')
  expect(route.points).toHaveLength(3)
})
