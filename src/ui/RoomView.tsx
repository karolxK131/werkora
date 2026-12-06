import type { Project, RoomElement } from '../model/types'
import { roomLabel } from './roomStyle'

const FONT = 'Arial, Helvetica, sans-serif'

export function RoomView({ el, project }: { el: RoomElement; project: Project }) {
  const { name, area, at, color } = roomLabel(project, el)
  const d = el.points.map((p, i) => `${i ? 'L' : 'M'}${p.x} ${p.y}`).join('') + 'Z'
  return (
    <g data-id={el.id} data-testid="el-room">
      <path d={d} fill={color} fillOpacity={0.07} stroke={color} strokeWidth={0.8} strokeDasharray="5 2" />
      <text x={at.x} y={at.y - 1} fontSize={8} fontWeight={700} textAnchor="middle" fill={color} fontFamily={FONT} className="el-number" data-testid="room-name">{name}</text>
      <text x={at.x} y={at.y + 7} fontSize={6} textAnchor="middle" fill={color} fontFamily={FONT} className="el-number" data-testid="room-area">{area}</text>
    </g>
  )
}
