import type { Draft } from 'immer'
import type { Point } from '../geometry/matrix'
import { distToPolygonEdge, pointInPolygon, polygonArea } from '../geometry/measure'
import { symbolBodyCenter } from '../geometry/symbolGeom'
import { newId } from '../model/factory'
import type { Element, Id, PageKey, Project, RoomElement, SymbolElement } from '../model/types'

type D = Draft<Project>

/** Maks. odległość (pt, ok. 4 mm na wydruku) od obrysu, przy której punkt poza obrysem nadal trafia do pomieszczenia (symbole na ścianie). */
export const ROOM_EDGE_TOLERANCE_PT = 12

export function roomOutlines(project: Project, page: PageKey): RoomElement[] {
  const out: RoomElement[] = []
  for (const id of project.order) {
    const el = project.elements[id]
    if (el?.type === 'room' && el.page === page && el.points.length >= 3) out.push(el)
  }
  return out
}

/**
 * Pomieszczenie dla symbolu: obrys zawierający środek symbolu (przy zagnieżdżeniu – najmniejszy),
 * potem obrys zawierający punkt wstawienia, na końcu najbliższy obrys w tolerancji krawędzi.
 */
export function findRoomFor(outlines: RoomElement[], el: SymbolElement): Id | undefined {
  if (!outlines.length) return undefined
  const tryPoint = (p: Point) => {
    let best: RoomElement | undefined
    let bestArea = Infinity
    for (const r of outlines) {
      if (!pointInPolygon(p, r.points)) continue
      const a = polygonArea(r.points)
      if (a < bestArea) {
        best = r
        bestArea = a
      }
    }
    return best?.roomId
  }
  const center = symbolBodyCenter(el)
  const hit = tryPoint(center) ?? tryPoint({ x: el.x, y: el.y })
  if (hit) return hit
  let near: RoomElement | undefined
  let nearD = ROOM_EDGE_TOLERANCE_PT
  for (const r of outlines) {
    const d = Math.min(distToPolygonEdge(center, r.points), distToPolygonEdge({ x: el.x, y: el.y }, r.points))
    if (d <= nearD) {
      near = r
      nearD = d
    }
  }
  return near?.roomId
}

/** Pomieszczenia, które mają obrys gdziekolwiek w projekcie (tylko nimi zarządza automat). */
function outlinedRoomIds(project: Project): Set<Id> {
  const s = new Set<Id>()
  for (const el of Object.values(project.elements)) if (el.type === 'room') s.add(el.roomId)
  return s
}

/**
 * Przelicza automatyczne przypisanie symboli do pomieszczeń.
 * `symbolIds` – konkretne symbole; `pages` – wszystkie symbole na tych stronach.
 * Symbole z ręcznie wybranym pomieszczeniem (roomManual) nie są zmieniane.
 */
export function reassignRooms(d: D, opts: { symbolIds?: Iterable<Id>; pages?: Iterable<PageKey>; alsoManaged?: Iterable<Id> }) {
  const project = d as Project
  const pages = new Set(opts.pages ?? [])
  const targets = new Map<Id, SymbolElement>()
  for (const id of opts.symbolIds ?? []) {
    const el = project.elements[id]
    if (el?.type === 'symbol' && !pages.has(el.page)) targets.set(id, el)
  }
  if (pages.size) for (const el of Object.values(project.elements)) if (el.type === 'symbol' && pages.has(el.page)) targets.set(el.id, el)
  if (!targets.size) return
  const managed = outlinedRoomIds(project)
  for (const id of opts.alsoManaged ?? []) managed.add(id)
  const cache = new Map<PageKey, RoomElement[]>()
  for (const el of targets.values()) {
    if (el.props.roomManual) continue
    let outlines = cache.get(el.page)
    if (!outlines) cache.set(el.page, (outlines = roomOutlines(project, el.page)))
    const found = findRoomFor(outlines, el)
    if (found) {
      if (el.props.roomId !== found) el.props.roomId = found
    } else if (el.props.roomId && (managed.has(el.props.roomId) || !project.rooms.some((r) => r.id === el.props.roomId))) {
      // poza obrysami: zdejmujemy tylko przypisanie automatyczne (do pomieszczeń z obrysem lub nieistniejących)
      delete el.props.roomId
    }
  }
}

/** Po zmianie podanych elementów: symbole – przelicz je; obrysy pomieszczeń – przelicz ich strony. */
export function reassignAfterChange(d: D, changed: Iterable<Element | undefined>) {
  const symbolIds: Id[] = []
  const pages = new Set<PageKey>()
  for (const el of changed) {
    if (!el) continue
    if (el.type === 'symbol') symbolIds.push(el.id)
    else if (el.type === 'room') pages.add(el.page)
  }
  if (symbolIds.length || pages.size) reassignRooms(d, { symbolIds, pages })
}

export function nextRoomName(project: Project): string {
  const used = new Set(project.rooms.map((r) => r.name.toLocaleLowerCase('pl')))
  for (let i = 1; ; i++) {
    const n = `Pomieszczenie ${i}`
    if (!used.has(n.toLocaleLowerCase('pl'))) return n
  }
}

/** Tworzy pomieszczenie (lub używa istniejącego o tej nazwie) i jego obrys. */
export function createRoomOutline(project: Project, page: PageKey, points: Point[], name?: string): { outline: RoomElement; room: { id: Id; name: string } | null } {
  const n = (name ?? '').trim() || nextRoomName(project)
  const existing = project.rooms.find((r) => r.name.toLocaleLowerCase('pl') === n.toLocaleLowerCase('pl'))
  const roomId = existing?.id ?? newId('room')
  return {
    outline: { id: newId('r'), type: 'room', page, layerId: 'L-pomieszczenia', roomId, points },
    room: existing ? null : { id: roomId, name: n },
  }
}

/** Usuwa z listy pomieszczenia bez obrysu i bez żadnego przypisanego symbolu. */
export function pruneRooms(d: D, candidates: Iterable<Id>) {
  const project = d as Project
  const cands = new Set(candidates)
  if (!cands.size) return
  for (const el of Object.values(project.elements)) {
    if (el.type === 'room') cands.delete(el.roomId)
    else if (el.type === 'symbol' && el.props.roomId) cands.delete(el.props.roomId)
  }
  if (cands.size) d.rooms = d.rooms.filter((r) => !cands.has(r.id))
}

/** Ręczny wybór pomieszczenia w panelu; pusta nazwa przywraca przypisanie automatyczne z obrysów. */
export function setSymbolRoom(d: D, ids: Id[], name: string, ensure: (d: D, name: string) => Id | undefined) {
  const n = name.trim()
  const roomId = n ? ensure(d, n) : undefined
  const autos: Id[] = []
  for (const id of ids) {
    const el = d.elements[id]
    if (el?.type !== 'symbol') continue
    if (roomId) {
      if (el.props.roomId !== roomId) el.props.roomId = roomId
      if (!el.props.roomManual) el.props.roomManual = true
    } else {
      if (el.props.roomManual) delete el.props.roomManual
      if (el.props.roomId) delete el.props.roomId
      autos.push(id)
    }
  }
  if (autos.length) reassignRooms(d, { symbolIds: autos })
}

/** Zmiana nazwy pomieszczenia; zwraca false, gdy nazwa jest pusta lub zajęta przez inne pomieszczenie. */
export function renameRoom(d: D, roomId: Id, name: string): boolean {
  const n = name.trim()
  if (!n) return false
  if (d.rooms.some((r) => r.id !== roomId && r.name.toLocaleLowerCase('pl') === n.toLocaleLowerCase('pl'))) return false
  const room = d.rooms.find((r) => r.id === roomId)
  if (!room) return false
  if (room.name !== n) room.name = n
  return true
}
