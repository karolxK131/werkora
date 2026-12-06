import { apply, invert, type Point } from './matrix'
import { getSymbol } from '../symbols/library'
import { symbolMatrix } from '../commands/elements'
import type { Element, Project, SymbolElement } from '../model/types'
import { legendEntries, legendSize } from '../reports/legend'

export interface Rect {
  x: number
  y: number
  width: number
  height: number
}

export function distToSegment(p: Point, a: Point, b: Point): number {
  const dx = b.x - a.x
  const dy = b.y - a.y
  const len2 = dx * dx + dy * dy
  const t = len2 === 0 ? 0 : Math.max(0, Math.min(1, ((p.x - a.x) * dx + (p.y - a.y) * dy) / len2))
  return Math.hypot(p.x - (a.x + t * dx), p.y - (a.y + t * dy))
}

/** Narożniki prostokąta granic symbolu w przestrzeni strony. */
export function symbolCorners(el: SymbolElement): Point[] {
  const def = getSymbol(el.symbolId)
  const [x0, y0, x1, y1] = def?.bounds ?? [-2, -2, 2, 2]
  const m = symbolMatrix(el)
  return [
    { x: x0, y: y0 },
    { x: x1, y: y0 },
    { x: x1, y: y1 },
    { x: x0, y: y1 },
  ].map((p) => apply(m, p))
}

export function elementBounds(el: Element, project?: Project): Rect {
  let pts: Point[]
  if (el.type === 'legend') {
    const size = project ? legendSize(legendEntries(project, el), el.scale) : { width: 190 * el.scale, height: 40 * el.scale }
    return { x: el.x, y: el.y, ...size }
  }
  if (el.type === 'symbol') pts = symbolCorners(el)
  else if (el.type === 'text') {
    const w = el.text.length * el.size * 0.55
    pts = [{ x: el.x, y: el.y - el.size }, { x: el.x + w, y: el.y }]
  } else pts = el.points
  const xs = pts.map((p) => p.x)
  const ys = pts.map((p) => p.y)
  const x = Math.min(...xs)
  const y = Math.min(...ys)
  return { x, y, width: Math.max(...xs) - x, height: Math.max(...ys) - y }
}

/** Czy punkt strony trafia w element; tol w pt. */
export function hitElement(el: Element, p: Point, tol: number, project?: Project): boolean {
  if (el.type === 'legend') {
    const b = elementBounds(el, project)
    return p.x >= b.x - tol && p.x <= b.x + b.width + tol && p.y >= b.y - tol && p.y <= b.y + b.height + tol
  }
  if (el.type === 'symbol') {
    const def = getSymbol(el.symbolId)
    const [x0, y0, x1, y1] = def?.bounds ?? [-2, -2, 2, 2]
    const local = apply(invert(symbolMatrix(el)), p)
    const t = tol / (el.scale * (72 / 25.4))
    return local.x >= x0 - t && local.x <= x1 + t && local.y >= y0 - t && local.y <= y1 + t
  }
  if (el.type === 'text') {
    const b = elementBounds(el)
    return p.x >= b.x - tol && p.x <= b.x + b.width + tol && p.y >= b.y - tol && p.y <= b.y + b.height + tol
  }
  const pts = el.points
  for (let i = 0; i < pts.length - 1; i++) if (distToSegment(p, pts[i]!, pts[i + 1]!) <= tol + (el.type === 'line' ? el.style.width / 2 : 0)) return true
  if (el.type === 'measure' && el.kind === 'area' && pts.length > 2) return distToSegment(p, pts[pts.length - 1]!, pts[0]!) <= tol || pointInPolygon(p, pts)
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

export function rectContains(outer: Rect, inner: Rect): boolean {
  return inner.x >= outer.x && inner.y >= outer.y && inner.x + inner.width <= outer.x + outer.width && inner.y + inner.height <= outer.y + outer.height
}

export function rectIntersects(a: Rect, b: Rect): boolean {
  return a.x <= b.x + b.width && b.x <= a.x + a.width && a.y <= b.y + b.height && b.y <= a.y + a.height
}

export function normRect(a: Point, b: Point): Rect {
  return { x: Math.min(a.x, b.x), y: Math.min(a.y, b.y), width: Math.abs(b.x - a.x), height: Math.abs(b.y - a.y) }
}
