import { polygonArea, polygonCentroid } from '../geometry/measure'
import type { Project, RoomElement } from '../model/types'
import { formatArea, pageScale } from './units'

const PALETTE = ['#2e7d32', '#1565c0', '#6a1b9a', '#ef6c00', '#00838f', '#ad1457', '#5d4037', '#558b2f', '#283593', '#9e9d24']

/** Stały kolor pomieszczenia wyliczony z jego id. */
export function roomColor(roomId: string): string {
  let h = 0
  for (let i = 0; i < roomId.length; i++) h = (h * 31 + roomId.charCodeAt(i)) >>> 0
  return PALETTE[h % PALETTE.length]!
}

export function roomLabel(project: Project, el: RoomElement) {
  const room = project.rooms.find((r) => r.id === el.roomId)
  return {
    name: room?.name ?? '(pomieszczenie)',
    area: formatArea(polygonArea(el.points), pageScale(project, el.page)),
    at: polygonCentroid(el.points),
    color: roomColor(el.roomId),
  }
}
