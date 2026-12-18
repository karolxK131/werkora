import type { Point } from '../geometry/matrix'
import { MM, snapToGrid, snapToPoints } from '../geometry/snap'
import { symbolPortPoint } from '../commands/elements'
import { getEditorStore } from '../store/editor'
import { transient } from '../store/transient'
import type { Id } from '../model/types'
import { slop } from './pointer'

export const SNAP_PX = 9

/** Punkty charakterystyczne elementów strony (porty symboli, wierzchołki linii). */
export function snapCandidates(pageKey: string, exclude: Set<Id> = new Set()): { p: Point; id: Id; kind: 'port' | 'vertex' }[] {
  const { project } = getEditorStore().getState()
  const out: { p: Point; id: Id; kind: 'port' | 'vertex' }[] = []
  for (const el of Object.values(project.elements)) {
    if (el.page !== pageKey || exclude.has(el.id)) continue
    if (el.type === 'symbol') out.push({ p: symbolPortPoint(el), id: el.id, kind: 'port' })
    else if (el.type === 'line' || el.type === 'measure' || el.type === 'room') for (const p of el.points) out.push({ p, id: el.id, kind: 'vertex' })
  }
  return out
}

export interface SnapResult {
  p: Point
  /** symbol, do którego przyciągnięto (port) */
  symbolId?: Id
  snapped: 'point' | 'grid' | 'none'
}

/** Przyciąga punkt: najpierw do punktów elementów, potem do siatki. Alt wyłącza przyciąganie. */
export function snap(p: Point, zoom: number, pageKey: string, alt: boolean, exclude?: Set<Id>): SnapResult {
  const s = transient().snap
  if (alt) return { p, snapped: 'none' }
  if (s.points) {
    const cands = snapCandidates(pageKey, exclude)
    const hit = snapToPoints(p, cands.map((c) => c.p), (SNAP_PX * slop()) / zoom)
    if (hit) {
      // port symbolu ma pierwszeństwo przed końcem trasy w tym samym miejscu (mostek od punktu, do którego już dochodzi trasa)
      const c = cands.find((x) => x.kind === 'port' && Math.abs(x.p.x - hit.x) < 1e-6 && Math.abs(x.p.y - hit.y) < 1e-6) ?? cands.find((x) => x.p === hit)!
      return { p: { ...hit }, symbolId: c.kind === 'port' ? c.id : undefined, snapped: 'point' }
    }
  }
  if (s.grid) return { p: snapToGrid(p, s.gridMm * MM), snapped: 'grid' }
  return { p, snapped: 'none' }
}
