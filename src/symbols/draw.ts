// Pomocnicze funkcje budujące ścieżki SVG symboli (mm).
const f = (n: number) => +n.toFixed(3)

export function circle(cx: number, cy: number, r: number): string {
  return `M${f(cx - r)} ${f(cy)}A${f(r)} ${f(r)} 0 1 0 ${f(cx + r)} ${f(cy)}A${f(r)} ${f(r)} 0 1 0 ${f(cx - r)} ${f(cy)}Z`
}

export function line(x1: number, y1: number, x2: number, y2: number): string {
  return `M${f(x1)} ${f(y1)}L${f(x2)} ${f(y2)}`
}

export function poly(points: [number, number][], close = false): string {
  return points.map(([x, y], i) => `${i ? 'L' : 'M'}${f(x)} ${f(y)}`).join('') + (close ? 'Z' : '')
}

export function rect(x: number, y: number, w: number, h: number): string {
  return poly([[x, y], [x + w, y], [x + w, y + h], [x, y + h]], true)
}

/** Półokrąg nad osią (wypukłością w stronę -y), środek (cx, cy). */
export function dome(cx: number, cy: number, r: number, closed = true): string {
  return `M${f(cx - r)} ${f(cy)}A${f(r)} ${f(r)} 0 0 1 ${f(cx + r)} ${f(cy)}${closed ? 'Z' : ''}`
}

/** Odcinek od (x,y) pod kątem deg (0 = w prawo, kąty zgodnie z ruchem wskazówek zegara, Y w dół). */
export function polar(x: number, y: number, deg: number, len: number): [number, number] {
  const r = (deg * Math.PI) / 180
  return [x + Math.cos(r) * len, y + Math.sin(r) * len]
}
