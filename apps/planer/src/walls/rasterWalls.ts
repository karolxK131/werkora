/**
 * Wykrywanie ścian na obrazie rzutu (skan, zdjęcie, PDF bez linii wektorowych).
 *
 * Ściany na rzutach rysowane są grubą kreską albo wypełnieniem, a wymiary, osie, opisy i meble – cienką.
 * 1. Piksele ciemne: progowanie względem lokalnej jasności (zdjęcia z cieniem i nierównym oświetleniem).
 * 2. Grubość każdego ciemnego piksela = min(długość poziomego, pionowego odcinka ciemnych pikseli);
 *    typowa grubość cienkich kresek odczytana z histogramu, za ściany uznawane piksele wyraźnie grubsze.
 * 3. Krawędzie tak wyznaczonych pasów śledzone piksel po pikselu (dopuszcza lekkie przechylenie zdjęcia)
 *    i dzielone na proste odcinki (Douglas–Peucker). Wynik: lica ścian w pikselach obrazu.
 * Czysta funkcja – działa w Web Workerze i w testach.
 */

export interface PxSegment {
  a: { x: number; y: number }
  b: { x: number; y: number }
}

export interface RasterWallOptions {
  /** najkrótsze lico ściany w px */
  minLen: number
  /** odchylenie od prostej przy dzieleniu krawędzi, px */
  eps?: number
  /**
   * górna granica progu grubości w px – gdy znana jest rozdzielczość rysunku (PDF wektorowy):
   * kreska co najmniej tej grubości zawsze jest kandydatem na ścianę
   */
  maxThickness?: number
}

export interface RasterWallResult {
  segments: PxSegment[]
  /** próg grubości ściany w px (diagnostyka) */
  thickness: number
}

export function rgbaToGray(rgba: Uint8ClampedArray | Uint8Array, w: number, h: number): Uint8Array {
  const g = new Uint8Array(w * h)
  for (let i = 0, j = 0; i < g.length; i++, j += 4) g[i] = (rgba[j]! * 77 + rgba[j + 1]! * 150 + rgba[j + 2]! * 29) >> 8
  return g
}

/** Maska ciemnych pikseli z progiem względem średniej jasności w oknie (2r+1)². */
export function darkMask(gray: Uint8Array, w: number, h: number, r = 20): Uint8Array {
  // druga, szersza skala tła: ściany malowane jednolitym szarym wypełnieniem są grubsze niż okno r,
  // więc w ich środku średnia lokalna jest równie ciemna jak sam piksel – szersze okno je „widzi”
  const rWide = r * 3
  // obraz całkowy
  const W = w + 1
  const ii = new Float64Array(W * (h + 1))
  for (let y = 0; y < h; y++) {
    let row = 0
    for (let x = 0; x < w; x++) {
      row += gray[y * w + x]!
      ii[(y + 1) * W + x + 1] = ii[y * W + x + 1]! + row
    }
  }
  const m = new Uint8Array(w * h)
  for (let y = 0; y < h; y++) {
    const y0 = Math.max(0, y - r)
    const y1 = Math.min(h, y + r + 1)
    for (let x = 0; x < w; x++) {
      const v = gray[y * w + x]!
      if (v > 200) continue
      const x0 = Math.max(0, x - r)
      const x1 = Math.min(w, x + r + 1)
      const sum = ii[y1 * W + x1]! - ii[y0 * W + x1]! - ii[y1 * W + x0]! + ii[y0 * W + x0]!
      const mean = sum / ((x1 - x0) * (y1 - y0))
      if (v < mean * 0.72 && v < 170) {
        m[y * w + x] = 1
        continue
      }
      if (v >= 170) continue
      const wy0 = Math.max(0, y - rWide)
      const wy1 = Math.min(h, y + rWide + 1)
      const wx0 = Math.max(0, x - rWide)
      const wx1 = Math.min(w, x + rWide + 1)
      const wsum = ii[wy1 * W + wx1]! - ii[wy0 * W + wx1]! - ii[wy1 * W + wx0]! + ii[wy0 * W + wx0]!
      if (v < (wsum / ((wx1 - wx0) * (wy1 - wy0))) * 0.72) m[y * w + x] = 1
    }
  }
  return m
}

/** Maska „grubych” pikseli (ściany) i wyznaczony próg grubości. */
export function thickMask(dark: Uint8Array, w: number, h: number, maxThickness = Infinity): { mask: Uint8Array; thickness: number } {
  // plamy grubsze niż to nie są ścianami: tło za kartką, cień, ciemna ramka zdjęcia
  const cap = Math.max(40, Math.round(0.04 * Math.min(w, h)))
  const hr = new Uint16Array(w * h)
  const vr = new Uint16Array(w * h)
  for (let y = 0; y < h; y++) {
    let x = 0
    while (x < w) {
      if (!dark[y * w + x]) {
        x++
        continue
      }
      let e = x
      while (e < w && dark[y * w + e]) e++
      const len = Math.min(65535, e - x)
      for (let k = x; k < e; k++) hr[y * w + k] = len
      x = e
    }
  }
  for (let x = 0; x < w; x++) {
    let y = 0
    while (y < h) {
      if (!dark[y * w + x]) {
        y++
        continue
      }
      let e = y
      while (e < h && dark[e * w + x]) e++
      const len = Math.min(65535, e - y)
      for (let k = y; k < e; k++) vr[k * w + x] = len
      y = e
    }
  }
  const hist = new Float64Array(65)
  for (let i = 0; i < dark.length; i++) if (dark[i]) hist[Math.min(64, Math.min(hr[i]!, vr[i]!))]!++
  // typowa grubość cienkich kresek = najczęstsza grubość spośród cienkich (≤ 4 px);
  // ściany bywają większością ciemnych pikseli, więc nie szukamy w całym zakresie
  let t0 = 1
  for (let t = 1; t <= 4; t++) if (hist[t]! > hist[t0]!) t0 = t
  const T = Math.max(3, Math.min(maxThickness, Math.round(t0 * 1.6) + 1))
  const mask = new Uint8Array(w * h)
  for (let i = 0; i < dark.length; i++) if (dark[i]) {
    const t = Math.min(hr[i]!, vr[i]!)
    if (t >= T && t <= cap) mask[i] = 1
  }
  return { mask, thickness: T }
}

type Pt = { x: number; y: number }

/** Upraszczanie łamanej (Douglas–Peucker) – indeksy punktów załamania. */
function simplify(pts: Pt[], eps: number): number[] {
  const keep = new Uint8Array(pts.length)
  keep[0] = 1
  keep[pts.length - 1] = 1
  const stack: [number, number][] = [[0, pts.length - 1]]
  while (stack.length) {
    const [i, j] = stack.pop()!
    const a = pts[i]!
    const b = pts[j]!
    const dx = b.x - a.x
    const dy = b.y - a.y
    const len = Math.hypot(dx, dy) || 1
    let best = -1
    let bd = eps
    for (let k = i + 1; k < j; k++) {
      const p = pts[k]!
      const d = Math.abs((p.x - a.x) * dy - (p.y - a.y) * dx) / len
      if (d > bd) {
        bd = d
        best = k
      }
    }
    if (best >= 0) {
      keep[best] = 1
      stack.push([i, best], [best, j])
    }
  }
  const out: number[] = []
  for (let k = 0; k < pts.length; k++) if (keep[k]) out.push(k)
  return out
}

/** Prosta najlepiej dopasowana do punktów łańcucha (główna oś), przycięta do ich zasięgu. */
function fitSegment(pts: Pt[]): PxSegment {
  let mx = 0
  let my = 0
  for (const p of pts) {
    mx += p.x
    my += p.y
  }
  mx /= pts.length
  my /= pts.length
  let sxx = 0
  let syy = 0
  let sxy = 0
  for (const p of pts) {
    sxx += (p.x - mx) ** 2
    syy += (p.y - my) ** 2
    sxy += (p.x - mx) * (p.y - my)
  }
  const ang = 0.5 * Math.atan2(2 * sxy, sxx - syy)
  const ux = Math.cos(ang)
  const uy = Math.sin(ang)
  let t0 = Infinity
  let t1 = -Infinity
  for (const p of pts) {
    const t = (p.x - mx) * ux + (p.y - my) * uy
    if (t < t0) t0 = t
    if (t > t1) t1 = t
  }
  return { a: { x: mx + ux * t0, y: my + uy * t0 }, b: { x: mx + ux * t1, y: my + uy * t1 } }
}

/**
 * Śledzi krawędzie maski w jednym kierunku. `horizontal`: krawędzie górne/dolne śledzone wzdłuż x,
 * inaczej lewe/prawe wzdłuż y. Zwraca łańcuchy punktów lica (współrzędne krawędzi piksela).
 */
function traceEdges(mask: Uint8Array, w: number, h: number, horizontal: boolean, side: -1 | 1, maxGap: number): Pt[][] {
  const at = (x: number, y: number) => (x >= 0 && y >= 0 && x < w && y < h ? mask[y * w + x]! : 0)
  // piksel krawędzi: w masce, a sąsiad po stronie `side` poza maską
  const isEdge = horizontal ? (x: number, y: number) => at(x, y) === 1 && at(x, y + side) === 0 : (x: number, y: number) => at(x, y) === 1 && at(x + side, y) === 0
  const visited = new Uint8Array(w * h)
  const chains: Pt[][] = []
  const U = horizontal ? w : h // kierunek śledzenia
  const V = horizontal ? h : w
  const edge = (u: number, v: number) => (horizontal ? isEdge(u, v) : isEdge(v, u))
  const idx = (u: number, v: number) => (horizontal ? v * w + u : u * w + v)
  // współrzędna lica: krawędź górna/lewa piksela (side −1) albo dolna/prawa (side +1)
  const face = side === 1 ? 1 : 0
  for (let v = 0; v < V; v++)
    for (let u = 0; u < U; u++) {
      if (visited[idx(u, v)] || !edge(u, v)) continue
      const chain: Pt[] = []
      let cu = u
      let cv = v
      for (;;) {
        visited[idx(cu, cv)] = 1
        chain.push(horizontal ? { x: cu + 0.5, y: cv + face } : { x: cv + face, y: cu + 0.5 })
        let found = false
        for (let gap = 1; gap <= maxGap + 1 && !found; gap++) {
          const nu = cu + gap
          if (nu >= U) break
          for (const dv of [0, -1, 1]) {
            const nv = cv + dv
            if (nv < 0 || nv >= V || visited[idx(nu, nv)] || !edge(nu, nv)) continue
            cu = nu
            cv = nv
            found = true
            break
          }
        }
        if (!found) break
      }
      if (chain.length > 1) chains.push(chain)
    }
  return chains
}

export function detectWallSegments(gray: Uint8Array, w: number, h: number, opt: RasterWallOptions): RasterWallResult {
  const eps = opt.eps ?? 1.5
  const dark = darkMask(gray, w, h)
  const { mask, thickness } = thickMask(dark, w, h, opt.maxThickness)
  const segments: PxSegment[] = []
  for (const horizontal of [true, false])
    for (const side of [-1, 1] as const)
      for (const chain of traceEdges(mask, w, h, horizontal, side, 2)) {
        if (chain.length < opt.minLen * 0.8) continue
        const ks = simplify(chain, eps)
        for (let i = 0; i + 1 < ks.length; i++) {
          const part = chain.slice(ks[i]!, ks[i + 1]! + 1)
          if (part.length < 2) continue
          const s = fitSegment(part)
          if (Math.hypot(s.b.x - s.a.x, s.b.y - s.a.y) >= opt.minLen) segments.push(s)
        }
      }
  return { segments: filterSegments(segments, w, h, thickness, opt.minLen), thickness }
}

const dist2Seg = (p: Pt, s: PxSegment) => {
  const vx = s.b.x - s.a.x
  const vy = s.b.y - s.a.y
  const l2 = vx * vx + vy * vy
  const t = l2 > 0 ? Math.max(0, Math.min(1, ((p.x - s.a.x) * vx + (p.y - s.a.y) * vy) / l2)) : 0
  return Math.hypot(p.x - (s.a.x + vx * t), p.y - (s.a.y + vy * t))
}

/**
 * Odsiewa fałszywe „ściany”: odcinki wzdłuż brzegu obrazu (ramka, krawędź kartki) oraz krótkie odcinki
 * niezwiązane z żadnym długim (litery napisów, drobne elementy) – te z kursorem przyciągają „do liter”.
 */
export function filterSegments(segs: PxSegment[], w: number, h: number, thickness: number, minLen: number): PxSegment[] {
  const m = Math.max(3, thickness)
  const len = (s: PxSegment) => Math.hypot(s.b.x - s.a.x, s.b.y - s.a.y)
  const onBorder = (s: PxSegment) =>
    (s.a.x <= m && s.b.x <= m) || (s.a.x >= w - m && s.b.x >= w - m) || (s.a.y <= m && s.b.y <= m) || (s.a.y >= h - m && s.b.y >= h - m)
  const kept = segs.filter((s) => !onBorder(s))
  const longMin = Math.max(minLen * 2.5, 36)
  const longs = kept.filter((s) => len(s) >= longMin)
  const shorts = kept.filter((s) => len(s) < longMin)
  if (!shorts.length || shorts.length * longs.length > 5e7) return kept
  const reach = thickness * 2 + 2
  const near = (p: Pt) => longs.some((l) => Math.min(l.a.x, l.b.x) - reach <= p.x && p.x <= Math.max(l.a.x, l.b.x) + reach && Math.min(l.a.y, l.b.y) - reach <= p.y && p.y <= Math.max(l.a.y, l.b.y) + reach && dist2Seg(p, l) <= reach)
  return [...longs, ...shorts.filter((s) => near(s.a) || near(s.b))]
}
