import type { Point } from '../geometry/matrix'
import { routeAlongWalls } from '../geometry/wallRoute'
import type { Id, LineElement, PageKey } from '../model/types'
import { getEditorStore } from '../store/editor'
import { updateElement } from '../commands/elements'
import { drawnWalls, pdfWallIndex, wallsReady } from './walls'

const st = () => getEditorStore().getState()

/** Tolerancje w pt strony: z kalibracji (rzeczywiste mm), bez skali – stałe wartości dla typowego rzutu 1:50. */
function tolerances(pageKey: PageKey) {
  const mmPerPt = st().project.pages[pageKey]?.calibration?.mmPerPt
  return mmPerPt ? { attachTol: 600 / mmPerPt, jumpTol: 1000 / mmPerPt } : { attachTol: 35, jumpTol: 55 }
}

/** Droga A → B po licach ścian strony (ściany z PDF/obrazu, obrysy pomieszczeń, linie pomocnicze); null = brak drogi. */
export function wallPath(pageKey: PageKey, a: Point, b: Point): Point[] | null {
  const segs = drawnWalls(pageKey)
  const idx = pdfWallIndex(pageKey)
  if (idx) segs.push(...idx.segments)
  if (!segs.length) return null
  return routeAlongWalls(a, b, segs, tolerances(pageKey))
}

/** Ściany strony są jeszcze wykrywane w tle. */
export const wallsPending = (pageKey: PageKey) => !wallsReady.has(pageKey) && !drawnWalls(pageKey).length

/** „Poprowadź po ścianach” dla zaznaczonych tras: od pierwszego do ostatniego punktu trasy. */
export function routeSelectionAlongWalls(ids: Id[]): { done: number; failed: number } {
  const s = st()
  const plans: { id: Id; pts: Point[] }[] = []
  let failed = 0
  for (const id of ids) {
    const l = s.project.elements[id]
    if (l?.type !== 'line' || l.kind === 'auxiliary' || l.points.length < 2) continue
    const pts = wallPath(l.page, l.points[0]!, l.points[l.points.length - 1]!)
    if (pts && pts.length >= 2) plans.push({ id, pts })
    else failed++
  }
  if (plans.length) s.exec(`Po ścianach (${plans.length})`, (d) => { for (const p of plans) updateElement<LineElement>(d, p.id, { points: p.pts }) })
  return { done: plans.length, failed }
}
