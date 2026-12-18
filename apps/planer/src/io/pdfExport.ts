import { PDFDocument, PDFFont, PDFPage, TextRenderingMode, concatTransformationMatrix, degrees, drawSvgPath, drawText, popGraphicsState, pushGraphicsState, rgb, type Color } from '@cantoo/pdf-lib'
import fontkit from '@pdf-lib/fontkit'
import { compose, multiply, rotate, scale, translate, type Matrix } from '../geometry/matrix'
import { pageToPdfUserMatrix } from '../geometry/pdfSpace'
import { polygonArea, polylineLength } from '../geometry/measure'
import { symbolCorners } from '../geometry/hit'
import { symbolMatrix } from '../commands/elements'
import { getSymbol, MM_TO_PT } from '../symbols/library'
import { DEFAULT_STROKE_MM } from '../ui/SymbolGlyph'
import { LEGEND, legendEntries, legendSize } from '../reports/legend'
import { formatArea, formatLength, pageScale } from '../ui/units'
import type { Element, Id, LegendElement, LineElement, MeasureElement, PageData, Project, RoomElement, SymbolElement, TextElement } from '../model/types'
import { roomLabel } from '../ui/roomStyle'
import type { Report } from '../reports/summary'
import { drawReportPages } from './reportPdf'
import { drawBoardPage } from './boardPdf'
import { routeLabel } from '../reports/routeLabel'
import { buildBoardDiagram } from '../reports/boardDiagram'
import { PLANER_ATTACHMENT_NAME } from './planerFormat'
import { flipAnchor, textUpsideDown, TEXT_MID } from '../symbols/upright'
export { PLANER_ATTACHMENT_NAME }

export interface FontBytes {
  regular: Uint8Array
  bold: Uint8Array
}

export interface Fonts {
  regular: PDFFont
  bold: PDFFont
}

export interface ExportOptions {
  /** dołącz zestawienie na końcu dokumentu */
  report?: Report
  /** osadź plik projektu (.planer) jako załącznik – pozwala ponownie edytować projekt */
  planerAttachment?: Uint8Array
  projectName: string
}

const FLIP: Matrix = [1, 0, 0, -1, 0, 0]
const DASH_PT: Record<LineElement['style']['dash'], number[]> = { solid: [], dashed: [6, 3], dotted: [1, 2], dashdot: [8, 3, 1, 3] }
const SYMBOL_COLOR = '#c00000'

export function hexColor(hex: string): Color {
  const h = hex.replace('#', '')
  const n = parseInt(h.length === 3 ? h.split('').map((c) => c + c).join('') : h, 16)
  return rgb(((n >> 16) & 255) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255)
}

export async function embedFonts(doc: PDFDocument, bytes: FontBytes): Promise<Fonts> {
  doc.registerFontkit(fontkit)
  return { regular: await doc.embedFont(bytes.regular, { subset: false }), bold: await doc.embedFont(bytes.bold, { subset: false }) }
}

/** Kontekst rysowania na stronie w przestrzeni strony (pt, Y w dół). */
class PageCanvas {
  constructor(
    private readonly pdfPage: PDFPage,
    private readonly base: Matrix,
    private readonly fonts: Fonts,
  ) {}

  path(d: string, local: Matrix, o: { stroke?: string; fill?: string; width?: number; dash?: number[] }) {
    this.pdfPage.pushOperators(
      ...drawSvgPath(d, {
        x: 0,
        y: 0,
        scale: undefined,
        matrix: multiply(multiply(this.base, local), FLIP) as unknown as [number, number, number, number, number, number],
        borderColor: o.stroke ? hexColor(o.stroke) : undefined,
        color: o.fill ? hexColor(o.fill) : undefined,
        borderWidth: o.stroke ? (o.width ?? 0.5) : 0,
        borderDashArray: o.dash,
        borderLineCap: 1,
      }),
    )
  }

  text(text: string, local: Matrix, o: { size: number; color: string; bold?: boolean; anchor?: 'start' | 'middle' | 'end'; halo?: boolean }) {
    if (!text) return
    const font = o.bold ? this.fonts.bold : this.fonts.regular
    const width = font.widthOfTextAtSize(text, o.size)
    const dx = o.anchor === 'middle' ? -width / 2 : o.anchor === 'end' ? -width : 0
    const m = multiply(multiply(this.base, compose(local, translate(dx, 0))), FLIP) as unknown as [number, number, number, number, number, number]
    this.pdfPage.setFont(font)
    const [, key] = this.pdfPage.getFont()
    const encoded = font.encodeText(text)
    // drawText z pdf-lib ignoruje opcję matrix – macierz nakładamy sami
    const common = { font: key, size: o.size, rotate: degrees(0), xSkew: degrees(0), ySkew: degrees(0), x: 0, y: 0 }
    this.pdfPage.pushOperators(pushGraphicsState(), concatTransformationMatrix(...m))
    if (o.halo) this.pdfPage.pushOperators(...drawText(encoded, { ...common, color: rgb(1, 1, 1), strokeColor: rgb(1, 1, 1), strokeWidth: o.size * 0.22, renderMode: TextRenderingMode.Outline }))
    this.pdfPage.pushOperators(...drawText(encoded, { ...common, color: hexColor(o.color) }), popGraphicsState())
  }
}

function polyD(points: { x: number; y: number }[], close = false) {
  return points.map((p, i) => `${i ? 'L' : 'M'}${p.x} ${p.y}`).join(' ') + (close ? ' Z' : '')
}

function drawSymbol(c: PageCanvas, el: SymbolElement, project: Project) {
  const def = getSymbol(el.symbolId)
  if (!def) return
  const color = project.circuits.find((x) => x.id === el.props.circuitId)?.color ?? SYMBOL_COLOR
  const m = symbolMatrix(el)
  const flip = textUpsideDown(el.rotation)
  for (const p of def.body) {
    if (p.k === 'path') c.path(p.d, m, { stroke: color, width: p.w ?? DEFAULT_STROKE_MM, fill: p.fill === 'solid' ? color : undefined })
    else if (flip) c.text(p.text, compose(m, translate(p.x, p.y - p.size * TEXT_MID), rotate(180), translate(0, p.size * TEXT_MID)), { size: p.size, color, bold: p.bold, anchor: flipAnchor(p.anchor) })
    else c.text(p.text, compose(m, translate(p.x, p.y)), { size: p.size, color, bold: p.bold, anchor: p.anchor ?? 'middle' })
  }
  if (el.number) {
    const corners = symbolCorners(el)
    const x = Math.max(...corners.map((q) => q.x)) + 0.8
    const y = Math.min(...corners.map((q) => q.y)) + 5
    c.text(el.number, translate(x, y), { size: 5.5 * Math.sqrt(el.scale), color, halo: true })
  }
}

function drawLine(c: PageCanvas, el: LineElement, project: Project) {
  const color = el.kind === 'auxiliary' ? el.style.color : (project.circuits.find((x) => x.id === el.circuitId)?.color ?? el.style.color)
  c.path(polyD(el.points), [1, 0, 0, 1, 0, 0], { stroke: color, width: el.style.width, dash: DASH_PT[el.style.dash] })
  const label = routeLabel(el, project)
  if (label && el.points.length >= 2) {
    let best = 0
    let bi = 0
    for (let i = 0; i < el.points.length - 1; i++) {
      const l = Math.hypot(el.points[i + 1]!.x - el.points[i]!.x, el.points[i + 1]!.y - el.points[i]!.y)
      if (l > best) {
        best = l
        bi = i
      }
    }
    const a = el.points[bi]!
    const b = el.points[bi + 1]!
    let ang = (Math.atan2(b.y - a.y, b.x - a.x) * 180) / Math.PI
    if (ang > 90) ang -= 180
    if (ang < -90) ang += 180
    c.text(label, compose(translate((a.x + b.x) / 2, (a.y + b.y) / 2), rotate(ang), translate(0, -2)), { size: 5, color, anchor: 'middle', halo: true })
  }
}

function drawTextEl(c: PageCanvas, el: TextElement) {
  c.text(el.text, compose(translate(el.x, el.y), rotate(el.rotation)), { size: el.size, color: el.color })
}

function drawMeasure(c: PageCanvas, el: MeasureElement, project: Project) {
  const COLOR = '#0a6ebd'
  const sc = pageScale(project, el.page)
  c.path(polyD(el.points, el.kind === 'area'), [1, 0, 0, 1, 0, 0], { stroke: COLOR, width: 0.6, dash: [3, 1.5] })
  let at = el.points[el.points.length - 1]!
  let label: string
  if (el.kind === 'area') {
    label = formatArea(polygonArea(el.points), sc)
    at = { x: el.points.reduce((s, p) => s + p.x, 0) / el.points.length, y: el.points.reduce((s, p) => s + p.y, 0) / el.points.length }
  } else label = formatLength(polylineLength(el.points), sc)
  c.text(label, translate(at.x + 3, at.y - 3), { size: 7, color: COLOR, bold: true, halo: true })
}

function drawRoom(c: PageCanvas, el: RoomElement, project: Project) {
  if (el.points.length < 3) return
  const { name, area, at, color } = roomLabel(project, el)
  c.path(polyD(el.points, true), [1, 0, 0, 1, 0, 0], { stroke: color, width: 0.8, dash: [5, 2] })
  c.text(name, translate(at.x, at.y - 1), { size: 8, color, bold: true, anchor: 'middle', halo: true })
  c.text(area, translate(at.x, at.y + 7), { size: 6, color, anchor: 'middle', halo: true })
}

function drawLegend(c: PageCanvas, el: LegendElement, project: Project) {
  const entries = legendEntries(project, el)
  const size = legendSize(entries, 1)
  const m = compose(translate(el.x, el.y), scale(el.scale))
  const rectD = `M0 0 L${size.width} 0 L${size.width} ${size.height} L0 ${size.height} Z`
  c.path(rectD, m, { stroke: '#000000', width: 0.6, fill: '#ffffff' })
  c.text(el.title, compose(m, translate(LEGEND.pad, LEGEND.pad + 9)), { size: 8, color: '#000000', bold: true })
  c.path(`M0 ${LEGEND.header + LEGEND.pad - 2} L${size.width} ${LEGEND.header + LEGEND.pad - 2}`, m, { stroke: '#000000', width: 0.4 })
  entries.forEach((e, i) => {
    const cy = LEGEND.header + LEGEND.pad + i * LEGEND.row + LEGEND.row / 2
    const ix = LEGEND.pad + LEGEND.icon / 2
    if (e.kind === 'symbol') {
      const def = getSymbol(e.symbolId)
      if (def) {
        const [x0, y0, x1, y1] = def.bounds
        const k = Math.min(1, (LEGEND.row - 2) / ((y1 - y0) * MM_TO_PT), LEGEND.icon / ((x1 - x0) * MM_TO_PT)) * MM_TO_PT
        const sm = compose(m, translate(ix - ((x0 + x1) / 2) * k, cy - ((y0 + y1) / 2) * k), scale(k))
        for (const p of def.body) {
          if (p.k === 'path') c.path(p.d, sm, { stroke: SYMBOL_COLOR, width: p.w ?? DEFAULT_STROKE_MM, fill: p.fill === 'solid' ? SYMBOL_COLOR : undefined })
          else c.text(p.text, compose(sm, translate(p.x, p.y)), { size: p.size, color: SYMBOL_COLOR, bold: p.bold, anchor: p.anchor ?? 'middle' })
        }
      }
    } else if (e.kind === 'line') {
      c.path(`M${LEGEND.pad} ${cy} L${LEGEND.pad + LEGEND.icon} ${cy}`, m, { stroke: e.style.color, width: Math.min(1.5, e.style.width), dash: DASH_PT[e.style.dash] })
    } else {
      c.path(`M${LEGEND.pad + 2} ${cy - 3} h${LEGEND.icon - 4} v6 h${-(LEGEND.icon - 4)} Z`, m, { fill: e.color })
    }
    c.text(e.kind === 'symbol' ? `${e.label} (${e.count} szt.)` : e.label, compose(m, translate(LEGEND.pad + LEGEND.icon + 6, cy + 2.2)), { size: 6.2, color: '#000000' })
  })
}

export function drawElements(pdfPage: PDFPage, page: PageData, project: Project, fonts: Fonts) {
  const c = new PageCanvas(pdfPage, pageToPdfUserMatrix(page.box, page.rotate), fonts)
  const visible = new Set(project.layers.filter((l) => l.visible).map((l) => l.id))
  // obrysy pomieszczeń pod pozostałymi elementami
  const ids = [...project.order.filter((id) => project.elements[id]?.type === 'room'), ...project.order.filter((id) => project.elements[id]?.type !== 'room')]
  for (const id of ids) {
    const el: Element | undefined = project.elements[id]
    if (!el || el.page !== page.key || !visible.has(el.layerId)) continue
    if (el.type === 'symbol') drawSymbol(c, el, project)
    else if (el.type === 'line') drawLine(c, el, project)
    else if (el.type === 'text') drawTextEl(c, el)
    else if (el.type === 'measure') drawMeasure(c, el, project)
    else if (el.type === 'room') drawRoom(c, el, project)
    else drawLegend(c, el, project)
  }
}

/**
 * Eksport gotowej dokumentacji: oryginalne strony PDF (treść nienaruszona) + nowy strumień treści z elementami projektu.
 * Pliki źródłowe nie są modyfikowane – kopiujemy strony do nowego dokumentu.
 */
export async function exportProjectPdf(project: Project, sources: Record<Id, Uint8Array>, fontBytes: FontBytes, opts: ExportOptions): Promise<Uint8Array> {
  const out = await PDFDocument.create()
  out.setTitle(opts.projectName)
  out.setCreator('Planer Instalacji')
  out.setProducer('Planer Instalacji')
  const fonts = await embedFonts(out, fontBytes)
  const loaded = new Map<Id, PDFDocument>()
  for (const key of project.pageOrder) {
    const page = project.pages[key]!
    let src = loaded.get(page.sourceId)
    if (!src) {
      const bytes = sources[page.sourceId]
      if (!bytes) throw new Error('Brak pliku źródłowego PDF.')
      src = await PDFDocument.load(bytes.slice(), { ignoreEncryption: true, updateMetadata: false })
      loaded.set(page.sourceId, src)
    }
    const [copied] = await out.copyPages(src, [page.index])
    const p = out.addPage(copied!)
    drawElements(p, page, project, fonts)
  }
  if (opts.report) {
    drawReportPages(out, opts.report, opts.projectName, fonts)
    // schemat rozdzielnicy, gdy projekt ma obwody zasilane z rozdzielnicy
    const board = buildBoardDiagram(project)
    if (board.columns.length) drawBoardPage(out, board, fonts, `Schemat rozdzielnicy – ${opts.projectName}`)
  }
  if (opts.planerAttachment) {
    await out.attach(opts.planerAttachment, PLANER_ATTACHMENT_NAME, { mimeType: 'application/zip', description: 'Projekt Planer Instalacji – otwórz ten PDF w programie, aby kontynuować edycję.' })
  }
  return out.save()
}


export async function exportReportPdf(report: Report, projectName: string, fontBytes: FontBytes): Promise<Uint8Array> {
  const out = await PDFDocument.create()
  out.setTitle(`Zestawienie – ${projectName}`)
  out.setCreator('Planer Instalacji')
  const fonts = await embedFonts(out, fontBytes)
  drawReportPages(out, report, projectName, fonts)
  return out.save()
}
