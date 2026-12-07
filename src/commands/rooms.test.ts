import { describe, expect, it } from 'vitest'
import { produce } from 'immer'
import { PK, PK2, emptyProject } from '../test/fixtures'
import { addElements, cloneElements, createSymbol, deleteElements, moveElements, moveVertex, updateElement } from './elements'
import { createRoomOutline, renameRoom, setSymbolRoom } from './rooms'
import { ensureRoom } from './project'
import type { Project, RoomElement, SymbolElement } from '../model/types'

const rect = (x: number, y: number, w: number, h: number) => [{ x, y }, { x: x + w, y }, { x: x + w, y: y + h }, { x, y: y + h }]

function withRoom(p: Project, name: string, pts = rect(0, 0, 200, 200), page = PK) {
  return produce(p, (d) => {
    const { outline, room } = createRoomOutline(d as Project, page, pts, name)
    if (room) d.rooms.push(room)
    addElements(d, [outline])
  })
}
const sym = (p: Project, id: string) => p.elements[id] as SymbolElement
const roomOf = (p: Project, id: string) => p.rooms.find((r) => r.id === sym(p, id).props.roomId)?.name

describe('pomieszczenia z obrysem', () => {
  it('nowy obrys przypisuje punkty leżące w środku; punkty wstawiane później też', () => {
    const g = createSymbol('el.gn.1', PK, { x: 50, y: 50 })
    const out = createSymbol('el.gn.1', PK, { x: 500, y: 500 })
    let p = produce(emptyProject(), (d) => addElements(d, [g, out]))
    p = withRoom(p, 'Kuchnia')
    expect(roomOf(p, g.id)).toBe('Kuchnia')
    expect(sym(p, out.id).props.roomId).toBeUndefined()
    const later = createSymbol('el.l.1', PK, { x: 100, y: 120 })
    p = produce(p, (d) => addElements(d, [later]))
    expect(roomOf(p, later.id)).toBe('Kuchnia')
  })

  it('symbol ścienny tuż przy obrysie trafia do pomieszczenia (tolerancja krawędzi)', () => {
    const g = createSymbol('el.gn.1', PK, { x: 100, y: 205 }) // 5 pt poza dolną krawędzią
    let p = produce(emptyProject(), (d) => addElements(d, [g]))
    p = withRoom(p, 'Salon')
    expect(roomOf(p, g.id)).toBe('Salon')
  })

  it('przy zagnieżdżeniu wybiera najmniejszy obrys; przesunięcie zmienia pomieszczenie', () => {
    const g = createSymbol('el.gn.1', PK, { x: 30, y: 30 })
    let p = produce(emptyProject(), (d) => addElements(d, [g]))
    p = withRoom(p, 'Mieszkanie', rect(0, 0, 400, 400))
    p = withRoom(p, 'Spiżarka', rect(10, 10, 60, 60))
    expect(roomOf(p, g.id)).toBe('Spiżarka')
    p = produce(p, (d) => moveElements(d, [g.id], 200, 200))
    expect(roomOf(p, g.id)).toBe('Mieszkanie')
    p = produce(p, (d) => moveElements(d, [g.id], 500, 0))
    expect(sym(p, g.id).props.roomId).toBeUndefined()
  })

  it('ręczny wybór pomieszczenia nie jest nadpisywany; pusta nazwa wraca do automatu', () => {
    const g = createSymbol('el.gn.1', PK, { x: 50, y: 50 })
    let p = withRoom(produce(emptyProject(), (d) => addElements(d, [g])), 'Kuchnia')
    p = produce(p, (d) => setSymbolRoom(d, [g.id], 'Jadalnia', ensureRoom))
    expect(roomOf(p, g.id)).toBe('Jadalnia')
    p = produce(p, (d) => moveElements(d, [g.id], 1, 1))
    expect(roomOf(p, g.id)).toBe('Jadalnia')
    p = produce(p, (d) => setSymbolRoom(d, [g.id], '', ensureRoom))
    expect(roomOf(p, g.id)).toBe('Kuchnia')
    expect(sym(p, g.id).props.roomManual).toBeUndefined()
  })

  it('zmiana kształtu obrysu i usunięcie obrysu aktualizują przypisania; puste pomieszczenie znika', () => {
    const g = createSymbol('el.gn.1', PK, { x: 150, y: 150 })
    let p = withRoom(produce(emptyProject(), (d) => addElements(d, [g])), 'Łazienka')
    const outline = Object.values(p.elements).find((e): e is RoomElement => e.type === 'room')!
    p = produce(p, (d) => updateElement<RoomElement>(d, outline.id, { points: rect(0, 0, 100, 100) }))
    expect(sym(p, g.id).props.roomId).toBeUndefined()
    p = produce(p, (d) => updateElement<RoomElement>(d, outline.id, { points: rect(0, 0, 300, 300) }))
    expect(roomOf(p, g.id)).toBe('Łazienka')
    p = produce(p, (d) => deleteElements(d, [outline.id]))
    expect(sym(p, g.id).props.roomId).toBeUndefined()
    expect(p.rooms).toEqual([])
  })

  it('obrys na innej stronie nie wpływa na punkty; kopia obrysu wskazuje to samo pomieszczenie', () => {
    const g = createSymbol('el.gn.1', PK2, { x: 50, y: 50 })
    let p = withRoom(produce(emptyProject(), (d) => addElements(d, [g])), 'Kuchnia')
    expect(sym(p, g.id).props.roomId).toBeUndefined()
    const outline = Object.values(p.elements).find((e): e is RoomElement => e.type === 'room')!
    p = produce(p, (d) => addElements(d, cloneElements([outline], 0, 0, PK2)))
    expect(roomOf(p, g.id)).toBe('Kuchnia')
    expect(p.rooms).toHaveLength(1)
  })

  it('zmiana nazwy odrzuca nazwę zajętą i pustą', () => {
    let p = withRoom(withRoom(emptyProject(), 'A', rect(0, 0, 10, 10)), 'B', rect(20, 0, 10, 10))
    const a = p.rooms.find((r) => r.name === 'A')!
    let ok = true
    p = produce(p, (d) => { ok = renameRoom(d, a.id, 'b') })
    expect(ok).toBe(false)
    p = produce(p, (d) => { ok = renameRoom(d, a.id, ' Kuchnia ') })
    expect(ok).toBe(true)
    expect(p.rooms.map((r) => r.name)).toEqual(['Kuchnia', 'B'])
  })

  it('przeciągnięcie wierzchołka obrysu przelicza przypisania', () => {
    const g = createSymbol('el.gn.1', PK, { x: 150, y: 50 })
    let p = withRoom(produce(emptyProject(), (d) => addElements(d, [g])), 'Hol', rect(0, 0, 100, 100))
    expect(sym(p, g.id).props.roomId).toBeUndefined()
    const outline = Object.values(p.elements).find((e): e is RoomElement => e.type === 'room')!
    p = produce(p, (d) => {
      moveVertex(d, outline.id, 1, { x: 200, y: 0 })
      moveVertex(d, outline.id, 2, { x: 200, y: 100 })
    })
    expect(roomOf(p, g.id)).toBe('Hol')
  })
})

describe('edycja wierzchołków tras', () => {
  it('koniec trasy przyklejany do symbolu i odklejany', () => {
    const a = createSymbol('el.gn.1', PK, { x: 0, y: 0 })
    const b = createSymbol('el.gn.1', PK, { x: 300, y: 0 })
    let p = produce(emptyProject(), (d) => addElements(d, [a, b, { id: 'r', type: 'line', kind: 'route', page: PK, layerId: 'L-trasy', points: [{ x: 0, y: 10 }, { x: 100, y: 10 }], style: { color: '#000', width: 1, dash: 'solid' }, fromElementId: a.id }]))
    p = produce(p, (d) => moveVertex(d, 'r', 1, { x: 300, y: 5 }, b.id))
    expect(p.elements.r).toMatchObject({ fromElementId: a.id, toElementId: b.id })
    p = produce(p, (d) => moveVertex(d, 'r', 0, { x: 50, y: 50 }))
    expect((p.elements.r as import('../model/types').LineElement).fromElementId).toBeUndefined()
    expect((p.elements.r as import('../model/types').LineElement).points[0]).toEqual({ x: 50, y: 50 })
  })
})
