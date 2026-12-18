import type { Point } from './matrix'

/** Odcinek ściany (lico) w przestrzeni strony (pt). */
export interface Segment {
  a: Point
  b: Point
  /** jednostkowa normalna w stronę pomieszczenia, gdy wiadomo, po której stronie lica jest mur */
  room?: Point
}

/** Lico do przyklejenia z własnym promieniem (pewne ściany przyciągają z dalszej odległości niż niepewne). */
export interface WallCandidate {
  seg: Segment
  tol: number
}

export interface WallHit {
  /** punkt na licu ściany najbliższy kursorowi */
  p: Point
  seg: Segment
  dist: number
  /** obrót symbolu (stopnie, zgodnie z ruchem wskazówek zegara), przy którym symbol „patrzy” od ściany w stronę kursora */
  rotation: number
}

/** Rzut punktu na odcinek: punkt, parametr t (0..1) i odległość. */
export function projectOnSegment(p: Point, s: Segment): { q: Point; t: number; d: number } {
  const vx = s.b.x - s.a.x
  const vy = s.b.y - s.a.y
  const len2 = vx * vx + vy * vy
  let t = len2 > 0 ? ((p.x - s.a.x) * vx + (p.y - s.a.y) * vy) / len2 : 0
  t = Math.max(0, Math.min(1, t))
  const q = { x: s.a.x + vx * t, y: s.a.y + vy * t }
  return { q, t, d: Math.hypot(p.x - q.x, p.y - q.y) }
}

/**
 * Obrót symbolu ściennego dla ściany `s`, tak by symbol był skierowany w stronę punktu `side`.
 * Symbole ścienne rysowane są w stronę −y (do pomieszczenia); rotate(θ) przenosi (0,−1) na (sin θ, −cos θ).
 * Kąty bliskie wielokrotności 90° są zaokrąglane (nierówności rysunku z PDF).
 */
export function wallRotation(s: Segment, side: Point): number {
  const vx = s.b.x - s.a.x
  const vy = s.b.y - s.a.y
  const len = Math.hypot(vx, vy) || 1
  // prostopadła do ściany
  let nx = -vy / len
  let ny = vx / len
  const { q } = projectOnSegment(side, s)
  if ((side.x - q.x) * nx + (side.y - q.y) * ny < 0) {
    nx = -nx
    ny = -ny
  }
  let deg = (Math.atan2(nx, -ny) * 180) / Math.PI
  deg = ((deg % 360) + 360) % 360
  const r90 = Math.round(deg / 90) * 90
  if (Math.abs(deg - r90) < 1) deg = r90
  else deg = Math.round(deg * 10) / 10
  return deg % 360
}

/** Najbliższe lico ściany w promieniu `tol`; null gdy brak. `side` – punkt po stronie pomieszczenia (domyślnie p). */
export function nearestWall(p: Point, segs: Iterable<Segment>, tol: number, side: Point = p): WallHit | null {
  const c: WallCandidate[] = []
  for (const seg of segs) c.push({ seg, tol })
  return nearestWallOf(p, c, side)
}

/**
 * Najbliższe lico spośród kandydatów (każdy z własnym promieniem). Gdy lico zna stronę pomieszczenia,
 * symbol obraca się w jej stronę (także gdy kursor jest w murze); inaczej – w stronę `side`.
 */
export function nearestWallOf(p: Point, cands: Iterable<WallCandidate>, side: Point = p): WallHit | null {
  let best: { q: Point; seg: Segment; d: number } | null = null
  for (const { seg, tol } of cands) {
    const r = projectOnSegment(p, seg)
    if (r.d <= tol && (!best || r.d < best.d)) best = { q: r.q, seg, d: r.d }
  }
  if (!best) return null
  const room = best.seg.room
  const toward = room ? { x: best.q.x + room.x * 10, y: best.q.y + room.y * 10 } : side
  return { p: best.q, seg: best.seg, dist: best.d, rotation: wallRotation(best.seg, toward) }
}

/** Siatka kubełkowa – szybkie wyszukiwanie odcinków w pobliżu punktu przy tysiącach linii z PDF. */
export class SegmentIndex<S extends Segment = Segment> {
  private readonly cells = new Map<string, S[]>()

  constructor(
    readonly segments: S[],
    private readonly cell = 24,
  ) {
    for (const s of segments) {
      const x0 = Math.floor(Math.min(s.a.x, s.b.x) / cell)
      const x1 = Math.floor(Math.max(s.a.x, s.b.x) / cell)
      const y0 = Math.floor(Math.min(s.a.y, s.b.y) / cell)
      const y1 = Math.floor(Math.max(s.a.y, s.b.y) / cell)
      // długie ukośne odcinki trafiają do wszystkich kubełków prostokąta – wystarczająco dla rzutów budynków
      if ((x1 - x0 + 1) * (y1 - y0 + 1) > 4000) continue
      for (let x = x0; x <= x1; x++)
        for (let y = y0; y <= y1; y++) {
          const k = `${x},${y}`
          const arr = this.cells.get(k)
          if (arr) arr.push(s)
          else this.cells.set(k, [s])
        }
    }
  }

  /** Odcinki, których prostokąt otaczający leży w pobliżu `p` (promień r). */
  near(p: Point, r: number): S[] {
    const c = this.cell
    const out = new Set<S>()
    for (let x = Math.floor((p.x - r) / c); x <= Math.floor((p.x + r) / c); x++)
      for (let y = Math.floor((p.y - r) / c); y <= Math.floor((p.y + r) / c); y++) for (const s of this.cells.get(`${x},${y}`) ?? []) out.add(s)
    return [...out]
  }
}

/** Krawędzie wielokąta (zamkniętego) lub łamanej. */
export function edgesOf(points: readonly Point[], closed: boolean): Segment[] {
  const out: Segment[] = []
  for (let i = 0; i + 1 < points.length; i++) out.push({ a: points[i]!, b: points[i + 1]! })
  if (closed && points.length > 2) out.push({ a: points[points.length - 1]!, b: points[0]! })
  return out
}
