// @vitest-environment node
import { describe, expect, it } from 'vitest'
import { readFileSync } from 'node:fs'
import { produce } from 'immer'
import * as pdfjs from 'pdfjs-dist/legacy/build/pdf.mjs'
import { PDFDocument } from '@cantoo/pdf-lib'
import { exportProjectPdf, exportReportPdf, PLANER_ATTACHMENT_NAME } from './pdfExport'
import { createProject, pageKey } from '../model/factory'
import { addElements, createSymbol } from '../commands/elements'
import { buildReport } from '../reports/summary'
import { displaySize } from '../geometry/pdfSpace'
import type { Project, TextElement } from '../model/types'

const fonts = { regular: new Uint8Array(readFileSync('public/fonts/LiberationSans-Regular.ttf')), bold: new Uint8Array(readFileSync('public/fonts/LiberationSans-Bold.ttf')) }

async function projectFor(file: string): Promise<{ project: Project; bytes: Uint8Array }> {
  const bytes = new Uint8Array(readFileSync(`e2e/fixtures/${file}`))
  const task = pdfjs.getDocument({ data: bytes.slice() })
  const doc = await task.promise
  let p = createProject('Eksport')
  p = produce(p, (d) => {
    d.sources.push({ id: 'src', fileName: file, sha256: 'x', byteLength: bytes.byteLength, pageCount: doc.numPages })
  })
  for (let i = 0; i < doc.numPages; i++) {
    const page = await doc.getPage(i + 1)
    const vp = page.getViewport({ scale: 1 })
    const key = pageKey('src', i)
    p = produce(p, (d) => {
      d.pages[key] = { key, sourceId: 'src', index: i, width: vp.width, height: vp.height, rotate: page.rotate, box: page.view as [number, number, number, number] }
      d.pageOrder.push(key)
    })
  }
  await task.destroy()
  return { project: p, bytes }
}

/** Pozycje tekstów w przestrzeni strony (pt, Y w dół) odczytane przez pdf.js z wyeksportowanego PDF. */
async function textPositions(pdf: Uint8Array, pageNo = 1) {
  const task = pdfjs.getDocument({ data: pdf.slice() })
  const doc = await task.promise
  const page = await doc.getPage(pageNo)
  const vp = page.getViewport({ scale: 1 })
  const tc = await page.getTextContent()
  const items = (tc.items.filter((i) => 'str' in i) as unknown as { str: string; transform: number[] }[]).map((i) => {
    const [x, y] = vp.convertToViewportPoint(i.transform[4]!, i.transform[5]!) as [number, number]
    return { str: i.str, x, y }
  })
  const n = doc.numPages
  await task.destroy()
  return { items, numPages: n }
}

const label = (id: string, x: number, y: number, page: string): TextElement => ({ id, type: 'text', page, layerId: 'L-opisy', x, y, rotation: 0, text: `MARK-${id}`, size: 8, color: '#000000' })

describe('eksport PDF', () => {
  it('zachowuje treść oryginału i nanosi elementy w pozycjach strony (A3)', async () => {
    const { project, bytes } = await projectFor('plan-a3.pdf')
    const key = project.pageOrder[0]!
    const p = produce(project, (d) => addElements(d, [label('a', 200, 300, key), createSymbol('el.gn.1', key, { x: 500, y: 400 })]))
    const out = await exportProjectPdf(p, { src: bytes }, fonts, { projectName: 'Test' })
    const { items } = await textPositions(out)
    expect(items.some((i) => i.str.includes('RZUT PARTERU'))).toBe(true) // oryginał nienaruszony
    const mark = items.find((i) => i.str === 'MARK-a')!
    expect(mark.x).toBeCloseTo(200, 1)
    expect(mark.y).toBeCloseTo(300, 1)
    expect(items.some((i) => i.str === 'G1')).toBe(true) // numer punktu
  })

  it('strona z /Rotate 90 i przesuniętym CropBox: pozycja zgodna z edytorem', async () => {
    const { project, bytes } = await projectFor('rotated.pdf')
    const key = project.pageOrder[0]!
    const pg = project.pages[key]!
    expect(displaySize(pg.box, pg.rotate).width).toBeCloseTo(pg.width, 6)
    const p = produce(project, (d) => addElements(d, [label('r', 100, 150, key), label('s', 300, 500, key)]))
    const out = await exportProjectPdf(p, { src: bytes }, fonts, { projectName: 'Test' })
    const { items } = await textPositions(out)
    for (const [id, x, y] of [['r', 100, 150], ['s', 300, 500]] as const) {
      const m = items.find((i) => i.str === `MARK-${id}`)!
      expect(m.x).toBeCloseTo(x, 1)
      expect(m.y).toBeCloseTo(y, 1)
    }
    // rotacja strony zachowana
    const doc = await PDFDocument.load(out)
    expect(doc.getPage(0).getRotation().angle).toBe(90)
  })

  it('nie modyfikuje bajtów źródła, dołącza zestawienie i plik projektu', async () => {
    const { project, bytes } = await projectFor('multipage.pdf')
    const before = bytes.slice()
    const key = project.pageOrder[1]!
    const p = produce(project, (d) => addElements(d, [createSymbol('el.l.sch', key, { x: 300, y: 300 })]))
    const attachment = new Uint8Array([80, 75, 5, 6, 1, 2, 3])
    const out = await exportProjectPdf(p, { src: bytes }, fonts, { projectName: 'Dom Kowalskich', report: buildReport(p), planerAttachment: attachment })
    expect(Array.from(bytes)).toEqual(Array.from(before))
    const doc = await PDFDocument.load(out)
    expect(doc.getPageCount()).toBeGreaterThanOrEqual(4)
    const att = doc.getAttachments().find((a) => a.name === PLANER_ATTACHMENT_NAME)!
    expect(Array.from(att.data)).toEqual(Array.from(attachment))
    const last = await textPositions(out, 4)
    const all = last.items.map((i) => i.str).join(' ')
    expect(all).toContain('ZESTAWIENIE INSTALACJI ELEKTRYCZNEJ')
    expect(all).toContain('Łącznik schodowy (dwudrożny)')
  })

  it('zestawienie PDF z polskimi znakami', async () => {
    const { project } = await projectFor('plan-a3.pdf')
    const key = project.pageOrder[0]!
    const p = produce(project, (d) => addElements(d, [createSymbol('el.gn.2', key, { x: 10, y: 10 })]))
    const out = await exportReportPdf(buildReport(p), 'Żółć ąęśćńółźż', fonts)
    const { items } = await textPositions(out)
    const all = items.map((i) => i.str).join(' ')
    expect(all).toContain('Żółć ąęśćńółźż')
    expect(all).toContain('Gniazdo podwójne z uziemieniem')
  })

  it('obrys pomieszczenia: nazwa w środku obrysu, materiały w zestawieniu', async () => {
    const { project, bytes } = await projectFor('plan-a3.pdf')
    const key = project.pageOrder[0]!
    const p = produce(project, (d) => {
      d.rooms.push({ id: 'room_k', name: 'Kuchnia' })
      addElements(d, [
        { id: 'r1', type: 'room', page: key, layerId: 'L-pomieszczenia', roomId: 'room_k', points: [{ x: 100, y: 100 }, { x: 300, y: 100 }, { x: 300, y: 200 }, { x: 100, y: 200 }] },
        createSymbol('el.gn.1', key, { x: 150, y: 150 }),
      ])
    })
    const out = await exportProjectPdf(p, { src: bytes }, fonts, { projectName: 'Test', report: buildReport(p) })
    const { items, numPages } = await textPositions(out)
    const name = items.find((i) => i.str === 'Kuchnia')!
    expect(name.x).toBeGreaterThan(150)
    expect(name.x).toBeLessThan(200)
    expect(name.y).toBeCloseTo(149, 0)
    const rep = (await textPositions(out, numPages)).items.map((i) => i.str).join(' ')
    expect(rep).toContain('Zestawienie materiałów')
    expect(rep).toContain('Puszka instalacyjna podtynkowa')
  })
})
