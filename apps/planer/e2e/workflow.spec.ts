import { expect, test, type Page } from '@playwright/test'
import { readFileSync } from 'node:fs'
import { GRID, clickPage, collectErrors, openFile, openPdf, setView, state } from './helpers'

test.beforeEach(async ({ page }) => {
  // w testach zapis idzie przez pobranie pliku (bez natywnego okna wyboru)
  await page.addInitScript(() => ((window as any).__planerNoFsApi = true))
})

async function buildSampleProject(page: Page) {
  await openPdf(page, 'multipage.pdf')
  await setView(page, { zoom: 1.4, rotation: 0 })
  await page.getByTestId('lib-el.gn.2').click()
  await clickPage(page, GRID * 60, GRID * 50)
  await clickPage(page, GRID * 80, GRID * 50)
  await page.getByTestId('lib-el.l.sch').click()
  await clickPage(page, GRID * 100, GRID * 50)
  await page.keyboard.press('Escape')
  await page.keyboard.press('r') // obrót łącznika
  await page.getByTestId('prop-room').fill('Salon')
  await page.getByTestId('prop-room').press('Enter')
  await page.getByTestId('prop-circuit').fill('O2')
  await page.getByTestId('prop-circuit').press('Enter')
  await page.keyboard.press('Escape')
  await page.keyboard.press('l')
  await clickPage(page, GRID * 55, GRID * 60)
  await clickPage(page, GRID * 105, GRID * 60)
  await page.keyboard.press('Enter')
  await page.keyboard.press('Escape')
  await page.keyboard.press('Escape')
  await page.getByTestId('btn-legend').click()
  await page.keyboard.press('Escape')
  // druga strona: punkt oświetleniowy
  await page.keyboard.press('PageDown')
  await setView(page, { zoom: 1.4, rotation: 0 })
  await page.getByTestId('lib-el.o.oprawa').click()
  await clickPage(page, GRID * 70, GRID * 50)
  await page.keyboard.press('Escape')
  await page.keyboard.press('Escape')
}

const projectState = (page: Page) => state<any>(page, 's => ({ ...s.project, updatedAt: null })')

test('pełny cykl MVP: import, edycja, zestawienie, zapis, ponowne otwarcie, eksport PDF i ponowna edycja z PDF', async ({ page }) => {
  const errors = await collectErrors(page)
  await buildSampleProject(page)

  // zestawienie
  await page.getByTestId('tab-reports').click()
  await expect(page.getByTestId('report-total')).toHaveText('4')
  await expect(page.getByTestId('report-categories')).toContainText('Gniazda')
  await expect(page.getByTestId('report-rooms')).toContainText('Salon')
  const csvDl = page.waitForEvent('download')
  await page.getByTestId('btn-report-csv').click()
  const csv = readFileSync(await (await csvDl).path(), 'utf8')
  expect(csv).toContain('Gniazdo podwójne z uziemieniem;2;4')

  // zapis
  const before = await projectState(page)
  const dl = page.waitForEvent('download')
  await page.getByTestId('btn-save').click()
  const saved = await dl
  expect(saved.suggestedFilename()).toMatch(/\.planer$/)
  const planerPath = await saved.path()
  expect(await state<boolean>(page, 's => s.dirty')).toBe(false)

  // nowy projekt i ponowne otwarcie
  await page.getByTestId('btn-new').click()
  expect(await state<number>(page, 's => s.project.pageOrder.length')).toBe(0)
  const chooser = page.waitForEvent('filechooser')
  await page.getByTestId('btn-open').click()
  await (await chooser).setFiles({ name: 'projekt.planer', mimeType: 'application/octet-stream', buffer: readFileSync(planerPath) })
  await expect(page.getByTestId('status')).toContainText('Otwarto projekt')
  const after = await projectState(page)
  expect(after).toEqual(before)
  expect(await state<number>(page, 's => s.history.past.length')).toBe(0)
  await expect(page.getByTestId('pdf-base')).toHaveAttribute('data-rendering', '0')
  await expect(page.getByTestId('el-symbol')).toHaveCount(3)

  // kontynuacja edycji po otwarciu
  await setView(page, { zoom: 1.4, rotation: 0 })
  await clickPage(page, GRID * 60, GRID * 49.6)
  await page.keyboard.press('Delete')
  await expect(page.getByTestId('el-symbol')).toHaveCount(2)
  await page.keyboard.press('Control+z')
  await expect(page.getByTestId('el-symbol')).toHaveCount(3)

  // eksport PDF
  await page.getByTestId('btn-export').click()
  const pdfDl = page.waitForEvent('download')
  await page.getByTestId('export-go').click()
  const pdf = await pdfDl
  const pdfBytes = readFileSync(await pdf.path())
  expect(pdfBytes.subarray(0, 5).toString()).toBe('%PDF-')

  // otwarcie wyeksportowanego PDF przywraca edytowalny projekt
  await page.getByTestId('btn-new').click()
  await page.getByTestId('choice-discard').click()
  const ch2 = page.waitForEvent('filechooser')
  await page.getByTestId('btn-open').click()
  await (await ch2).setFiles({ name: 'eksport.pdf', mimeType: 'application/pdf', buffer: pdfBytes })
  await page.getByTestId('choice-project').click()
  await expect(page.getByTestId('status')).toContainText('Otwarto projekt')
  const fromPdf = await projectState(page)
  expect(fromPdf.elements).toEqual(before.elements)
  expect(errors).toEqual([])
})

test('wyeksportowany PDF można też zaimportować jako zwykły rzut', async ({ page }) => {
  await buildSampleProject(page)
  await page.getByTestId('btn-export').click()
  await page.getByTestId('export-report').uncheck()
  const pdfDl = page.waitForEvent('download')
  await page.getByTestId('export-go').click()
  const pdfBytes = readFileSync(await (await pdfDl).path())
  await page.getByTestId('btn-new').click()
  await page.getByTestId('choice-discard').click()
  const ch = page.waitForEvent('filechooser')
  await page.getByTestId('btn-open').click()
  await (await ch).setFiles({ name: 'eksport.pdf', mimeType: 'application/pdf', buffer: pdfBytes })
  await page.getByTestId('choice-import').click()
  await expect(page.getByTestId('page-indicator')).toHaveText('1 / 3')
  expect(await state<number>(page, 's => Object.keys(s.project.elements).length')).toBe(0)
})

test('wersje: zapis, zmiana, przywrócenie i cofnięcie przywrócenia', async ({ page }) => {
  await buildSampleProject(page)
  await page.getByTestId('btn-versions').click()
  await page.getByTestId('version-name').fill('Uzgodnione z klientem')
  await page.getByTestId('version-save').click()
  await expect(page.getByTestId('version-row')).toHaveCount(1)
  await page.keyboard.press('Escape')
  await page.getByRole('button', { name: 'Zamknij' }).click()
  const count0 = await state<number>(page, 's => Object.keys(s.project.elements).length')
  await page.keyboard.press('Control+a')
  await page.keyboard.press('Delete')
  expect(await state<number>(page, 's => Object.keys(s.project.elements).length')).toBeLessThan(count0)
  await page.getByTestId('btn-versions').click()
  await page.getByTestId('version-restore').click()
  expect(await state<number>(page, 's => Object.keys(s.project.elements).length')).toBe(count0)
  expect(await state<number>(page, 's => s.project.versions.length')).toBe(1)
  await page.keyboard.press('Control+z')
  expect(await state<number>(page, 's => Object.keys(s.project.elements).length')).toBeLessThan(count0)
})

test('autozapis: po przeładowaniu strony można odzyskać projekt', async ({ page }) => {
  await buildSampleProject(page)
  const before = await projectState(page)
  await page.waitForTimeout(3500) // autozapis po 3 s bezczynności
  await page.reload()
  await page.getByTestId('autosave-restore').click()
  await expect(page.getByTestId('status')).toContainText('Otwarto projekt')
  expect(await projectState(page)).toEqual(before)
  expect(await state<boolean>(page, 's => s.dirty')).toBe(true)
})

test('niepoprawny plik .planer daje czytelny komunikat', async ({ page }) => {
  await page.goto('/')
  const ch = page.waitForEvent('filechooser')
  await page.getByTestId('btn-open').click()
  await (await ch).setFiles({ name: 'zly.planer', mimeType: 'application/octet-stream', buffer: Buffer.from('xyz') })
  await expect(page.getByTestId('status')).toContainText('nie jest poprawnym projektem')
})

void openFile
