import { polygonArea, polylineLength } from '../geometry/measure'
import type { MeasureElement, Project } from '../model/types'
import { formatArea, formatLength, pageScale } from './units'

const FONT = 'Arial, Helvetica, sans-serif'
const COLOR = '#0a6ebd'

export function MeasureView({ el, project }: { el: MeasureElement; project: Project }) {
  const sc = pageScale(project, el.page)
  const pts = el.points
  const d = pts.map((p, i) => `${i ? 'L' : 'M'}${p.x} ${p.y}`).join('') + (el.kind === 'area' ? 'Z' : '')
  let label: string
  let at = pts[pts.length - 1]!
  if (el.kind === 'area') {
    label = formatArea(polygonArea(pts), sc)
    at = { x: pts.reduce((s, p) => s + p.x, 0) / pts.length, y: pts.reduce((s, p) => s + p.y, 0) / pts.length }
  } else label = formatLength(polylineLength(pts), sc)
  return (
    <g data-id={el.id} data-testid={`el-measure-${el.kind}`}>
      <path d={d} fill={el.kind === 'area' ? 'rgba(10,110,189,0.10)' : 'none'} stroke={COLOR} strokeWidth={0.6} strokeDasharray="3 1.5" />
      {pts.map((p, i) => <circle key={i} cx={p.x} cy={p.y} r={1.2} fill={COLOR} />)}
      <text x={at.x + 3} y={at.y - 3} fontSize={7} fill={COLOR} fontFamily={FONT} fontWeight={700} className="el-number" data-testid="measure-label">{label}</text>
    </g>
  )
}
