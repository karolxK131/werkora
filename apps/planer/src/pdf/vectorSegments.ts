import { apply, multiply, type Matrix, type Point } from '../geometry/matrix'
import type { Segment } from '../geometry/walls'

/** Kody operatorów pdf.js (OPS) potrzebne do odczytu linii. */
export interface OpCodes {
  save: number
  restore: number
  transform: number
  constructPath: number
  paintFormXObjectBegin: number
  paintFormXObjectEnd: number
  setLineWidth?: number
  setDash?: number
  /** operatory samego wypełnienia (fill, eoFill) – krawędzie wypełnień traktowane jak grube linie */
  fill?: number[]
}

/** Odcinek z rodzajem kreski: grubość w pt na stronie (0 = krawędź wypełnienia), czy przerywana. */
export interface StyledSegment extends Segment {
  width: number
  dashed: boolean
}

/** Kody rysowania ścieżki pdf.js (DrawOPS). */
const MOVE = 0
const LINE = 1
const CURVE = 2
const QUAD = 3
const CLOSE = 4

/** najkrótszy branych pod uwagę odcinek (pt) – odrzuca drobnicę: napisy zamienione na krzywe, kreskowanie, strzałki */
export const MIN_SEGMENT_PT = 8
/** limit odcinków na stronę (bardzo gęste rysunki CAD) */
export const MAX_SEGMENTS = 200_000

/**
 * Wyciąga proste odcinki ze ścieżek (obrysy i wypełnienia) listy operatorów pdf.js.
 * `toPage` przelicza przestrzeń użytkownika PDF na przestrzeń strony (viewport.transform przy skali 1).
 */
export function extractSegments(fnArray: ArrayLike<number>, argsArray: ArrayLike<unknown>, toPage: Matrix, ops: OpCodes, minLen = MIN_SEGMENT_PT): StyledSegment[] {
  const out: StyledSegment[] = []
  type GState = { ctm: Matrix; lw: number; dashed: boolean }
  const stack: GState[] = []
  let g: GState = { ctm: toPage, lw: 1, dashed: false }
  const fills = new Set(ops.fill ?? [])
  let width = 0
  let dashed = false
  const push = (a: Point, b: Point) => {
    const pa = apply(g.ctm, a)
    const pb = apply(g.ctm, b)
    if (Math.hypot(pb.x - pa.x, pb.y - pa.y) >= minLen) out.push({ a: pa, b: pb, width, dashed })
  }
  for (let i = 0; i < fnArray.length && out.length < MAX_SEGMENTS; i++) {
    const fn = fnArray[i]
    const args = argsArray[i] as unknown[] | null
    if (fn === ops.save) stack.push({ ...g })
    else if (fn === ops.restore) g = stack.pop() ?? g
    else if (fn === ops.transform && args) g = { ...g, ctm: multiply(g.ctm, args as unknown as Matrix) }
    else if (fn === ops.setLineWidth && args) g = { ...g, lw: Number(args[0]) || 0 }
    else if (fn === ops.setDash && args) g = { ...g, dashed: ((args[0] as ArrayLike<number> | undefined)?.length ?? 0) > 0 }
    else if (fn === ops.paintFormXObjectBegin && args) {
      stack.push({ ...g })
      const m = args[0] as Matrix | null
      if (m && m.length === 6) g = { ...g, ctm: multiply(g.ctm, m) }
    } else if (fn === ops.paintFormXObjectEnd) g = stack.pop() ?? g
    else if (fn === ops.constructPath && args) {
      // pdf.js ≥ 5: [operator rysowania, [Float32Array ścieżki], minMax]
      const data = (args[1] as ArrayLike<number>[] | undefined)?.[0]
      if (!data) continue
      const scale = Math.sqrt(Math.abs(g.ctm[0] * g.ctm[3] - g.ctm[1] * g.ctm[2]))
      // linia o grubości 0 w PDF = najcieńsza możliwa
      width = fills.has(args[0] as number) ? 0 : Math.max(g.lw * scale, 0.01)
      dashed = width > 0 && g.dashed
      let cur: Point | null = null
      let start: Point | null = null
      for (let j = 0; j < data.length; ) {
        const op = data[j++]
        if (op === MOVE) {
          cur = { x: data[j++]!, y: data[j++]! }
          start = cur
        } else if (op === LINE) {
          const p = { x: data[j++]!, y: data[j++]! }
          if (cur) push(cur, p)
          cur = p
        } else if (op === CURVE) {
          j += 4
          cur = { x: data[j++]!, y: data[j++]! }
        } else if (op === QUAD) {
          j += 2
          cur = { x: data[j++]!, y: data[j++]! }
        } else if (op === CLOSE) {
          if (cur && start && (cur.x !== start.x || cur.y !== start.y)) push(cur, start)
          cur = start
        } else break
      }
    }
  }
  return out
}

/** najcieńsza kreska uznawana za ścianę (pt) – ok. 0,3 mm */
export const MIN_WALL_STROKE_PT = 0.85

/**
 * Wybiera z linii PDF te, które są ścianami: kreski ciągłe wyraźnie grubsze od najczęstszej
 * (wymiary, osie, opisy, meble rysowane są cienko) oraz krawędzie wypełnień.
 * Zwraca [] gdy rysunek nie ma osobnej grubej kreski dla ścian.
 */
export function pickWallSegments(segs: StyledSegment[]): Segment[] {
  const byWidth = new Map<number, number>()
  for (const s of segs) {
    if (s.width <= 0 || s.dashed) continue
    const k = Math.round(s.width * 100) / 100
    byWidth.set(k, (byWidth.get(k) ?? 0) + Math.hypot(s.b.x - s.a.x, s.b.y - s.a.y))
  }
  let dominant = 0
  let best = -1
  for (const [w, len] of byWidth) if (len > best) {
    best = len
    dominant = w
  }
  const min = Math.max(MIN_WALL_STROKE_PT, dominant * 1.8)
  const thick = segs.filter((s) => !s.dashed && s.width >= min)
  if (!thick.length) return []
  const fills = segs.filter((s) => s.width === 0)
  return [...thick, ...fills].map(({ a, b }) => ({ a, b }))
}
