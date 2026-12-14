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
export function extractSegments(fnArray: ArrayLike<number>, argsArray: ArrayLike<unknown>, toPage: Matrix, ops: OpCodes, minLen = MIN_SEGMENT_PT): Segment[] {
  const out: Segment[] = []
  const stack: Matrix[] = []
  let ctm: Matrix = toPage
  const push = (a: Point, b: Point) => {
    const pa = apply(ctm, a)
    const pb = apply(ctm, b)
    if (Math.hypot(pb.x - pa.x, pb.y - pa.y) >= minLen) out.push({ a: pa, b: pb })
  }
  for (let i = 0; i < fnArray.length && out.length < MAX_SEGMENTS; i++) {
    const fn = fnArray[i]
    const args = argsArray[i] as unknown[] | null
    if (fn === ops.save) stack.push(ctm)
    else if (fn === ops.restore) ctm = stack.pop() ?? ctm
    else if (fn === ops.transform && args) ctm = multiply(ctm, args as unknown as Matrix)
    else if (fn === ops.paintFormXObjectBegin && args) {
      stack.push(ctm)
      const m = args[0] as Matrix | null
      if (m && m.length === 6) ctm = multiply(ctm, m)
    } else if (fn === ops.paintFormXObjectEnd) ctm = stack.pop() ?? ctm
    else if (fn === ops.constructPath && args) {
      // pdf.js ≥ 5: [operator rysowania, [Float32Array ścieżki], minMax]
      const data = (args[1] as ArrayLike<number>[] | undefined)?.[0]
      if (!data) continue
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
