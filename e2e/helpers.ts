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
