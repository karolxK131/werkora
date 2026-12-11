import { describe, expect, it } from 'vitest'
import { emptyHistory, execute, undo } from '../store/history'
import { createProject, pageKey } from '../model/factory'
import type { LineElement, Project, SymbolElement } from '../model/types'
import { addElements, applyRenumber, cloneElements, createSymbol, deleteElements, moveElements, rotateElements, setNumber, setScale, symbolPortPoint } from './elements'

const PK = pageKey('src', 0)
function base(): Project {
  const p = createProject()
  p.sources.push({ id: 'src', fileName: 'a.pdf', sha256: 'x', byteLength: 1, pageCount: 1 })
  p.pages[PK] = { key: PK, sourceId: 'src', index: 0, width: 1000, height: 700, rotate: 0, box: [0, 0, 1000, 700] }
  p.pageOrder.push(PK)
  return p
}

/** Wykonuje komendę i sprawdza, że cofnięcie przywraca dokładnie stan wyjściowy. */
function run(p: Project, fn: (d: any) => void) {
  const r = execute(p, emptyHistory(), 't', fn)
  expect(undo(r.state, r.history).state).toEqual(p)
  return r.state
}

describe('komendy edycji', () => {
  it('dodanie symbolu nadaje numer wg kategorii', () => {
    let p = base()
    p = run(p, (d) => addElements(d, [createSymbol('el.gn.1', PK, { x: 10, y: 10 }), createSymbol('el.gn.2', PK, { x: 20, y: 10 }), createSymbol('el.l.1', PK, { x: 30, y: 10 })]))
    const nums = Object.values(p.elements).map((e) => (e as SymbolElement).number)
    expect(nums).toEqual(['G1', 'G2', 'Ł1'])
  })

  it('przesuwanie, obrót i skala są cofalne', () => {
    let p = base()
    const s = createSymbol('el.gn.1', PK, { x: 100, y: 100 })
    p = run(p, (d) => addElements(d, [s]))
    p = run(p, (d) => moveElements(d, [s.id], 12.5, -3))
    expect(p.elements[s.id]).toMatchObject({ x: 112.5, y: 97 })
    p = run(p, (d) => rotateElements(d, [s.id], 90))
    expect((p.elements[s.id] as SymbolElement).rotation).toBe(90)
    p = run(p, (d) => rotateElements(d, [s.id], 300))
    expect((p.elements[s.id] as SymbolElement).rotation).toBe(30)
    p = run(p, (d) => setScale(d, [s.id], 2))
    expect((p.elements[s.id] as SymbolElement).scale).toBe(2)
  })

  it('obrót grupy wokół wspólnego środka', () => {
    let p = base()
    const a = createSymbol('el.gn.1', PK, { x: 0, y: 0 })
    const b = createSymbol('el.gn.1', PK, { x: 100, y: 0 })
    p = run(p, (d) => addElements(d, [a, b]))
    p = run(p, (d) => rotateElements(d, [a.id, b.id], 90))
    expect(p.elements[a.id]).toMatchObject({ x: 50, y: -50, rotation: 90 })
    expect((p.elements[b.id] as SymbolElement).x).toBeCloseTo(50)
    expect((p.elements[b.id] as SymbolElement).y).toBeCloseTo(50)
  })

  it('połączenie podąża za przesuwanym symbolem', () => {
    let p = base()
    const a = createSymbol('el.gn.1', PK, { x: 0, y: 0 })
    const b = createSymbol('el.l.1', PK, { x: 100, y: 0 })
    p = run(p, (d) => addElements(d, [a, b]))
    const line: LineElement = { id: 'l1', type: 'line', kind: 'connection', page: PK, layerId: 'L-trasy', points: [symbolPortPoint(a), symbolPortPoint(b)], style: { color: '#000', width: 0.5, dash: 'solid' }, fromElementId: a.id, toElementId: b.id }
    p = run(p, (d) => addElements(d, [line]))
    p = run(p, (d) => moveElements(d, [b.id], 0, 50))
    const l = p.elements.l1 as LineElement
    expect(l.points[0]).toEqual(symbolPortPoint(a))
    expect(l.points[1]).toEqual(symbolPortPoint(p.elements[b.id] as SymbolElement))
    p = run(p, (d) => deleteElements(d, [a.id]))
    expect((p.elements.l1 as LineElement).fromElementId).toBeUndefined()
  })

  it('numer ręczny nie jest nadpisywany przez przenumerowanie', () => {
    let p = base()
    const els = [0, 1, 2].map((i) => createSymbol('el.gn.1', PK, { x: 300 - i * 100, y: 10 }))
    p = run(p, (d) => addElements(d, els))
    p = run(p, (d) => setNumber(d, els[0]!.id, 'G1'))
    p = run(p, (d) => applyRenumber(d))
    // ręczny G1 zostaje, pozostałe od lewej: G2 (x=100), G3 (x=200)
    expect((p.elements[els[0]!.id] as SymbolElement).number).toBe('G1')
    expect((p.elements[els[2]!.id] as SymbolElement).number).toBe('G2')
    expect((p.elements[els[1]!.id] as SymbolElement).number).toBe('G3')
  })

  it('kopia dostaje nowe id i nowy numer, zachowuje powiązania wewnątrz kopii', () => {
    let p = base()
    const a = createSymbol('el.gn.1', PK, { x: 0, y: 0 })
    const line: LineElement = { id: 'l1', type: 'line', kind: 'connection', page: PK, layerId: 'L-trasy', points: [{ x: 0, y: 0 }, { x: 10, y: 0 }], style: { color: '#000', width: 0.5, dash: 'solid' }, fromElementId: a.id }
    p = run(p, (d) => addElements(d, [a, line]))
    const copies = cloneElements([p.elements[a.id]!, p.elements.l1!], 20, 0)
    p = run(p, (d) => addElements(d, copies))
    const [ca, cl] = copies as [SymbolElement, LineElement]
    expect(ca.id).not.toBe(a.id)
    expect(cl.fromElementId).toBe(ca.id)
    expect((p.elements[ca.id] as SymbolElement).number).toBe('G2')
  })
})
