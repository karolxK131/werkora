// Prowadzenie trasy po licach ścian: najkrótsza droga z punktu A do B po odcinkach ścian (strefy instalacyjne biegną
// wzdłuż ścian), z przeskokami między pobliskimi końcami ścian (przejście przez ścianę, otwór drzwiowy) – droższymi,
// żeby trasa wolała iść po ścianie. Czysta geometria na odcinkach w pt strony.
import type { Point } from './matrix'
import { projectOnSegment, type Segment } from './walls'

export interface WallRouteOptions {
  /** jak daleko od ściany mogą leżeć A i B (pt) */
  attachTol: number
  /** największy przeskok między końcami/odcinkami ścian (pt) */
  jumpTol: number
  /** mnożnik kosztu przeskoku (> 1 = trasa woli iść po ścianie) */
  jumpPenalty?: number
  /** limit odcinków branych pod uwagę (najbliższe A i B) */
  maxSegments?: number
}

const dist = (p: Point, q: Point) => Math.hypot(p.x - q.x, p.y - q.y)

/** Punkt przecięcia odcinków (z tolerancją na końcach) albo null. */
function intersect(s: Segment, u: Segment): { t: number; v: number; p: Point } | null {
  const rx = s.b.x - s.a.x, ry = s.b.y - s.a.y
  const qx = u.b.x - u.a.x, qy = u.b.y - u.a.y
  const den = rx * qy - ry * qx
  if (Math.abs(den) < 1e-9) return null
  const t = ((u.a.x - s.a.x) * qy - (u.a.y - s.a.y) * qx) / den
  const v = ((u.a.x - s.a.x) * ry - (u.a.y - s.a.y) * rx) / den
  const e = 1e-6
  if (t < -e || t > 1 + e || v < -e || v > 1 + e) return null
  return { t: Math.min(1, Math.max(0, t)), v: Math.min(1, Math.max(0, v)), p: { x: s.a.x + rx * t, y: s.a.y + ry * t } }
}

/**
 * Droga A → B po ścianach: [A, rzut A na ścianę, …narożniki…, rzut B, B]. null, gdy A lub B nie leży przy ścianie
 * albo ściany nie łączą się w drogę.
 */
export function routeAlongWalls(a: Point, b: Point, all: Segment[], o: WallRouteOptions): Point[] | null {
  const penalty = o.jumpPenalty ?? 3
  // odcinki w prostokącie wokół A i B (z zapasem) – droga po ścianach rzadko wychodzi daleko poza niego
  const pad = Math.max(dist(a, b) * 0.6, o.jumpTol * 3)
  const x0 = Math.min(a.x, b.x) - pad, x1 = Math.max(a.x, b.x) + pad
  const y0 = Math.min(a.y, b.y) - pad, y1 = Math.max(a.y, b.y) + pad
  let segs = all.filter((s) => Math.max(s.a.x, s.b.x) >= x0 && Math.min(s.a.x, s.b.x) <= x1 && Math.max(s.a.y, s.b.y) >= y0 && Math.min(s.a.y, s.b.y) <= y1 && dist(s.a, s.b) > 1e-6)
  const max = o.maxSegments ?? 800
  if (segs.length > max) {
    const mid = { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 }
    segs = segs.map((s) => ({ s, d: projectOnSegment(mid, s).d })).sort((p, q) => p.d - q.d).slice(0, max).map((x) => x.s)
  }
  if (!segs.length) return null

  // węzły na odcinkach: (indeks odcinka, t) → id węzła; węzły w tym samym miejscu są scalane
  const nodes: Point[] = []
  const key = (p: Point) => `${Math.round(p.x * 100)},${Math.round(p.y * 100)}`
  const byKey = new Map<string, number>()
  const node = (p: Point) => {
    const k = key(p)
    let id = byKey.get(k)
    if (id === undefined) {
      id = nodes.length
      nodes.push(p)
      byKey.set(k, id)
    }
    return id
  }
  const onSeg: { t: number; id: number }[][] = segs.map((s) => [{ t: 0, id: node(s.a) }, { t: 1, id: node(s.b) }])
  const adj = new Map<number, { to: number; w: number }[]>()
  const edge = (i: number, j: number, w: number) => {
    if (i === j) return
    adj.set(i, [...(adj.get(i) ?? []), { to: j, w }])
    adj.set(j, [...(adj.get(j) ?? []), { to: i, w }])
  }
  // przecięcia ścian (narożniki, trójniki)
  for (let i = 0; i < segs.length; i++)
    for (let j = i + 1; j < segs.length; j++) {
      const x = intersect(segs[i]!, segs[j]!)
      if (!x) continue
      const id = node(x.p)
      onSeg[i]!.push({ t: x.t, id })
      onSeg[j]!.push({ t: x.v, id })
    }
  // przeskoki: koniec ściany → najbliższy punkt innej ściany w zasięgu (grubość ściany, otwór, szczelina narożnika)
  for (let i = 0; i < segs.length; i++)
    for (const end of [segs[i]!.a, segs[i]!.b]) {
      const from = node(end)
      for (let j = 0; j < segs.length; j++) {
        if (j === i) continue
        const pr = projectOnSegment(end, segs[j]!)
        if (pr.d < 1e-6 || pr.d > o.jumpTol) continue
        const id = node(pr.q)
        onSeg[j]!.push({ t: pr.t, id })
        edge(from, id, pr.d * penalty)
      }
    }
  // A i B: rzut na każdą ścianę w zasięgu
  const A = nodes.length
  nodes.push(a)
  const B = nodes.length
  nodes.push(b)
  for (const [pt, id] of [[a, A], [b, B]] as const) {
    let any = false
    for (let j = 0; j < segs.length; j++) {
      const pr = projectOnSegment(pt, segs[j]!)
      if (pr.d > o.attachTol) continue
      any = true
      const q = node(pr.q)
      onSeg[j]!.push({ t: pr.t, id: q })
      edge(id, q, pr.d)
    }
    if (!any) return null
  }
  // krawędzie wzdłuż odcinków
  for (const list of onSeg) {
    list.sort((p, q) => p.t - q.t)
    for (let k = 0; k + 1 < list.length; k++) edge(list[k]!.id, list[k + 1]!.id, dist(nodes[list[k]!.id]!, nodes[list[k + 1]!.id]!))
  }
  // Dijkstra (kopiec binarny)
  const d = new Float64Array(nodes.length).fill(Infinity)
  const prev = new Int32Array(nodes.length).fill(-1)
  d[A] = 0
  const heap: [number, number][] = [[0, A]]
  const push = (x: [number, number]) => {
    heap.push(x)
    let i = heap.length - 1
    while (i > 0) {
      const p = (i - 1) >> 1
      if (heap[p]![0] <= heap[i]![0]) break
      ;[heap[p], heap[i]] = [heap[i]!, heap[p]!]
      i = p
    }
  }
  const pop = () => {
    const top = heap[0]!
    const last = heap.pop()!
    if (heap.length) {
      heap[0] = last
      let i = 0
      for (;;) {
        const l = 2 * i + 1, r = l + 1
        let m = i
        if (l < heap.length && heap[l]![0] < heap[m]![0]) m = l
        if (r < heap.length && heap[r]![0] < heap[m]![0]) m = r
        if (m === i) break
        ;[heap[m], heap[i]] = [heap[i]!, heap[m]!]
        i = m
      }
    }
    return top
  }
  while (heap.length) {
    const [du, u] = pop()
    if (du > d[u]!) continue
    if (u === B) break
    for (const e of adj.get(u) ?? []) {
      const nd = du + e.w
      if (nd < d[e.to]!) {
        d[e.to] = nd
        prev[e.to] = u
        push([nd, e.to])
      }
    }
  }
  if (!Number.isFinite(d[B]!)) return null
  const path: Point[] = []
  for (let u = B; u !== -1; u = prev[u]!) path.push(nodes[u]!)
  path.reverse()
  return simplify(path)
}

/** Usuwa powtórzone punkty i wierzchołki leżące na prostej między sąsiadami. */
export function simplify(pts: Point[]): Point[] {
  const out: Point[] = []
  for (const p of pts) {
    if (out.length && dist(out[out.length - 1]!, p) < 1e-6) continue
    while (out.length >= 2) {
      const a = out[out.length - 2]!, b = out[out.length - 1]!
      const cross = (b.x - a.x) * (p.y - a.y) - (b.y - a.y) * (p.x - a.x)
      const dot = (b.x - a.x) * (p.x - b.x) + (b.y - a.y) * (p.y - b.y)
      if (Math.abs(cross) < 1e-6 * Math.max(1, dist(a, p)) && dot >= 0) out.pop()
      else break
    }
    out.push(p)
  }
  return out
}
