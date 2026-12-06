import { expect, type Page } from '@playwright/test'
import path from 'node:path'

export const fixture = (name: string) => path.join(import.meta.dirname, 'fixtures', name)

export async function openFile(page: Page, name: string) {
  const chooser = page.waitForEvent('filechooser')
  await page.getByTestId('btn-open').click()
  await (await chooser).setFiles(fixture(name))
}

export async function openPdf(page: Page, name: string) {
  await page.goto('/')
  await openFile(page, name)
  await expect(page.getByTestId('pdf-base')).toHaveAttribute('data-rendering', '0')
}

/** Stan store aplikacji (do asercji na modelu). */
export async function state<T>(page: Page, fn: string): Promise<T> {
  return page.evaluate((src) => {
    const s = (window as unknown as { __planer: { getState(): unknown } }).__planer.getState()
    return new Function('s', `return (${src})(s)`)(s)
  }, fn) as Promise<T>
}

export async function collectErrors(page: Page): Promise<string[]> {
  const errors: string[] = []
  page.on('pageerror', (e) => errors.push(e.message))
  page.on('console', (m) => m.type() === 'error' && errors.push(m.text()))
  return errors
}

export async function pageToScreen(page: Page, x: number, y: number): Promise<{ x: number; y: number }> {
  return page.evaluate(([x, y]) => (window as any).__planerPageToScreen(x, y), [x, y] as const)
}

export async function setView(page: Page, view: { zoom: number; rotation: 0 | 90 | 180 | 270 }) {
  await page.evaluate((v) => {
    const st = (window as any).__planer.getState()
    st.fit('page')
    st.rotateView(0)
    const cur = st.views[st.currentPage]
    st.setView({ ...cur, rotation: v.rotation })
    st.setZoom(v.zoom)
  }, view)
}

/** Kliknięcie w punkt strony (pt). */
export async function clickPage(page: Page, x: number, y: number, modifiers: ('Shift' | 'Alt' | 'Control')[] = []) {
  const p = await pageToScreen(page, x, y)
  for (const m of modifiers) await page.keyboard.down(m)
  await page.mouse.click(p.x, p.y)
  for (const m of modifiers) await page.keyboard.up(m)
}

export async function elements(page: Page): Promise<any[]> {
  return state(page, 's => s.project.order.map(id => s.project.elements[id])')
}

export const GRID = (2.5 * 72) / 25.4
