// Generuje syntetyczne PDF do testów (bez cudzych dokumentów w repo).
import { PDFDocument, StandardFonts, rgb, degrees } from '@cantoo/pdf-lib'
import { writeFileSync, mkdirSync } from 'node:fs'

const out = new URL('../e2e/fixtures/', import.meta.url)
mkdirSync(out, { recursive: true })
const MM = 72 / 25.4

/** Rysuje prosty rzut mieszkania w skali 1:50 z podziałką. */
function drawPlan(page, font, { title, ox = 60, oy = 60 }) {
  const { height } = page.getSize()
  const s = MM / 50 // 1 mm w rzeczywistości => pt na papierze w 1:50
  const Y = (y) => height - y // rysujemy w układzie Y w dół
  const wall = (x1, y1, x2, y2, t = 2.5) => page.drawLine({ start: { x: x1, y: Y(y1) }, end: { x: x2, y: Y(y2) }, thickness: t, color: rgb(0, 0, 0) })
  const W = 12000 * s, H = 8000 * s
  wall(ox, oy, ox + W, oy); wall(ox + W, oy, ox + W, oy + H); wall(ox + W, oy + H, ox, oy + H); wall(ox, oy + H, ox, oy)
  wall(ox + 5000 * s, oy, ox + 5000 * s, oy + H, 1.5)
  wall(ox + 5000 * s, oy + 4500 * s, ox + W, oy + 4500 * s, 1.5)
  page.drawText('SALON', { x: ox + 1800 * s, y: Y(oy + 4000 * s), size: 10, font })
  page.drawText('KUCHNIA', { x: ox + 7800 * s, y: Y(oy + 2200 * s), size: 10, font })
  page.drawText('SYPIALNIA', { x: ox + 7600 * s, y: Y(oy + 6300 * s), size: 10, font })
  // podziałka 5 m
  const sbY = oy + H + 40
  wall(ox, sbY, ox + 5000 * s, sbY, 1)
  wall(ox, sbY - 4, ox, sbY + 4, 1); wall(ox + 5000 * s, sbY - 4, ox + 5000 * s, sbY + 4, 1)
  page.drawText('0', { x: ox - 3, y: Y(sbY + 14), size: 8, font })
  page.drawText('5 m', { x: ox + 5000 * s - 8, y: Y(sbY + 14), size: 8, font })
  page.drawText(`${title}   SKALA 1:50`, { x: ox, y: Y(30), size: 12, font })
  // drobny tekst do testu ostrości
  page.drawText('Detal tekstu 0.8 pt', { x: ox + 100, y: Y(oy + 100), size: 0.8, font })
}

async function make(name, build) {
  const doc = await PDFDocument.create()
  doc.setTitle(name)
  const font = await doc.embedFont(StandardFonts.Helvetica)
  await build(doc, font)
  writeFileSync(new URL(name, out), await doc.save({ useObjectStreams: false }))
  console.log('fixture', name)
}

const A3L = [1190.55, 841.89]
const A4P = [595.28, 841.89]

await make('plan-a3.pdf', (doc, font) => {
  drawPlan(doc.addPage(A3L), font, { title: 'RZUT PARTERU' })
})

await make('multipage.pdf', (doc, font) => {
  drawPlan(doc.addPage(A3L), font, { title: 'STRONA 1 PARTER' })
  drawPlan(doc.addPage(A3L), font, { title: 'STRONA 2 PIETRO' })
  const p3 = doc.addPage(A4P)
  p3.drawText('STRONA 3 OPIS', { x: 60, y: 780, size: 14, font })
})

// Strona z /Rotate 90 i przesuniętym CropBox; znacznik w znanym punkcie przestrzeni użytkownika.
await make('rotated.pdf', (doc, font) => {
  const p = doc.addPage([700, 500])
  p.setCropBox(50, 30, 600, 420)
  p.setRotation(degrees(90))
  p.drawRectangle({ x: 50, y: 30, width: 600, height: 420, borderColor: rgb(0, 0, 0), borderWidth: 2 })
  p.drawCircle({ x: 150, y: 100, size: 6, color: rgb(1, 0, 0) })
  p.drawText('ROTATE 90', { x: 200, y: 200, size: 18, font })
})

await make('large-50xA1.pdf', (doc, font) => {
  const A1 = [2383.94, 1683.78]
  for (let i = 0; i < 50; i++) {
    const p = doc.addPage(A1)
    drawPlan(p, font, { title: `ARKUSZ ${i + 1}` })
    for (let k = 0; k < 400; k++) {
      const x = 900 + (k % 40) * 30, y = 200 + Math.floor(k / 40) * 120
      p.drawLine({ start: { x, y }, end: { x: x + 20, y: y + 90 }, thickness: 0.3, color: rgb(0.3, 0.3, 0.3) })
    }
  }
})
