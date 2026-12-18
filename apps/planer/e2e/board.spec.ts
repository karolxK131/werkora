import { readFileSync } from 'node:fs'
import { expect, test } from '@playwright/test'
import { openPdf } from './helpers'
test('fazy i schemat rozdzielnicy z obwodów, PDF schematu', async ({ page }) => {
  await page.addInitScript(() => ((window as any).__planerNoFsApi = true))
  await openPdf(page, 'plan-a3.pdf')
  await page.getByTestId('tab-circuits').click()
  const add = async (kind: string, name: string, power?: string) => {
    await page.getByTestId('circuit-new-kind').selectOption(kind)
    await page.getByTestId('btn-circuit-add').click()
    await page.getByTestId('circuit-name').fill(name); await page.getByTestId('circuit-name').press('Enter')
    if (power) { await page.getByTestId('circuit-power').fill(power); await page.getByTestId('circuit-power').press('Enter') }
  }
  await add('lighting', 'Oświetlenie parter', '400')
  await add('lighting', 'Oświetlenie piętro', '300')
  await add('sockets', 'Gniazda salon', '2000')
  await add('sockets', 'Gniazda kuchnia', '2500')
  await add('sockets', 'Gniazda łazienka', '2000')
  await add('power1', 'Zmywarka', '2200')
  await add('power3', 'Płyta indukcyjna', '7200')
  await page.getByTestId('btn-balance-phases').click()
  await expect(page.getByTestId('phase-L1')).toHaveText('5,2 kW')
  await expect(page.getByTestId('circuit-phase-O7')).toHaveText('L1L2L3')
  await page.getByTestId('btn-board').click()
  await page.getByTestId('btn-auto-rcd').click()
  const svg = page.getByTestId('board-svg')
  await expect(svg).toContainText('RCD1')
  await expect(svg).toContainText('B16 3P')
  await expect(page.getByTestId('circuit-stats-O3')).toContainText('RCD1')
  const dl = page.waitForEvent('download')
  await page.getByTestId('btn-board-pdf').click()
  expect(readFileSync(await (await dl).path()).subarray(0, 5).toString()).toBe('%PDF-')
})
