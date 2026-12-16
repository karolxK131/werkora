import type { Point } from './matrix'
import type { Calibration } from '../model/types'

export const PT_TO_MM = 25.4 / 72

export function polylineLength(points: Point[]): number {
  let s = 0
  for (let i = 1; i < points.length; i++) s += Math.hypot(points[i]!.x - points[i - 1]!.x, points[i]!.y - points[i - 1]!.y)
  return s
}

/** Pole wielokąta (wzór Gaussa), pt². */
export function polygonArea(points: Point[]): number {
  let a = 0
  for (let i = 0; i < points.length; i++) {
    const p = points[i]!
    const q = points[(i + 1) % points.length]!
    a += p.x * q.y - q.x * p.y
  }
  return Math.abs(a) / 2
}

/** Środek ciężkości wielokąta (dla zdegenerowanych – średnia wierzchołków). */
export function polygonCentroid(points: Point[]): Point {
  let a = 0
  let cx = 0
  let cy = 0
  for (let i = 0; i < points.length; i++) {
    const p = points[i]!
    const q = points[(i + 1) % points.length]!
    const f = p.x * q.y - q.x * p.y
    a += f
    cx += (p.x + q.x) * f
    cy += (p.y + q.y) * f
  }
  if (Math.abs(a) < 1e-9) return { x: points.reduce((s, p) => s + p.x, 0) / points.length, y: points.reduce((s, p) => s + p.y, 0) / points.length }
  return { x: cx / (3 * a), y: cy / (3 * a) }
}

/** Czy dwa odcinki przecinają się we wnętrzu (wspólny koniec nie liczy się). */
function segmentsCross(a: Point, b: Point, c: Point, d: Point): boolean {
  const o = (p: Point, q: Point, r: Point) => (q.x - p.x) * (r.y - p.y) - (q.y - p.y) * (r.x - p.x)
  const d1 = o(c, d, a)
  const d2 = o(c, d, b)
  const d3 = o(a, b, c)
  const d4 = o(a, b, d)
  return ((d1 > 0 && d2 < 0) || (d1 < 0 && d2 > 0)) && ((d3 > 0 && d4 < 0) || (d3 < 0 && d4 > 0))
}

/** Czy zamknięty wielokąt przecina sam siebie („kokardka”) – jego pole nie ma wtedy sensu. */
export function isSelfIntersecting(points: Point[]): boolean {
  const n = points.length
  if (n < 4) return false
  for (let i = 0; i < n; i++) {
    const a = points[i]!
    const b = points[(i + 1) % n]!
    for (let j = i + 2; j < n; j++) {
      if (i === 0 && j === n - 1) continue // sąsiednie krawędzie (zamknięcie)
      if (segmentsCross(a, b, points[j]!, points[(j + 1) % n]!)) return true
    }
  }
  return false
}

export function pointInPolygon(p: Point, poly: Point[]): boolean {
  let inside = false
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const a = poly[i]!
    const b = poly[j]!
    if (a.y > p.y !== b.y > p.y && p.x < ((b.x - a.x) * (p.y - a.y)) / (b.y - a.y) + a.x) inside = !inside
  }
  return inside
}

export function distToSegment(p: Point, a: Point, b: Point): number {
  const dx = b.x - a.x
  const dy = b.y - a.y
  const len2 = dx * dx + dy * dy
  const t = len2 === 0 ? 0 : Math.max(0, Math.min(1, ((p.x - a.x) * dx + (p.y - a.y) * dy) / len2))
  return Math.hypot(p.x - (a.x + t * dx), p.y - (a.y + t * dy))
}

/** Odległość punktu od brzegu wielokąta (zamkniętego). */
export function distToPolygonEdge(p: Point, poly: Point[]): number {
  let d = Infinity
  for (let i = 0; i < poly.length; i++) d = Math.min(d, distToSegment(p, poly[i]!, poly[(i + 1) % poly.length]!))
  return d
}

export type ScaleAccuracy = 'calibrated' | 'declared' | 'none'

export interface PageScale {
  /** mm rzeczywistości na 1 pt; null = brak skali */
  mmPerPt: number | null
  accuracy: ScaleAccuracy
}

/** sensowny zakres skali rysunku (1:N) – poza nim wynik kalibracji to pomyłka */
export const MIN_SCALE_DENOMINATOR = 1
export const MAX_SCALE_DENOMINATOR = 10000

export function calibrationFromPoints(p1: Point, p2: Point, realLengthMm: number): Calibration {
  const d = Math.hypot(p2.x - p1.x, p2.y - p1.y)
  if (d < 1e-6) throw new Error('Punkty kalibracji muszą być różne.')
  if (!(realLengthMm > 0)) throw new Error('Długość rzeczywista musi być dodatnia.')
  const den = equivalentScale(realLengthMm / d)
  if (den < MIN_SCALE_DENOMINATOR || den > MAX_SCALE_DENOMINATOR)
    throw new Error(`Podana długość daje nieprawdopodobną skalę 1:${den < 1 ? '<1' : Math.round(den)}. Sprawdź długość (w metrach) i wskazane punkty.`)
  return { p1, p2, realLengthMm, mmPerPt: realLengthMm / d, method: 'two-point' }
}

/** Kalibracja ze skali deklarowanej na rysunku (np. 1:50) – wynik szacunkowy (zależy od wydruku/eksportu PDF). */
export function calibrationFromScale(denominator: number): Calibration {
  if (!(denominator >= MIN_SCALE_DENOMINATOR && denominator <= MAX_SCALE_DENOMINATOR))
    throw new Error(`Skala musi mieścić się w zakresie 1:${MIN_SCALE_DENOMINATOR} – 1:${MAX_SCALE_DENOMINATOR}.`)
  return { p1: { x: 0, y: 0 }, p2: { x: 0, y: 0 }, realLengthMm: 0, mmPerPt: denominator * PT_TO_MM, method: 'declared-scale', scaleDenominator: denominator }
}

export function scaleOf(cal: Calibration | undefined): PageScale {
  if (!cal) return { mmPerPt: null, accuracy: 'none' }
  return { mmPerPt: cal.mmPerPt, accuracy: cal.method === 'two-point' ? 'calibrated' : 'declared' }
}

/** Długość w mm (null gdy brak skali). */
export function realLengthMm(lenPt: number, scale: PageScale): number | null {
  return scale.mmPerPt === null ? null : lenPt * scale.mmPerPt
}

export function realAreaM2(areaPt2: number, scale: PageScale): number | null {
  return scale.mmPerPt === null ? null : (areaPt2 * scale.mmPerPt * scale.mmPerPt) / 1e6
}

/** Odpowiadająca skala rysunku 1:N dla kalibracji dwupunktowej (informacyjnie). */
export function equivalentScale(mmPerPt: number): number {
  return mmPerPt / PT_TO_MM
}
