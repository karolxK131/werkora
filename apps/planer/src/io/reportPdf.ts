import { PDFDocument, PDFPage, rgb } from '@cantoo/pdf-lib'
import type { Report } from '../reports/summary'
import { CATEGORY_LABELS } from '../reports/summary'
import type { Fonts } from './pdfExport'

const A4: [number, number] = [595.28, 841.89]
const M = 40
const ACC = { calibrated: 'dokładny', declared: 'szacunkowy', none: 'brak skali' } as const
const nf = (n: number | null, d = 2) => (n === null ? '—' : n.toLocaleString('pl-PL', { minimumFractionDigits: d, maximumFractionDigits: d }))

interface Col { title: string; width: number; align?: 'left' | 'right' }

/** Prosty silnik tabel z podziałem na strony. */
class Writer {
  page!: PDFPage
  y = 0
  pageNo = 0
  constructor(
    private readonly doc: PDFDocument,
    private readonly fonts: Fonts,
    private readonly title: string,
  ) {
    this.newPage()
  }

  newPage() {
    this.page = this.doc.addPage(A4)
    this.pageNo++
    this.y = A4[1] - M
    this.page.drawText(this.title, { x: M, y: A4[1] - 25, size: 8, font: this.fonts.regular, color: rgb(0.4, 0.4, 0.4) })
    this.page.drawText(`str. ${this.pageNo}`, { x: A4[0] - M - 30, y: 20, size: 8, font: this.fonts.regular, color: rgb(0.4, 0.4, 0.4) })
  }

  ensure(h: number) {
    if (this.y - h < M) this.newPage()
  }

  text(t: string, size = 10, bold = false, gap = 4) {
    this.ensure(size + gap)
    this.y -= size
    this.page.drawText(t, { x: M, y: this.y, size, font: bold ? this.fonts.bold : this.fonts.regular })
    this.y -= gap
  }

  fit(t: string, width: number, size: number, bold: boolean): string {
    const f = bold ? this.fonts.bold : this.fonts.regular
    if (f.widthOfTextAtSize(t, size) <= width) return t
    let s = t
    while (s.length > 1 && f.widthOfTextAtSize(s + '…', size) > width) s = s.slice(0, -1)
    return s + '…'
  }

  table(cols: Col[], rows: string[][], size = 8.5) {
    const rowH = size + 5
    const header = () => {
      this.ensure(rowH * 2)
      this.y -= rowH
      this.page.drawRectangle({ x: M, y: this.y - 3, width: A4[0] - 2 * M, height: rowH, color: rgb(0.92, 0.93, 0.95) })
      this.cells(cols, cols.map((c) => c.title), size, true)
    }
    header()
    for (const r of rows) {
      if (this.y - rowH < M) {
        this.newPage()
        header()
      }
      this.y -= rowH
      this.cells(cols, r, size, false)
      this.page.drawLine({ start: { x: M, y: this.y - 3 }, end: { x: A4[0] - M, y: this.y - 3 }, thickness: 0.3, color: rgb(0.8, 0.8, 0.8) })
    }
    this.y -= 10
  }

  private cells(cols: Col[], values: string[], size: number, bold: boolean) {
    let x = M + 3
    cols.forEach((c, i) => {
      const t = this.fit(values[i] ?? '', c.width - 6, size, bold)
      const f = bold ? this.fonts.bold : this.fonts.regular
      const w = f.widthOfTextAtSize(t, size)
      this.page.drawText(t, { x: c.align === 'right' ? x + c.width - 6 - w : x, y: this.y, size, font: f })
      x += c.width
    })
  }
}

export function drawReportPages(doc: PDFDocument, r: Report, projectName: string, fonts: Fonts) {
  const w = new Writer(doc, fonts, `Zestawienie – ${projectName}`)
  w.text('ZESTAWIENIE INSTALACJI ELEKTRYCZNEJ', 15, true, 6)
  w.text(`Projekt: ${projectName}`, 10)
  w.text(`Zakres: ${r.scopeLabel} · liczba punktów: ${r.totalPoints} · data: ${new Date().toLocaleDateString('pl-PL')}`, 9, false, 12)

  w.text('Wg kategorii', 11, true)
  w.table([{ title: 'Kategoria', width: 315 }, { title: 'Punkty', width: 100, align: 'right' }, { title: 'Moduły / gniazda', width: 100, align: 'right' }], r.categories.map((c) => [c.label, String(c.points), String(c.modules)]))

  w.text('Wg typów', 11, true)
  w.table([{ title: 'Kategoria', width: 140 }, { title: 'Typ', width: 255 }, { title: 'Liczba', width: 60, align: 'right' }, { title: 'Moduły', width: 60, align: 'right' }], r.types.map((t) => [CATEGORY_LABELS[t.category], t.name, String(t.count), String(t.modules)]))

  if (r.rooms.length) {
    w.text('Wg pomieszczeń', 11, true)
    w.table(
      [{ title: 'Pomieszczenie', width: 125 }, { title: 'Pow. [m²]', width: 70, align: 'right' }, { title: 'Gniazda', width: 52, align: 'right' }, { title: 'Łączniki', width: 52, align: 'right' }, { title: 'Oświetl.', width: 52, align: 'right' }, { title: 'Urządz.', width: 52, align: 'right' }, { title: 'Inne', width: 52, align: 'right' }, { title: 'Razem', width: 58, align: 'right' }],
      r.rooms.map((x) => {
        const other = (x.counts.board ?? 0) + (x.counts.sensor ?? 0) + (x.counts.lowvoltage ?? 0) + (x.counts.other ?? 0)
        return [x.room, x.areaM2 === null ? '' : `${x.areaAccuracy === 'declared' ? '≈' : ''}${nf(x.areaM2)}`, String(x.counts.outlet ?? 0), String(x.counts.switch ?? 0), String(x.counts.light ?? 0), String(x.counts.device ?? 0), String(other), String(x.total)]
      }),
    )
  }

  if (r.circuits.length) {
    w.text('Obwody', 11, true)
    w.table([{ title: 'Obwód', width: 60 }, { title: 'Nazwa', width: 120 }, { title: 'Zabezp.', width: 50 }, { title: 'Punkty', width: 45, align: 'right' }, { title: 'Przewód [m]', width: 70, align: 'right' }, { title: 'Dokładność', width: 65 }, { title: 'Przewody', width: 105 }], r.circuits.map((c) => [c.label, c.name, c.protection, String(c.points), nf(c.routeLengthM), ACC[c.accuracy], c.cables.join(', ')]))
  }

  if (r.routes.length) {
    w.text('Trasy i przewody', 11, true)
    w.table([{ title: 'Obwód', width: 45 }, { title: 'Przewód', width: 90 }, { title: 'Od', width: 50 }, { title: 'Do', width: 50 }, { title: 'Rzut [m]', width: 55, align: 'right' }, { title: 'Piony', width: 50, align: 'right' }, { title: 'Zapas', width: 45, align: 'right' }, { title: 'Razem', width: 55, align: 'right' }, { title: 'Dokł.', width: 75 }], r.routes.map((t) => [t.circuit, t.cable, t.from, t.to, nf(t.lengthM), nf(t.verticalM), nf(t.reserveM), nf(t.totalM), ACC[t.accuracy]]))
    w.table([{ title: 'Przewód', width: 255 }, { title: 'Trasy', width: 60, align: 'right' }, { title: 'Razem [m]', width: 100, align: 'right' }, { title: 'Dokładność', width: 100 }], r.cables.map((c) => [c.cable, String(c.routes), nf(c.totalM), ACC[c.accuracy]]))
  }
  if (r.materials.length) {
    w.text('Zestawienie materiałów', 11, true)
    w.table([{ title: 'Materiał', width: 200 }, { title: 'Ilość', width: 60, align: 'right' }, { title: 'J.m.', width: 40 }, { title: 'Uwagi', width: 215 }], r.materials.map((m) => [m.name, m.qty === null ? '?' : String(m.qty), m.unit, m.note]))
  }
  if (r.warnings.length) {
    w.text('Uwagi', 11, true)
    for (const x of r.warnings) w.text(`• ${x}`, 8.5)
  }
}
