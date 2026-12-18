import { PDFDocument, rgb } from '@cantoo/pdf-lib'
import type { BoardDiagram } from '../reports/boardDiagram'
import type { Fonts } from './pdfExport'

const A4L: [number, number] = [841.89, 595.28]
const M = 30

/** Strona A4 poziomo ze schematem rozdzielnicy (przeskalowanym do szerokości strony). */
export function drawBoardPage(doc: PDFDocument, d: BoardDiagram, fonts: Fonts, title: string) {
  const page = doc.addPage(A4L)
  page.drawText(title, { x: M, y: A4L[1] - 22, size: 11, font: fonts.bold })
  const k = Math.min((A4L[0] - 2 * M) / d.width, (A4L[1] - 2 * M - 20) / d.height, 1.4)
  const top = A4L[1] - M - 20
  const X = (x: number) => M + x * k
  const Y = (y: number) => top - y * k
  const ink = rgb(0.1, 0.1, 0.1)
  for (const p of d.prims) {
    if (p.k === 'line') page.drawLine({ start: { x: X(p.x1), y: Y(p.y1) }, end: { x: X(p.x2), y: Y(p.y2) }, thickness: (p.w ?? 1) * k, color: ink, ...(p.dash ? { dashArray: [3, 2] } : {}) })
    else if (p.k === 'rect') page.drawRectangle({ x: X(p.x), y: Y(p.y + p.h), width: p.w * k, height: p.h * k, borderColor: ink, borderWidth: k, ...(p.fill ? { color: ink } : {}) })
    else {
      const font = p.bold ? fonts.bold : fonts.regular
      const size = p.size * k
      const w = font.widthOfTextAtSize(p.t, size)
      const x = p.anchor === 'middle' ? X(p.x) - w / 2 : p.anchor === 'end' ? X(p.x) - w : X(p.x)
      page.drawText(p.t, { x, y: Y(p.y), size, font, color: ink })
    }
  }
}

export async function boardPdf(d: BoardDiagram, fonts: (doc: PDFDocument) => Promise<Fonts>, projectName: string): Promise<Uint8Array> {
  const doc = await PDFDocument.create()
  doc.setTitle(`Schemat rozdzielnicy – ${projectName}`)
  doc.setCreator('Planer Instalacji')
  drawBoardPage(doc, d, await fonts(doc), `Schemat rozdzielnicy – ${projectName}`)
  return doc.save()
}
