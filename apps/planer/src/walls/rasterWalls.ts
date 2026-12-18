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

import { pairFaces, type FaceCandidate } from './pairs'

export interface PxSegment {
  a: { x: number; y: number }
  b: { x: number; y: number }
  /** jednostkowa normalna w stronę pomieszczenia (od materiału ściany) */
  room?: { x: number; y: number }
}

export interface RasterWallOptions {
  /** najkrótsze lico ściany w px */
  minLen: number
  /** odchylenie od prostej przy dzieleniu krawędzi, px */
  eps?: number
  /** najcieńsza ściana (odległość lic) w px; domyślnie z grubości kresek */
  minWall?: number
  /** najgrubsza ściana w px; domyślnie 5% dłuższego boku obrazu */
  maxWall?: number
  /** bez parowania lic (diagnostyka, testy starego zachowania) */
  unpaired?: boolean
  /**
   * górna granica progu grubości w px – gdy znana jest rozdzielczość rysunku (PDF wektorowy):
   * kreska co najmniej tej grubości zawsze jest kandydatem na ścianę
   */
  maxThickness?: number
}

export interface RasterWallResult {
  /** lica pasów ścian (z parą), ze stroną pomieszczenia */
  segments: PxSegment[]
  /** krawędzie grubych kresek bez pary – ściany niepewne */
  weak?: PxSegment[]
  /** próg grubości ściany w px (diagnostyka) */
  thickness: number
}

export function rgbaToGray(rgba: Uint8ClampedArray | Uint8Array, w: number, h: number): Uint8Array {
  const g = new Uint8Array(w * h)
  for (let i = 0, j = 0; i < g.length; i++, j += 4) g[i] = (rgba[j]! * 77 + rgba[j + 1]! * 150 + rgba[j + 2]! * 29) >> 8
  return g
}

/**
 * Wyrównanie kontrastu bladych zdjęć: gdy najciemniejszy tusz jest jasnoszary (prześwietlone zdjęcie,
 * wyblakły wydruk, ściany rysowane szarą kreską), skala jasności jest rozciągana tak, by tusz był ciemny,
 * a papier jasny. Obrazy z pełnym kontrastem (PDF, dobre skany) zostają bez zmian.
 */
export function normalizeContrast(gray: Uint8Array): Uint8Array {
  const hist = new Uint32Array(256)
  for (let i = 0; i < gray.length; i++) hist[gray[i]!]!++
  const at = (q: number) => {
    const n = q * gray.length
    let c = 0
    for (let v = 0; v < 256; v++) if ((c += hist[v]!) >= n) return v
    return 255
  }
  const ink = at(0.004)
  const paper = at(0.6)
  if (ink <= 60 || paper - ink < 25) return gray
  const out = new Uint8Array(gray.length)
  const k = 225 / Math.max(1, paper - ink)
  for (let i = 0; i < gray.length; i++) out[i] = Math.max(0, Math.min(255, Math.round((gray[i]! - ink) * k + 10)))
  return out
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

/**
 * Maska słabego tuszu: także jasnoszare kreski (kreskowanie ścian na zdjęciu bywa dużo jaśniejsze
 * od konturów). Lekkie rozmycie 3×3 tłumi szum matrycy; tło = najjaśniejsze rozmyte otoczenie w promieniu r
 * (średnia zawodzi między grubymi konturami ściany, które ją zaniżają).
 */
export function inkMask(gray: Uint8Array, w: number, h: number, r = 8, ratio = 0.86): Uint8Array {
  const blur = new Uint8Array(w * h)
  for (let y = 0; y < h; y++)
    for (let x = 0; x < w; x++) {
      let sum = 0
      let n = 0
      for (let dy = -1; dy <= 1; dy++)
        for (let dx = -1; dx <= 1; dx++) {
          const xx = x + dx
          const yy = y + dy
          if (xx < 0 || yy < 0 || xx >= w || yy >= h) continue
          sum += gray[yy * w + xx]!
          n++
        }
      blur[y * w + x] = Math.round(sum / n)
    }
  // maksimum w oknie (2r+1)² – rozdzielnie: poziomo, potem pionowo
  const tmp = new Uint8Array(w * h)
  for (let y = 0; y < h; y++)
    for (let x = 0; x < w; x++) {
      let m = 0
      for (let k = Math.max(0, x - r), e = Math.min(w - 1, x + r); k <= e; k++) if (blur[y * w + k]! > m) m = blur[y * w + k]!
      tmp[y * w + x] = m
    }
  const m = new Uint8Array(w * h)
  for (let x = 0; x < w; x++)
    for (let y = 0; y < h; y++) {
      let bg = 0
      for (let k = Math.max(0, y - r), e = Math.min(h - 1, y + r); k <= e; k++) if (tmp[k * w + x]! > bg) bg = tmp[k * w + x]!
      const v = blur[y * w + x]!
      if (v < 235 && v < bg * ratio) m[y * w + x] = 1
    }
  return m
}

/**
 * Ściany kreskowane (ukośne kreskowanie między cienkimi konturami): każda kreska jest cienka, więc
 * sama grubość jej nie wyróżnia. Piksele ukośnych kresek (długi odcinek po przekątnej, krótkie w poziomie
 * i pionie) liczone są w oknie (2r+1)²; gdzie jest ich gęsto, obszar uznawany jest za wypełniony.
 * Pojedyncze ukośne linie (meble, łuki drzwi) i litery napisów są za rzadkie, by przekroczyć próg.
 */
export function hatchFill(dark: Uint8Array, w: number, h: number, r = 7, minDensity = 0.1): Uint8Array {
  // długości odcinków tuszu przez każdy piksel w 4 kierunkach – liniowo, jeden przebieg na kierunek
  const runs = (dx: number, dy: number) => {
    const out = new Uint16Array(w * h)
    const starts: [number, number][] = []
    if (dy === 0) for (let y = 0; y < h; y++) starts.push([0, y])
    else if (dx === 0) for (let x = 0; x < w; x++) starts.push([x, 0])
    else {
      // przekątne: start na górnej krawędzi i na bocznej (lewa dla dx=1, prawa dla dx=−1)
      for (let x = 0; x < w; x++) starts.push([x, 0])
      for (let y = 1; y < h; y++) starts.push([dx > 0 ? 0 : w - 1, y])
    }
    const line: number[] = []
    for (const [sx, sy] of starts) {
      line.length = 0
      for (let x = sx, y = sy; x >= 0 && y >= 0 && x < w && y < h; x += dx, y += dy) line.push(y * w + x)
      let k = 0
      while (k < line.length) {
        if (!dark[line[k]!]) {
          k++
          continue
        }
        let e = k
        while (e < line.length && dark[line[e]!]) e++
        const len = Math.min(65535, e - k)
        for (let q = k; q < e; q++) out[line[q]!] = len
        k = e
      }
    }
    return out
  }
  const hr = runs(1, 0)
  const vr = runs(0, 1)
  const d1 = runs(1, 1)
  const d2 = runs(-1, 1)
  const diag = new Uint8Array(w * h)
  let any = 0
  for (let i = 0; i < dark.length; i++) {
    if (!dark[i]) continue
    const axis = Math.max(hr[i]!, vr[i]!)
    if (axis > 20) continue // fragment linii poziomej/pionowej albo plamy
    const d = Math.max(d1[i]!, d2[i]!)
    if (d >= 5 && d > 1.2 * axis) {
      diag[i] = 1
      any++
    }
  }
  const fill = new Uint8Array(w * h)
  if (!any) return fill
  // obraz całkowy: piksele ukośne oraz początki kresek w wierszach (eh) i kolumnach (ev) –
  // kreskowanie to kilka równoległych kresek, pojedyncza ukośna linia daje jeden początek w wierszu
  const W = w + 1
  const integral = (val: (i: number, x: number, y: number) => number) => {
    const ii = new Uint32Array(W * (h + 1))
    for (let y = 0; y < h; y++) {
      let row = 0
      for (let x = 0; x < w; x++) {
        row += val(y * w + x, x, y)
        ii[(y + 1) * W + x + 1] = ii[y * W + x + 1]! + row
      }
    }
    return ii
  }
  const sumIn = (ii: Uint32Array, x0: number, y0: number, x1: number, y1: number) => {
    x0 = Math.max(0, x0)
    y0 = Math.max(0, y0)
    x1 = Math.min(w, x1)
    y1 = Math.min(h, y1)
    return ii[y1 * W + x1]! - ii[y0 * W + x1]! - ii[y1 * W + x0]! + ii[y0 * W + x0]!
  }
  const iD = integral((i) => diag[i]!)
  const iH = integral((i, x) => (diag[i] && (x === 0 || !diag[i - 1]) ? 1 : 0))
  const iV = integral((i, _x, y) => (diag[i] && (y === 0 || !diag[i - w]) ? 1 : 0))
  const need = minDensity * (2 * r + 1) ** 2
  const span = 4 * r // pół szerokości pasa, w którym liczone są kreski
  const band = 2 // pół wysokości pasa (5 wierszy)
  const minStarts = 3 * (2 * band + 1) // co najmniej 3 kreski w każdym wierszu pasa (średnio)
  for (let y = r; y < h - r; y++)
    for (let x = r; x < w - r; x++) {
      if (sumIn(iD, x - r, y - r, x + r + 1, y + r + 1) < need) continue
      if (sumIn(iH, x - span, y - band, x + span + 1, y + band + 1) >= minStarts || sumIn(iV, x - band, y - span, x + band + 1, y + span + 1) >= minStarts)
        fill[y * w + x] = 1
    }
  // domknięcie (dylatacja + erozja o c px): przerwy między kreskami stają się jednolitym wypełnieniem
  const c = Math.max(2, Math.round(r / 2))
  const iF = integral((i) => fill[i]!)
  const grown = new Uint8Array(w * h)
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) if (sumIn(iF, x - c, y - c, x + c + 1, y + c + 1) > 0) grown[y * w + x] = 1
  // erozja głębsza niż dylatacja (o r − 2): okno gęstości „wylewa” wypełnienie poza kontury ściany;
  // brakującą część odbudowuje growUntilInk, które zatrzymuje się na konturze
  const e = c + Math.max(1, r - 2)
  const iG = integral((i) => grown[i]!)
  for (let y = 0; y < h; y++)
    for (let x = 0; x < w; x++) {
      const x0 = Math.max(0, x - e)
      const y0 = Math.max(0, y - e)
      const x1 = Math.min(w, x + e + 1)
      const y1 = Math.min(h, y + e + 1)
      fill[y * w + x] = sumIn(iG, x0, y0, x1, y1) === (x1 - x0) * (y1 - y0) ? 1 : 0
    }
  dropSmallBlobs(fill, w, h, (2 * r + 1) ** 2, 3 * r)
  return fill
}

/** Usuwa plamy wypełnienia o polu < minArea albo krótsze niż minLen (skrzyżowania linii mebli, schodów). */
function dropSmallBlobs(m: Uint8Array, w: number, h: number, minArea: number, minLen: number): void {
  const seen = new Uint8Array(w * h)
  const stack: number[] = []
  const blob: number[] = []
  for (let s = 0; s < m.length; s++) {
    if (!m[s] || seen[s]) continue
    blob.length = 0
    stack.push(s)
    seen[s] = 1
    let x0 = w
    let x1 = 0
    let y0 = h
    let y1 = 0
    while (stack.length) {
      const i = stack.pop()!
      blob.push(i)
      const x = i % w
      const y = (i - x) / w
      if (x < x0) x0 = x
      if (x > x1) x1 = x
      if (y < y0) y0 = y
      if (y > y1) y1 = y
      for (const j of [x > 0 ? i - 1 : -1, x < w - 1 ? i + 1 : -1, y > 0 ? i - w : -1, y < h - 1 ? i + w : -1])
        if (j >= 0 && m[j] && !seen[j]) {
          seen[j] = 1
          stack.push(j)
        }
    }
    if (blob.length < minArea || Math.max(x1 - x0, y1 - y0) + 1 < minLen) for (const i of blob) m[i] = 0
  }
}

/**
 * Dosuwa wypełnienie kreskowania do konturów ściany: rośnie o najwyżej `d` px (4-sąsiedztwo), tylko przez
 * jasne piksele – zatrzymuje się na tuszu konturu, więc lico wypada na konturze, a nie w środku ściany.
 */
export function growUntilInk(fill: Uint8Array, dark: Uint8Array, w: number, d: number): void {
  let front: number[] = []
  for (let i = 0; i < fill.length; i++) if (fill[i]) front.push(i)
  for (let step = 0; step < d && front.length; step++) {
    const next: number[] = []
    for (const i of front) {
      const x = i % w
      for (const j of [x > 0 ? i - 1 : -1, x < w - 1 ? i + 1 : -1, i - w, i + w]) {
        if (j < 0 || j >= fill.length || fill[j] || dark[j]) continue
        fill[j] = 1
        next.push(j)
      }
    }
    front = next
  }
}

/** Maska „grubych” pikseli (ściany) i wyznaczony próg grubości. */
export function thickMask(dark: Uint8Array, w: number, h: number, maxThickness = Infinity): { mask: Uint8Array; thickness: number; thin: number } {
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
  return { mask, thickness: T, thin: t0 }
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
  const norm = normalizeContrast(gray)
  const dark = darkMask(norm, w, h)
  const fill = hatchFill(inkMask(norm, w, h), w, h)
  growUntilInk(fill, dark, w, 10)
  for (let i = 0; i < dark.length; i++) dark[i] = dark[i]! | fill[i]!
  const { mask, thickness, thin } = thickMask(dark, w, h, opt.maxThickness)
  const segments: FaceCandidate[] = []
  for (const horizontal of [true, false])
    for (const side of [-1, 1] as const) {
      // materiał (maska) leży po stronie przeciwnej do `side`
      const inward = horizontal ? { x: 0, y: -side } : { x: -side, y: 0 }
      for (const chain of traceEdges(mask, w, h, horizontal, side, 2)) {
        if (chain.length < opt.minLen * 0.8) continue
        const ks = simplify(chain, eps)
        for (let i = 0; i + 1 < ks.length; i++) {
          const part = chain.slice(ks[i]!, ks[i + 1]! + 1)
          if (part.length < 2) continue
          const s = fitSegment(part)
          if (Math.hypot(s.b.x - s.a.x, s.b.y - s.a.y) >= opt.minLen) segments.push({ ...s, inward })
        }
      }
    }
  const kept = filterSegments(segments, w, h, thickness, opt.minLen) as FaceCandidate[]
  if (opt.unpaired) return { segments: kept.map(({ a, b }) => ({ a, b })), thickness }
  // ściana = pas między dwoma licami: odrzuca pojedyncze grube kreski (meble, napisy), których lica dzieli tylko grubość kreski
  const faces = pairFaces(kept, {
    // lica pojedynczej grubej kreski dzieli jej grubość – ściana musi być wyraźnie grubsza od typowej kreski
    dmin: opt.minWall ?? Math.max(5, thin * 1.6 + 1),
    dmax: opt.maxWall ?? Math.max(40, 0.05 * Math.max(w, h)),
    minOverlap: opt.minLen,
    angleTol: 0.06,
  })
  return { segments: faces.filter((f) => !roomIsWall(f, mask, w, h)), weak: kept.map(({ a, b }) => ({ a, b })), thickness }
}

/**
 * Lico, za którym „po stronie pomieszczenia” też jest materiał ściany – poprzeczna kreska wewnątrz ściany
 * (styk kreskowań, słup w ścianie). Przyklejony tam punkt stałby w środku muru.
 */
function roomIsWall(f: PxSegment, mask: Uint8Array, w: number, h: number): boolean {
  if (!f.room) return false
  let inside = 0
  let n = 0
  for (let k = 1; k <= 7; k++) {
    const t = k / 8
    for (const off of [2, 4]) {
      const x = Math.round(f.a.x + (f.b.x - f.a.x) * t + f.room.x * off - 0.5)
      const y = Math.round(f.a.y + (f.b.y - f.a.y) * t + f.room.y * off - 0.5)
      if (x < 0 || y < 0 || x >= w || y >= h) continue
      n++
      inside += mask[y * w + x]!
    }
  }
  return n > 0 && inside / n > 0.6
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
