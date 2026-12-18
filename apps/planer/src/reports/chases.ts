// Bruzdy liczone raz dla wspólnych odcinków: kilka przewodów w jednej bruździe to jedna bruzda.
// Poziomo: odcinki tras w ścianie (pod tynkiem / w peszlu, trasa na wysokości > 0) na tej samej prostej, wysokości
// i stronie są łączone (suma przedziałów). Pionowo: jedno zejście na punkt i wysokość trasy (najdłuższe z tras).
import type { Point } from '../geometry/matrix'
import { scaleOf } from '../geometry/measure'
import { getSymbol } from '../symbols/library'
import { DEFAULT_SETTINGS } from '../model/factory'
import type { LineElement, Project } from '../model/types'

/** Tolerancja „ta sama bruzda” w mm rzeczywistych (przewody obok siebie w jednej bruździe). */
const SAME_CHASE_MM = 50

interface Span { page: string; height: number; a: Point; b: Point }

/** Długość bruzd w m (bez podwójnego liczenia); partial = część tras na stronach bez skali (pominięte). */
export function chaseLength(project: Project, routes: LineElement[]): { m: number; partial: boolean } {
  const settings = project.settings ?? DEFAULT_SETTINGS
  const spans: Span[] = []
  const drops = new Map<string, number>() // `${symbolId}|${wysokość trasy}` → pion w m
  let partial = false
  for (const r of routes) {
    const method = r.method ?? settings.routeMethod ?? 'plaster'
    if (method === 'surface') continue
    const sc = scaleOf(project.pages[r.page]?.calibration)
    if (sc.mmPerPt === null) {
      partial = true
      continue
    }
    const h = r.routeHeightCm ?? settings.routeHeightCm
    if ((method === 'plaster' || method === 'conduit') && h > 0)
      for (let i = 0; i + 1 < r.points.length; i++) spans.push({ page: r.page, height: h, a: r.points[i]!, b: r.points[i + 1]! })
    for (const id of [r.fromElementId, r.toElementId]) {
      const el = id ? project.elements[id] : undefined
      if (el?.type !== 'symbol' || el.props.mountingHeightCm === undefined) continue
      if (!getSymbol(el.symbolId)) continue
      const k = `${el.id}|${h}`
      drops.set(k, Math.max(drops.get(k) ?? 0, Math.abs(h - el.props.mountingHeightCm) / 100))
    }
  }
  let m = 0
  for (const v of drops.values()) m += v
  // poziomo: grupy odcinków na wspólnej prostej (kierunek + odległość od początku układu), suma przedziałów
  const groups = new Map<string, { t0: number; t1: number }[]>()
  const scaleOfPage = new Map<string, number>()
  for (const s of spans) {
    const mmPerPt = scaleOf(project.pages[s.page]?.calibration).mmPerPt!
    scaleOfPage.set(s.page, mmPerPt)
    const tol = SAME_CHASE_MM / mmPerPt
    let dx = s.b.x - s.a.x, dy = s.b.y - s.a.y
    const len = Math.hypot(dx, dy)
    if (len < 1e-9) continue
    dx /= len
    dy /= len
    // kierunek bez zwrotu
    if (dx < -1e-9 || (Math.abs(dx) < 1e-9 && dy < 0)) {
      dx = -dx
      dy = -dy
    }
    const angle = Math.round((Math.atan2(dy, dx) * 180) / Math.PI / 0.5) * 0.5  // co 0,5°
    const rad = (angle * Math.PI) / 180
    const ux = Math.cos(rad), uy = Math.sin(rad)
    const off = -uy * s.a.x + ux * s.a.y  // odległość prostej od początku
    const key = `${s.page}|${s.height}|${angle}|${Math.round(off / tol)}`
    const t0 = ux * s.a.x + uy * s.a.y
    const t1 = ux * s.b.x + uy * s.b.y
    const list = groups.get(key) ?? []
    list.push({ t0: Math.min(t0, t1), t1: Math.max(t0, t1) })
    groups.set(key, list)
  }
  for (const [key, list] of groups) {
    const page = key.split('|')[0]!
    const mmPerPt = scaleOfPage.get(page)!
    list.sort((p, q) => p.t0 - q.t0)
    let cur = list[0]!
    let sum = 0
    for (const x of list.slice(1)) {
      if (x.t0 <= cur.t1) cur = { t0: cur.t0, t1: Math.max(cur.t1, x.t1) }
      else {
        sum += cur.t1 - cur.t0
        cur = x
      }
    }
    sum += cur.t1 - cur.t0
    m += (sum * mmPerPt) / 1000
  }
  return { m: Math.round(m * 100) / 100, partial }
}
