import { memo } from 'react'
import { getSymbol } from '../symbols/library'
import { MM_TO_PT } from '../symbols/library'
import { symbolCorners } from '../geometry/hit'
import { currentPageData, useEditor } from '../store/editor'
import { useTransient } from '../store/transient'
import type { Element, LineElement, Project, SymbolElement, TextElement } from '../model/types'
import { SymbolGlyph } from './SymbolGlyph'
import { LegendView } from './LegendView'
import { MeasureView } from './MeasureView'
import { RoomView } from './RoomView'
import { routeLabel } from '../reports/routeLabel'
import { activeCircuit, currentView } from '../store/editor'
import { polylineLength, realLengthMm, scaleOf } from '../geometry/measure'
import { getSymbol as symbolDef } from '../symbols/library'

export const DASH: Record<LineElement['style']['dash'], string | undefined> = {
  solid: undefined,
  dashed: '6 3',
  dotted: '1 2',
  dashdot: '8 3 1 3',
}

export function circuitColor(project: Project, id?: string): string | undefined {
  return id ? project.circuits.find((c) => c.id === id)?.color : undefined
}

const SymbolView = memo(function SymbolView({ el, color }: { el: SymbolElement; color: string }) {
  const def = getSymbol(el.symbolId)
  if (!def) return null
  const s = el.scale * MM_TO_PT
  const corners = symbolCorners(el)
  const maxX = Math.max(...corners.map((c) => c.x))
  const minY = Math.min(...corners.map((c) => c.y))
  return (
    <g data-id={el.id} data-testid="el-symbol" data-symbol={el.symbolId}>
      <g transform={`translate(${el.x} ${el.y}) rotate(${el.rotation}) scale(${s})`}>
        <SymbolGlyph def={def} color={color} rotation={el.rotation} />
      </g>
      {el.number ? (
        <text x={maxX + 0.8} y={minY + 5} fontSize={5.5 * Math.sqrt(el.scale)} fill={color} fontFamily="Arial, Helvetica, sans-serif" className="el-number">
          {el.number}
        </text>
      ) : null}
    </g>
  )
})

function LineView({ el, color, label }: { el: LineElement; color: string; label: string }) {
  const d = el.points.map((p, i) => `${i ? 'L' : 'M'}${p.x} ${p.y}`).join('')
  return (
    <g data-id={el.id} data-testid={`el-line-${el.kind}`}>
      <path d={d} fill="none" stroke={color} strokeWidth={el.style.width} strokeDasharray={DASH[el.style.dash]} strokeLinecap="round" strokeLinejoin="round" />
      {label && el.points.length >= 2 ? <LineLabel el={el} color={color} label={label} /> : null}
    </g>
  )
}

function LineLabel({ el, color, label }: { el: LineElement; color: string; label: string }) {
  // etykieta w połowie najdłuższego odcinka, równolegle do niego (czytelnie od dołu lub prawej)
  let best = 0
  let bi = 0
  for (let i = 0; i < el.points.length - 1; i++) {
    const a = el.points[i]!
    const b = el.points[i + 1]!
    const l = Math.hypot(b.x - a.x, b.y - a.y)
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
  return (
    <text transform={`translate(${(a.x + b.x) / 2} ${(a.y + b.y) / 2}) rotate(${ang})`} y={-2} fontSize={5} textAnchor="middle" fill={color} fontFamily="Arial, Helvetica, sans-serif"
      stroke="#fff" strokeWidth={1.2} paintOrder="stroke" strokeLinejoin="round" data-testid="route-label">
      {label}
    </text>
  )
}

function TextView({ el }: { el: TextElement }) {
  return (
    <text data-id={el.id} data-testid="el-text" transform={`translate(${el.x} ${el.y}) rotate(${el.rotation})`} fontSize={el.size} fill={el.color} fontFamily="Arial, Helvetica, sans-serif">
      {el.text}
    </text>
  )
}

export function ElementView({ el, project }: { el: Element; project: Project }) {
  switch (el.type) {
    case 'symbol':
      return <SymbolView el={el} color={circuitColor(project, el.props.circuitId) ?? '#c00000'} />
    case 'line':
      return <LineView el={el} color={el.kind === 'auxiliary' ? el.style.color : (circuitColor(project, el.circuitId) ?? el.style.color)} label={routeLabel(el, project)} />
    case 'text':
      return <TextView el={el} />
    case 'legend':
      return <LegendView el={el} project={project} />
    case 'measure':
      return <MeasureView el={el} project={project} />
    case 'room':
      return <RoomView el={el} project={project} />
  }
}

/** Elementy bieżącej strony w przestrzeni strony (SVG skalowane razem z rzutem). */
export function ElementsOverlay({ extra }: { extra?: React.ReactNode }) {
  const page = useEditor(currentPageData)
  const project = useEditor((s) => s.project)
  const preview = useTransient((s) => s.preview)
  const ghost = useTransient((s) => s.ghost)
  const draft = useTransient((s) => s.draft)
  const tool = useEditor((s) => s.tool)
  const zoom = useEditor((s) => currentView(s).zoom)
  const active = useEditor((s) => activeCircuit(s)?.id ?? null)
  const hover = useTransient((s) => s.hoverCircuit)
  const focusOn = useTransient((s) => s.circuitFocus)
  if (!page) return null
  // wyróżnienie obwodu: najechany w panelu albo aktywny – pozostałe punkty i trasy przygaszone
  const focus = hover ?? (focusOn ? active : null)
  const dimmed = (el: Element) => {
    if (!focus) return false
    if (el.type === 'symbol') return el.props.circuitId !== focus && symbolDef(el.symbolId)?.countAs !== 'board'
    if (el.type === 'line') return el.kind !== 'auxiliary' && el.circuitId !== focus
    return false
  }
  const draftLen = draft && draft.points.length && draft.cursor && tool === 'route' ? (() => {
    const pts = [...draft.points, draft.cursor!]
    const mm = realLengthMm(polylineLength(pts), scaleOf(page.calibration))
    return mm === null ? 'ustaw skalę' : `${(mm / 1000).toLocaleString('pl-PL', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} m`
  })() : null
  const p = preview ?? project
  const hidden = new Set(p.layers.filter((l) => !l.visible).map((l) => l.id))
  const ghostDef = ghost ? getSymbol(ghost.symbolId) : undefined
  return (
    <svg className="overlay-page" width={page.width} height={page.height} viewBox={`0 0 ${page.width} ${page.height}`} data-testid="elements-overlay">
      {[0, 1].map((pass) =>
        p.order.map((id) => {
          const el = p.elements[id]
          // przebieg 0: obrysy pomieszczeń (pod spodem), przebieg 1: reszta
          if (!el || el.page !== page.key || hidden.has(el.layerId) || (el.type === 'room') !== (pass === 0)) return null
          return dimmed(el) ? <g key={id} opacity={0.22} data-dimmed="1"><ElementView el={el} project={p} /></g> : <ElementView key={id} el={el} project={p} />
        }),
      )}
      {extra}
      {draft && draft.points.length ? (
        <path
          d={[...draft.points, ...(draft.cursor ? [draft.cursor] : [])].map((pt, i) => `${i ? 'L' : 'M'}${pt.x} ${pt.y}`).join('')}
          fill="none"
          stroke={tool === 'line' ? '#555' : '#1f6fe5'}
          strokeWidth={1}
          strokeDasharray="4 2"
          vectorEffect="non-scaling-stroke"
          data-testid="draft"
        />
      ) : null}
      {draftLen && draft?.cursor ? (
        <text x={draft.cursor.x + 10 / zoom} y={draft.cursor.y - 10 / zoom} fontSize={12 / zoom} fill="#1f6fe5" fontWeight={700} stroke="#fff" strokeWidth={3 / zoom} paintOrder="stroke"
          fontFamily="Arial, Helvetica, sans-serif" data-testid="draft-length">{draftLen}</text>
      ) : null}
      {ghost && ghostDef ? (
        <g transform={`translate(${ghost.x} ${ghost.y}) rotate(${ghost.rotation}) scale(${MM_TO_PT})`} opacity={0.6} data-testid="ghost">
          <SymbolGlyph def={ghostDef} color="#1f6fe5" rotation={ghost.rotation} />
        </g>
      ) : null}
    </svg>
  )
}
