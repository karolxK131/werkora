import { produce } from 'immer'
import { beforeEach, describe, expect, it } from 'vitest'
import { addElements, createSymbol } from '../commands/elements'
import { createRoomOutline } from '../commands/rooms'
import type { Project, SymbolElement } from '../model/types'
import { createEditorStore, getEditorStore, setEditorStore } from '../store/editor'
import { PK, emptyProject } from '../test/fixtures'
import { snapSelectionMessage, snapSelectionToWalls } from './walls'

const st = () => getEditorStore().getState()
const sym = (id: string) => st().project.elements[id] as SymbolElement

describe('Przyklej zaznaczone do ścian', () => {
  let ids: Record<'near' | 'side' | 'far' | 'light' | 'on', string>
  beforeEach(() => {
    setEditorStore(createEditorStore(async () => { throw new Error('bez PDF w teście') }))
    const near = createSymbol('el.gn.1', PK, { x: 100, y: 15 }) // 15 pt pod górną ścianą
    const side = createSymbol('el.l.1', PK, { x: 190, y: 60 }, 45) // 10 pt od prawej ściany, krzywo
    const far = createSymbol('el.gn.1', PK, { x: 100, y: 100 }) // środek pokoju
    const light = createSymbol('el.o.wyp', PK, { x: 100, y: 10 }) // sufitowy – nie ścienny
    const on = createSymbol('el.gn.1', PK, { x: 0, y: 120 }, 90) // już na licu
    ids = { near: near.id, side: side.id, far: far.id, light: light.id, on: on.id }
    const pts = [{ x: 0, y: 0 }, { x: 200, y: 0 }, { x: 200, y: 200 }, { x: 0, y: 200 }]
    const project = produce(emptyProject(), (d) => {
      const { outline, room } = createRoomOutline(d as Project, PK, pts, 'Salon')
      if (room) d.rooms.push(room)
      addElements(d, [outline, near, side, far, light, on])
    })
    getEditorStore().setState({ project, currentPage: PK })
  })

  it('przesuwa symbole ścienne na lico i obraca je do pomieszczenia; resztę pomija', () => {
    const r = snapSelectionToWalls(Object.values(ids), 1)
    expect(r).toEqual({ snapped: 2, already: 1, far: 1, skipped: 1, pending: false })
    expect([sym(ids.near).x, sym(ids.near).y]).toEqual([100, 0])
    expect(sym(ids.near).rotation).toBe(180) // ściana u góry → symbol skierowany w dół, do pokoju
    expect([sym(ids.side).x, sym(ids.side).y]).toEqual([200, 60])
    expect(sym(ids.side).rotation).toBe(270)
    expect([sym(ids.far).x, sym(ids.far).y]).toEqual([100, 100])
    expect([sym(ids.light).x, sym(ids.light).y]).toEqual([100, 10])
    expect(sym(ids.on).rotation).toBe(90)
    expect(snapSelectionMessage(r)).toContain('Przyklejono do ścian: 2')
  })

  it('jedna operacja cofania', () => {
    snapSelectionToWalls(Object.values(ids), 1)
    st().undo()
    expect([sym(ids.near).x, sym(ids.near).y, sym(ids.near).rotation]).toEqual([100, 15, 0])
    expect([sym(ids.side).x, sym(ids.side).rotation]).toEqual([190, 45])
  })

  it('przy większym przybliżeniu promień w pt maleje – daleki punkt zostaje', () => {
    const r = snapSelectionToWalls([ids.near], 4) // 40 px / 4 = 10 pt < 15 pt
    expect(r.far).toBe(1)
    expect(sym(ids.near).y).toBe(15)
  })
})
