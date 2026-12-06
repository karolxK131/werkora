import { apply, type Point } from '../geometry/matrix'
import { viewMatrix } from '../geometry/view'
import { symbolCorners, elementBounds } from '../geometry/hit'
import { currentPageData, currentView, type EditorState } from '../store/editor'
import type { Project } from '../model/types'

export interface SelectionGeometry {
  /** wielokąty zaznaczenia w px ekranu (po jednym na element) */
  outlines: Point[][]
  /** uchwyty dla pojedynczego symbolu (px ekranu) */
  rotate?: Point
  scale?: Point
  /** środek obrotu/skali w przestrzeni strony */
  pivot?: Point
  /** wierzchołki pojedynczej linii / pomiaru / obrysu (px ekranu) – do edycji kształtu */
  vertices?: Point[]
}

export const HANDLE_OFFSET_PX = 26
export const HANDLE_HIT_PX = 9

export function selectionGeometry(s: EditorState, project: Project = s.project): SelectionGeometry {
  const page = currentPageData(s)
  if (!page) return { outlines: [] }
  const m = viewMatrix(currentView(s), page)
  const els = s.selection.map((id) => project.elements[id]).filter((e) => e && e.page === page.key)
  const outlines = els.map((el) => {
    if (el!.type === 'symbol') return symbolCorners(el!).map((p) => apply(m, p))
    const b = elementBounds(el!, project)
    const pad = 2
    return [
      { x: b.x - pad, y: b.y - pad },
      { x: b.x + b.width + pad, y: b.y - pad },
      { x: b.x + b.width + pad, y: b.y + b.height + pad },
      { x: b.x - pad, y: b.y + b.height + pad },
    ].map((p) => apply(m, p))
  })
  const geo: SelectionGeometry = { outlines }
  const lockedLayers = new Set(project.layers.filter((l) => l.locked).map((l) => l.id))
  if (els.length === 1 && els[0]!.type === 'symbol' && !els[0]!.locked && !lockedLayers.has(els[0]!.layerId)) {
    const el = els[0]!
    const o = outlines[0]!
    const pivot = { x: el.x, y: el.y }
    const ps = apply(m, pivot)
    const topMid = { x: (o[0]!.x + o[1]!.x) / 2, y: (o[0]!.y + o[1]!.y) / 2 }
    const dx = topMid.x - ps.x
    const dy = topMid.y - ps.y
    const len = Math.hypot(dx, dy) || 1
    geo.rotate = { x: topMid.x + (dx / len) * HANDLE_OFFSET_PX, y: topMid.y + (dy / len) * HANDLE_OFFSET_PX }
    // przy bardzo małym symbolu na ekranie uchwyt skali zasłaniałby symbol
    if (Math.hypot(o[2]!.x - o[0]!.x, o[2]!.y - o[0]!.y) > 24) geo.scale = o[2]
    geo.pivot = pivot
  }
  const one = els[0]
  if (els.length === 1 && one && (one.type === 'line' || one.type === 'measure' || one.type === 'room') && !one.locked && !lockedLayers.has(one.layerId)) {
    geo.vertices = one.points.map((p) => apply(m, p))
  }
  return geo
}
