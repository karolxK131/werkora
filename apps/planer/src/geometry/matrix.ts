/** Macierz afiniczna 2D w konwencji canvas/SVG: [a, b, c, d, e, f] => x' = a*x + c*y + e, y' = b*x + d*y + f. */
export type Matrix = readonly [number, number, number, number, number, number]
export interface Point {
  x: number
  y: number
}

export const IDENTITY: Matrix = [1, 0, 0, 1, 0, 0]

/** Złożenie: najpierw `n`, potem `m` (m · n). */
export function multiply(m: Matrix, n: Matrix): Matrix {
  return [
    m[0] * n[0] + m[2] * n[1],
    m[1] * n[0] + m[3] * n[1],
    m[0] * n[2] + m[2] * n[3],
    m[1] * n[2] + m[3] * n[3],
    m[0] * n[4] + m[2] * n[5] + m[4],
    m[1] * n[4] + m[3] * n[5] + m[5],
  ]
}

export function compose(...ms: Matrix[]): Matrix {
  // compose(a, b, c) = a · b · c (c stosowana pierwsza)
  return ms.reduce((acc, m) => multiply(acc, m), IDENTITY)
}

export function invert(m: Matrix): Matrix {
  const det = m[0] * m[3] - m[1] * m[2]
  if (Math.abs(det) < 1e-12) throw new Error('Macierz nieodwracalna')
  return [
    m[3] / det,
    -m[1] / det,
    -m[2] / det,
    m[0] / det,
    (m[2] * m[5] - m[3] * m[4]) / det,
    (m[1] * m[4] - m[0] * m[5]) / det,
  ]
}

export function apply(m: Matrix, p: Point): Point {
  return { x: m[0] * p.x + m[2] * p.y + m[4], y: m[1] * p.x + m[3] * p.y + m[5] }
}

export const translate = (tx: number, ty: number): Matrix => [1, 0, 0, 1, tx, ty]
export const scale = (sx: number, sy = sx): Matrix => [sx, 0, 0, sy, 0, 0]

/** Obrót o `deg` stopni zgodnie z ruchem wskazówek zegara w układzie z osią Y w dół. */
export function rotate(deg: number): Matrix {
  const r = (deg * Math.PI) / 180
  const c = round12(Math.cos(r))
  const s = round12(Math.sin(r))
  return [c, s, -s, c, 0, 0]
}

function round12(v: number): number {
  const r = Math.round(v)
  return Math.abs(v - r) < 1e-12 ? r : v
}

export function toCss(m: Matrix): string {
  return `matrix(${m.join(',')})`
}

export function distance(a: Point, b: Point): number {
  return Math.hypot(b.x - a.x, b.y - a.y)
}
