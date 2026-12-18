import type { Point } from '../geometry/matrix'
import type { Segment } from '../geometry/walls'

/**
 * Ściana = pas między dwoma równoległymi licami.
 *
 * Na rzucie ścianę od innych linii odróżnia to, że ma dwa lica w odległości grubości ściany (kilka–kilkadziesiąt cm),
 * a między nimi materiał (kreskowanie, wypełnienie, kolor). Meble, wymiary, osie, napisy i schody to pojedyncze
 * linie albo prostokąty dużo szersze niż ściana – nie mają pary. Funkcja zostawia tylko te kawałki kandydatów,
 * naprzeciw których jest drugie lico, i dla każdego zapisuje, po której stronie jest pomieszczenie.
 */

/** Kandydat na lico ściany. */
export interface FaceCandidate extends Segment {
  /** jednostkowa normalna w stronę materiału ściany, gdy znana (krawędź wypełnienia, krawędź pasa z obrazu) */
  inward?: Point
  /** grubość kreski (pt / px); lico przesuwane o połowę w stronę pomieszczenia */
  width?: number
}

/** Lico ściany z normalną w stronę pomieszczenia. */
export interface WallFace extends Segment {
  /** jednostkowa normalna w stronę pomieszczenia (od materiału ściany) */
  room?: Point
}

export interface PairOptions {
  /** najcieńsza ściana (odległość lic) */
  dmin: number
  /** najgrubsza ściana */
  dmax: number
  /** najkrótszy wspólny odcinek pary */
  minOverlap: number
  /** tolerancja kąta (radiany) – zdjęcia bywają lekko krzywe */
  angleTol?: number
}

type Prep = {
  f: FaceCandidate
  ux: number
  uy: number
  nx: number
  ny: number
  t0: number
  t1: number
  ang: number
  len: number
}

function prep(f: FaceCandidate): Prep | null {
  const dx = f.b.x - f.a.x
  const dy = f.b.y - f.a.y
  const len = Math.hypot(dx, dy)
  if (len < 1e-6) return null
  let ux = dx / len
  let uy = dy / len
  // kierunek ujednolicony (kąt w [0, π)) – para nie zależy od kolejności końców
  if (uy < 0 || (uy === 0 && ux < 0)) {
    ux = -ux
    uy = -uy
  }
  const t0 = Math.min(f.a.x * ux + f.a.y * uy, f.b.x * ux + f.b.y * uy)
  return { f, ux, uy, nx: -uy, ny: ux, t0, t1: t0 + len, ang: Math.atan2(uy, ux), len }
}

/** przedział wzdłuż lica z odległością do partnera */
type Interval = [number, number, number]

/**
 * Zostawia z kandydatów tylko lica ścian (części, naprzeciw których w odległości [dmin, dmax] leży równoległy
 * kandydat), z normalną w stronę pomieszczenia. Linia z parą po obu stronach (środkowa kreska warstwowej ściany)
 * nie jest licem.
 */
export function pairFaces(cands: readonly FaceCandidate[], opt: PairOptions): WallFace[] {
  const tol = opt.angleTol ?? 0.035
  const ps = cands.map(prep).filter((p): p is Prep => !!p)
  // kubełki kąta – porównujemy tylko prawie równoległe
  const nb = Math.max(1, Math.floor(Math.PI / tol))
  const bucket = (ang: number) => ((Math.floor((ang + Math.PI / 2) / tol) % nb) + nb) % nb
  const byAng = new Map<number, number[]>()
  ps.forEach((p, i) => {
    const k = bucket(p.ang)
    const arr = byAng.get(k)
    if (arr) arr.push(i)
    else byAng.set(k, [i])
  })
  // przedziały wzdłuż lica, osobno dla partnera po stronie +n i −n
  const plus: Interval[][] = ps.map(() => [])
  const minus: Interval[][] = ps.map(() => [])
  const angDiff = (a: number, b: number) => {
    let d = Math.abs(a - b) % Math.PI
    if (d > Math.PI / 2) d = Math.PI - d
    return d
  }
  // w każdym kubełku kąta kandydaci posortowani po odległości od początku układu wzdłuż normalnej kubełka –
  // para jest tylko w pasie ±dmax, więc nie porównujemy każdego z każdym (rysunki CAD mają dziesiątki tysięcy kresek)
  let maxLen = 0
  let maxWidth = 0
  for (const p of ps) {
    maxLen = Math.max(maxLen, p.len)
    maxWidth = Math.max(maxWidth, p.f.width ?? 0)
  }
  const pools = new Map<number, { idx: number[]; c: number[]; t0: Float64Array; t1: Float64Array }>()
  const pool = (k: number) => {
    let pl = pools.get(k)
    if (pl) return pl
    const ang = (k + 0.5) * tol - Math.PI / 2
    const nx = -Math.sin(ang)
    const ny = Math.cos(ang)
    const items: { i: number; c: number; t0: number; t1: number }[] = []
    for (const kk of [k - 1, k, k + 1])
      for (const i of byAng.get(((kk % nb) + nb) % nb) ?? []) {
        const f = ps[i]!.f
        // zasięg wzdłuż kierunku kubełka (u = (ny, −nx))
        const ta = f.a.x * ny - f.a.y * nx
        const tb = f.b.x * ny - f.b.y * nx
        items.push({ i, c: ((f.a.x + f.b.x) / 2) * nx + ((f.a.y + f.b.y) / 2) * ny, t0: Math.min(ta, tb), t1: Math.max(ta, tb) })
      }
    items.sort((x, y) => x.c - y.c)
    pl = { idx: items.map((x) => x.i), c: items.map((x) => x.c), t0: Float64Array.from(items, (x) => x.t0), t1: Float64Array.from(items, (x) => x.t1) }
    pools.set(k, pl)
    return pl
  }
  const lowerBound = (arr: number[], v: number) => {
    let lo = 0
    let hi = arr.length
    while (lo < hi) {
      const mid = (lo + hi) >> 1
      if (arr[mid]! < v) lo = mid + 1
      else hi = mid
    }
    return lo
  }
  for (let i = 0; i < ps.length; i++) {
    const p = ps[i]!
    const pl = pool(bucket(p.ang))
    const ang = (bucket(p.ang) + 0.5) * tol - Math.PI / 2
    const ci = ((p.f.a.x + p.f.b.x) / 2) * -Math.sin(ang) + ((p.f.a.y + p.f.b.y) / 2) * Math.cos(ang)
    // zapas: środki odcinków lekko ukośnych i różnej długości leżą dalej niż samo lico
    const reach = opt.dmax + (p.f.width ?? 0) + maxWidth + Math.sin(1.5 * tol) * (p.len + maxLen) + 1
    const lo = lowerBound(pl.c, ci - reach)
    const ta = p.f.a.x * Math.cos(ang) + p.f.a.y * Math.sin(ang)
    const tb = p.f.b.x * Math.cos(ang) + p.f.b.y * Math.sin(ang)
    const pt0 = Math.min(ta, tb) - opt.dmax
    const pt1 = Math.max(ta, tb) + opt.dmax
    for (let m = lo; m < pl.idx.length && pl.c[m]! <= ci + reach; m++) {
      if (pl.t1[m]! < pt0 || pl.t0[m]! > pt1) continue
      {
        const j = pl.idx[m]!
        if (j === i) continue
        const q = ps[j]!
        if (angDiff(p.ang, q.ang) > tol) continue
        // zasięg q na osi p
        const sa = q.f.a.x * p.ux + q.f.a.y * p.uy
        const sb = q.f.b.x * p.ux + q.f.b.y * p.uy
        const s0 = Math.max(p.t0, Math.min(sa, sb))
        const s1 = Math.min(p.t1, Math.max(sa, sb))
        if (s1 - s0 <= 0) continue
        // odległość w środku części wspólnej
        const tm = (s0 + s1) / 2
        const tq = (tm - Math.min(sa, sb)) / Math.max(1e-9, Math.abs(sb - sa))
        const qa = sa <= sb ? q.f.a : q.f.b
        const qb = sa <= sb ? q.f.b : q.f.a
        const mx = qa.x + (qb.x - qa.x) * tq
        const my = qa.y + (qb.y - qa.y) * tq
        const off = (mx - p.f.a.x) * p.nx + (my - p.f.a.y) * p.ny
        const d = Math.abs(off) - ((p.f.width ?? 0) + (q.f.width ?? 0)) / 2
        if (d < opt.dmin || d > opt.dmax) continue
        if (s1 - s0 < Math.max(opt.minOverlap, Math.min(0.8 * Math.abs(off), p.len * 0.9, q.len * 0.9))) continue
        const side = off > 0 ? 1 : -1
        // materiał ściany musi leżeć między licami
        if (p.f.inward && (p.f.inward.x * p.nx + p.f.inward.y * p.ny) * side < 0.5) continue
        if (q.f.inward && (q.f.inward.x * p.nx + q.f.inward.y * p.ny) * side > -0.5) continue
        // lico sięga trochę dalej niż część wspólna (narożniki, wnęki) – o połowę grubości ściany
        const ext = Math.abs(off) / 2
        ;(side > 0 ? plus : minus)[i]!.push([Math.max(p.t0, s0 - ext), Math.min(p.t1, s1 + ext), d])
      }
    }
  }
  const out: WallFace[] = []
  for (let i = 0; i < ps.length; i++) {
    const p = ps[i]!
    if (!plus[i]!.length && !minus[i]!.length) continue
    // próbkowanie wzdłuż lica: w każdym miejscu strona z najbliższym partnerem. Lico pokoju w wąskim korytarzu ma
    // partnera po obu stronach (własna ściana i ściana naprzeciw) – wygrywa bliższy, czyli własna ściana. Gdy oba
    // są podobnie blisko (środkowa kreska ściany warstwowej), to nie jest lico.
    const n = Math.max(2, Math.min(400, Math.ceil(p.len / Math.max(0.5, opt.dmin / 2))))
    const step = p.len / n
    const best = (iv: Interval[], t: number) => {
      let d = Infinity
      for (const [s0, s1, dd] of iv) if (t >= s0 && t <= s1 && dd < d) d = dd
      return d
    }
    let runSide = 0
    let runStart = 0
    const flush = (end: number) => {
      if (runSide && end - runStart >= opt.minOverlap * 0.5) {
        const room = { x: -runSide * p.nx, y: -runSide * p.ny }
        const shift = (p.f.width ?? 0) / 2
        const base = p.f.a.x * p.ux + p.f.a.y * p.uy
        const at = (t: number) => ({ x: p.f.a.x + p.ux * (t - base) + room.x * shift, y: p.f.a.y + p.uy * (t - base) + room.y * shift })
        out.push({ a: at(runStart), b: at(end), room })
      }
    }
    for (let k = 0; k <= n; k++) {
      const t = k === n ? p.t1 : p.t0 + (k + 0.5) * step
      const dp = best(plus[i]!, t)
      const dm = best(minus[i]!, t)
      let side = 0
      if (dp < Infinity && (dm === Infinity || dp * 1.5 <= dm)) side = 1
      else if (dm < Infinity && (dp === Infinity || dm * 1.5 <= dp)) side = -1
      if (k === n) side = 0
      if (side !== runSide) {
        flush(k === n ? p.t1 : p.t0 + k * step)
        runSide = side
        runStart = k === 0 ? p.t0 : p.t0 + k * step
      }
    }
  }
  return out
}

/** Łączna długość odcinków. */
export function totalLength(segs: readonly Segment[]): number {
  let s = 0
  for (const g of segs) s += Math.hypot(g.b.x - g.a.x, g.b.y - g.a.y)
  return s
}
