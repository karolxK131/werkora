import type { Point } from './matrix'

export const MM = 72 / 25.4

export interface SnapSettings {
  grid: boolean
  /** krok siatki w mm na papierze */
  gridMm: number
  /** przyciąganie do punktów elementów */
  points: boolean
  /** symbole ścienne przyklejają się do ścian (obrysy pomieszczeń, linie pomocnicze, linie PDF) i obracają zgodnie ze ścianą */
  walls: boolean
  /** trasa narysowana dwoma kliknięciami (od punktu do punktu) prowadzi się sama po ścianach */
  wallRoute: boolean
  /** blokada kąta linii co 15° (z Shift odwrotnie) */
  ortho: boolean
}

export const DEFAULT_SNAP: SnapSettings = { grid: true, gridMm: 2.5, points: true, walls: true, wallRoute: true, ortho: false }

export function snapToGrid(p: Point, stepPt: number): Point {
  return { x: Math.round(p.x / stepPt) * stepPt, y: Math.round(p.y / stepPt) * stepPt }
}

/** Najbliższy punkt z listy w promieniu tol; null gdy brak. */
export function snapToPoints(p: Point, candidates: Point[], tol: number): Point | null {
  let best: Point | null = null
  let bd = tol
  for (const c of candidates) {
    const d = Math.hypot(c.x - p.x, c.y - p.y)
    if (d <= bd) {
      bd = d
      best = c
    }
  }
  return best
}

/** Przyciąga kierunek odcinka a->p do wielokrotności `stepDeg`. */
export function snapAngle(a: Point, p: Point, stepDeg = 15): Point {
  const len = Math.hypot(p.x - a.x, p.y - a.y)
  const ang = Math.atan2(p.y - a.y, p.x - a.x)
  const step = (stepDeg * Math.PI) / 180
  const s = Math.round(ang / step) * step
  return { x: a.x + Math.cos(s) * len, y: a.y + Math.sin(s) * len }
}
