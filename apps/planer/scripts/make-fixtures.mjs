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

/**
 * Rzut domu „jak z biura projektów” (skala 1:50): ściany = dwa grube kontury (1,44 pt) z cienkim
 * kreskowaniem ukośnym między nimi, słupy wypełnione, a do tego wszystko, co na prawdziwym rzucie
 * myli wykrywanie ścian: meble (0,48 pt), grzejniki kreskowane, wymiary z kreskami i napisami (0,24 pt),
 * osie przerywane, łuki drzwi, schody. Ściany zapisane w WALLS_DOM (cm) dla testów jakości wykrywania.
 */
export const DOM = { ox: 140, oy: 120, s: (10 * MM) / 50 } // pt na 1 cm w 1:50
export const WALLS_DOM = [
  // [x1, y1, x2, y2, grubość] w cm – oś ściany; zewnętrzne 45 cm, działowe 12 cm, nośna wewn. 25 cm
  [0, 0, 1400, 0, 45], [1400, 0, 1400, 900, 45], [1400, 900, 0, 900, 45], [0, 900, 0, 0, 45],
  [600, 0, 600, 900, 25], [600, 500, 1400, 500, 12], [1000, 500, 1000, 900, 12],
]
function drawHouse(page, font) {
  const { height } = page.getSize()
  const { ox, oy, s } = DOM
  const X = (cm) => ox + cm * s
  const Y = (cm) => height - (oy + cm * s)
  const line = (x1, y1, x2, y2, t, opts = {}) => page.drawLine({ start: { x: X(x1), y: Y(y1) }, end: { x: X(x2), y: Y(y2) }, thickness: t, color: rgb(0, 0, 0), ...opts })
  for (const [x1, y1, x2, y2, t] of WALLS_DOM) {
    const h = y1 === y2
    // ściany zewnętrzne wydłużone o pół grubości – narożniki domknięte
    const ext = t === 45 ? t / 2 : 0
    const lo = Math.min(h ? x1 : y1, h ? x2 : y2) - ext
    const hi = Math.max(h ? x1 : y1, h ? x2 : y2) + ext
    const c = h ? y1 : x1
    // dwa lica (grube kontury)
    for (const off of [-t / 2, t / 2]) h ? line(lo, c + off, hi, c + off, 1.44) : line(c + off, lo, c + off, hi, 1.44)
    // kreskowanie ukośne co 8 cm
    for (let u = lo; u < hi - t; u += 8) h ? line(u, c + t / 2, u + t, c - t / 2, 0.24) : line(c - t / 2, u, c + t / 2, u + t, 0.24)
  }
  // słupy 25×25 wypełnione
  for (const [cx, cy] of [[600, 0], [600, 900], [1400, 500]]) page.drawRectangle({ x: X(cx - 12.5), y: Y(cy + 12.5), width: 25 * s, height: 25 * s, color: rgb(0.2, 0.2, 0.2) })
  // meble 0,48 pt: kanapa, stół z krzesłami, łóżko, blat kuchenny
  const rect = (x, y, w, h, t = 0.48) => page.drawRectangle({ x: X(x), y: Y(y + h), width: w * s, height: h * s, borderWidth: t, borderColor: rgb(0, 0, 0) })
  rect(100, 300, 220, 90); rect(100, 390, 220, 20); rect(380, 200, 160, 90)
  for (const cx of [390, 440, 490]) { rect(cx, 160, 40, 35); rect(cx, 295, 40, 35) }
  rect(700, 60, 200, 160); rect(1100, 560, 200, 260); rect(640, 600, 60, 260) // blat przy ścianie 25
  // grzejniki: prostokąt 10 cm od ściany, kreskowany pionowo
  for (const gx of [80, 300, 700, 1000]) {
    rect(gx, 30, 160, 10)
    for (let u = gx; u <= gx + 160; u += 4) line(u, 30, u, 40, 0.24)
  }
  // wymiary 0,24 pt nad budynkiem, z kreskami i napisami; linie pomocnicze wymiarów
  for (const yy of [-90, -60]) {
    line(-22.5, yy, 1422.5, yy, 0.24)
    for (const xx of [-22.5, 300, 600, 1000, 1422.5]) { line(xx - 4, yy + 4, xx + 4, yy - 4, 0.48); line(xx, yy - 8, xx, -22.5, 0.24) }
  }
  for (const [xx, txt] of [[140, '322,5'], [440, '300'], [790, '400'], [1200, '422,5']]) page.drawText(txt, { x: X(xx), y: Y(-64), size: 7, font })
  // wymiary wewnątrz pomieszczeń
  line(30, 700, 580, 700, 0.24); page.drawText('550', { x: X(280), y: Y(696), size: 7, font })
  // osie przerywane
  for (const xx of [0, 600, 1400]) line(xx, -120, xx, 1020, 0.24, { dashArray: [12, 4, 2, 4] })
  // łuki drzwi (w PDF – krzywe) i skrzydła
  page.drawLine({ start: { x: X(600), y: Y(300) }, end: { x: X(690), y: Y(300) }, thickness: 0.48, color: rgb(0, 0, 0) })
  page.drawSvgPath(`M 0 0 A ${90 * s} ${90 * s} 0 0 1 ${90 * s} ${90 * s}`, { x: X(600), y: Y(300), borderWidth: 0.24, borderColor: rgb(0, 0, 0) })
  // schody: 10 stopni po 27 cm
  for (let k = 0; k <= 10; k++) line(1020 + k * 27, 520, 1020 + k * 27, 620, 0.48)
  line(1020, 520, 1290, 520, 0.48); line(1020, 620, 1290, 620, 0.48)
  // opisy pomieszczeń
  page.drawText('pokój dzienny', { x: X(200), y: Y(520), size: 9, font })
  page.drawText('A: 43,70 m2', { x: X(200), y: Y(545), size: 9, font })
  page.drawText('kuchnia', { x: X(900), y: Y(300), size: 9, font })
  page.drawText('sypialnia', { x: X(750), y: Y(720), size: 9, font })
}

await make('plan-dom.pdf', (doc, font) => {
  drawHouse(doc.addPage([1190.55, 841.89]), font)
})
