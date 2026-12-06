import type { Point } from '../geometry/matrix'
import { snapAngle } from '../geometry/snap'
import { addElements, defaultLayerFor, symbolPortPoint } from '../commands/elements'
import { newId } from '../model/factory'
import type { LineElement, LineKind, SymbolElement } from '../model/types'
import { getEditorStore, type ToolId } from '../store/editor'
import { transient } from '../store/transient'
import { registerTool, type Tool, type ToolEvent } from './registry'
import { snap } from './snapping'
import { hitTest } from './select'

const st = () => getEditorStore().getState()

export const DEFAULT_LINE_STYLES: Record<LineKind, LineElement['style']> = {
  auxiliary: { color: '#555555', width: 0.5, dash: 'dashed' },
  connection: { color: '#c00000', width: 0.6, dash: 'dashed' },
  route: { color: '#c00000', width: 1, dash: 'solid' },
}

const KIND_LABEL: Record<LineKind, string> = { auxiliary: 'Linia pomocnicza', connection: 'Połączenie', route: 'Trasa' }

/** Stan rysowania polilinii (linia pomocnicza / trasa). */
let points: Point[] = []
let fromId: string | undefined
let lastSnapSymbol: string | undefined

function resolve(e: ToolEvent): { p: Point; symbolId?: string } {
  const r = snap(e.page, e.view.zoom, st().currentPage!, e.alt)
  let p = r.p
  // Shift: kierunek co 15° względem poprzedniego punktu (gdy nie przyciągnięto do punktu)
  const prev = points[points.length - 1]
  if (prev && e.shift && r.snapped !== 'point') p = snapAngle(prev, e.page, 15)
  transient().set({ snapPoint: r.snapped === 'point' ? r.p : null })
  return { p, symbolId: r.symbolId }
}

export function finishLine(kind: LineKind) {
  const s = st()
  const pts = points.filter((p, i) => i === 0 || p.x !== points[i - 1]!.x || p.y !== points[i - 1]!.y)
  const from = fromId
  const to = lastSnapSymbol
  reset()
  if (pts.length < 2 || !s.currentPage) return
  const logical = kind !== 'auxiliary'
  const line: LineElement = {
    id: newId('l'),
    type: 'line',
    kind,
    page: s.currentPage,
    layerId: defaultLayerFor({ type: 'line', kind }),
    points: pts,
    style: { ...DEFAULT_LINE_STYLES[kind] },
    ...(logical && from ? { fromElementId: from } : {}),
    ...(logical && to && to !== from ? { toElementId: to } : {}),
  }
  // trasa dziedziczy obwód z punktu początkowego
  const fromEl = from ? s.project.elements[from] : undefined
  if (logical && fromEl?.type === 'symbol' && fromEl.props.circuitId) line.circuitId = fromEl.props.circuitId
  s.exec(`${KIND_LABEL[kind]} (${pts.length - 1} odc.)`, (d) => addElements(d, [line]))
  s.select([line.id])
}

/** Zwraca narysowane punkty (bez duplikatów) i czyści stan rysowania. */
export function takeDraftPoints(): Point[] {
  const pts = points.filter((p, i) => i === 0 || p.x !== points[i - 1]!.x || p.y !== points[i - 1]!.y)
  reset()
  return pts
}

function reset() {
  points = []
  fromId = undefined
  lastSnapSymbol = undefined
  transient().set({ draft: null, snapPoint: null })
}

export function polylineTool(kind: LineKind, finish: () => void = () => finishLine(kind)): Tool {
  return {
    down(e) {
      if (e.button === 2) {
        finish()
        return
      }
      if (e.button !== 0) return
      const r = resolve(e)
      if (points.length === 0) fromId = r.symbolId
      lastSnapSymbol = r.symbolId
      points.push(r.p)
      transient().set({ draft: { points: [...points], cursor: r.p } })
    },
    move(e) {
      const r = resolve(e)
      if (points.length) transient().set({ draft: { points: [...points], cursor: r.p } })
    },
    dblclick() {
      // dwuklik dodał już ostatni punkt dwukrotnie – zakończ
      finish()
    },
    cancel() {
      reset()
    },
    key(e) {
      if (e.key === 'Enter') {
        finish()
        return true
      }
      if (e.key === 'Escape') {
        if (points.length) reset()
        else st().setTool('select')
        return true
      }
      if (e.key === 'Backspace' && points.length) {
        points.pop()
        transient().set({ draft: points.length ? { points: [...points], cursor: transient().draft?.cursor ?? null } : null })
        return true
      }
      return false
    },
  }
}

/** Połączenie logiczne: kliknij punkt A, potem punkt B. */
let connFrom: SymbolElement | null = null
const connectionTool: Tool = {
  down(e) {
    if (e.button !== 0) return
    const s = st()
    const id = hitTest(e.page, e.view.zoom, (el) => el.type === 'symbol')
    const el = id ? s.project.elements[id] : undefined
    if (el?.type !== 'symbol') {
      s.setStatus('Połączenie: kliknij symbol (punkt instalacji).')
      return
    }
    if (!connFrom) {
      connFrom = el
      s.select([el.id])
      transient().set({ draft: { points: [symbolPortPoint(el)], cursor: symbolPortPoint(el) } })
      s.setStatus('Połączenie: kliknij drugi punkt (Esc – anuluj).')
      return
    }
    if (el.id === connFrom.id) return
    const a = connFrom
    connFrom = null
    transient().set({ draft: null })
    const line: LineElement = {
      id: newId('l'),
      type: 'line',
      kind: 'connection',
      page: s.currentPage!,
      layerId: 'L-trasy',
      points: [symbolPortPoint(a), symbolPortPoint(el)],
      style: { ...DEFAULT_LINE_STYLES.connection },
      fromElementId: a.id,
      toElementId: el.id,
      ...(a.props.circuitId ? { circuitId: a.props.circuitId } : {}),
    }
    s.exec(`Połączenie ${a.number ?? ''} – ${el.number ?? ''}`, (d) => addElements(d, [line]))
    s.select([line.id])
  },
  move(e) {
    const d = transient().draft
    if (connFrom && d) transient().set({ draft: { points: d.points, cursor: e.page } })
  },
  cancel() {
    connFrom = null
    transient().set({ draft: null })
  },
  key(e) {
    if (e.key === 'Escape') {
      if (connFrom) {
        connFrom = null
        transient().set({ draft: null })
      } else st().setTool('select')
      return true
    }
    return false
  },
}

registerTool('line', polylineTool('auxiliary'))
registerTool('route', polylineTool('route'))
registerTool('connection', connectionTool)

export const LINE_TOOLS: { id: ToolId; label: string; title: string }[] = [
  { id: 'line', label: '╱', title: 'Linia pomocnicza (L) – klikaj kolejne punkty, Enter/dwuklik kończy, Shift – kąt co 15°' },
  { id: 'route', label: '⌇', title: 'Trasa przewodu (T) – od punktu do punktu, przyciąga do symboli' },
  { id: 'connection', label: '⇄', title: 'Połączenie punktów (C) – kliknij dwa symbole' },
]
