import type { Matrix, Point } from './matrix'
import { apply } from './matrix'

/**
 * Przeliczenie przestrzeni strony (pt, Y w dół, z /Rotate strony, początek w lewym górnym rogu CropBox)
 * na przestrzeń użytkownika PDF (Y w górę, bez /Rotate). Używane przy eksporcie.
 * box = [x0, y0, x1, y1] (CropBox, a jeśli brak – MediaBox), rotate = /Rotate strony.
 */
export function pageToPdfUserMatrix(box: readonly [number, number, number, number], rotate: number): Matrix {
  const [x0, y0, x1, y1] = box
  const r = ((rotate % 360) + 360) % 360
  switch (r) {
    case 0: // px = x0 + u, py = y1 - v
      return [1, 0, 0, -1, x0, y1]
    case 90: // px = x0 + v, py = y0 + u
      return [0, 1, 1, 0, x0, y0]
    case 180: // px = x1 - u, py = y0 + v
      return [-1, 0, 0, 1, x1, y0]
    case 270: // px = x1 - v, py = y1 - u
      return [0, -1, -1, 0, x1, y1]
    default:
      throw new Error(`Nieobsługiwany /Rotate: ${rotate}`)
  }
}

export function pageToPdfUser(box: readonly [number, number, number, number], rotate: number, p: Point): Point {
  return apply(pageToPdfUserMatrix(box, rotate), p)
}

/** Rozmiar strony w przestrzeni strony (po /Rotate). */
export function displaySize(box: readonly [number, number, number, number], rotate: number): { width: number; height: number } {
  const w = Math.abs(box[2] - box[0])
  const h = Math.abs(box[3] - box[1])
  const r = ((rotate % 360) + 360) % 360
  return r === 90 || r === 270 ? { width: h, height: w } : { width: w, height: h }
}
