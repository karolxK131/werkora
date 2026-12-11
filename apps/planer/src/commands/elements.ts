import type { Draft } from 'immer'
import { apply, compose, rotate as rotM, translate, type Point } from '../geometry/matrix'
import { getSymbol, symbolPort } from '../symbols/library'
import { symbolMatrix } from '../geometry/symbolGeom'
export { symbolMatrix } from '../geometry/symbolGeom'
import { newId } from '../model/factory'
import { isPointElement, type Element, type Id, type LineElement, type PageKey, type Project, type SymbolElement } from '../model/types'
import { nextNumber, renumber } from '../numbering/numbering'
import { pruneRooms, reassignAfterChange, reassignRooms } from './rooms'

type D = Draft<Project>

export function defaultLayerFor(el: Pick<Element, 'type'> & { kind?: string }): Id {
  if (el.type === 'symbol') return 'L-elektryka'
  if (el.type === 'line') return el.kind === 'auxiliary' ? 'L-pomocnicze' : 'L-trasy'
  return 'L-opisy'
}

export function createSymbol(symbolId: string, page: PageKey, at: Point, rotation = 0): SymbolElement {
  const def = getSymbol(symbolId)
  if (!def) throw new Error(`Nieznany symbol ${symbolId}`)
  return {
    id: newId('s'),
    type: 'symbol',
    symbolId,
    page,
    layerId: 'L-elektryka',
    x: at.x,
    y: at.y,
    rotation: normAngle(rotation),
    scale: 1,
    numberManual: false,
    props: { mountingHeightCm: def.defaults.mountingHeightCm, modules: def.defaults.modules, supply: def.defaults.supply, custom: {} },
  }
}

export function normAngle(a: number): number {
  const r = ((a % 360) + 360) % 360
  return Math.abs(r - 360) < 1e-9 ? 0 : +r.toFixed(6)
}

/** Dodaje elementy; symbolom bez numeru nadaje numer automatyczny (jeśli włączony). */
export function addElements(d: D, els: Element[]) {
  for (const el of els) {
    if (d.elements[el.id]) throw new Error(`Element ${el.id} już istnieje`)
    d.elements[el.id] = el as Draft<Element>
    d.order.push(el.id)
    if (el.type === 'symbol' && !el.number && d.numbering.auto) {
      const n = nextNumber(d as Project, el)
      if (n) (d.elements[el.id] as SymbolElement).number = n
    }
  }
  reassignAfterChange(d, els.map((e) => d.elements[e.id] as Element))
}

export function deleteElements(d: D, ids: Id[]) {
  const set = new Set(ids)
  const roomPages = new Set<PageKey>()
  const roomIds: Id[] = []
  for (const id of ids) {
    const el = d.elements[id]
    if (el?.type === 'room') {
      roomPages.add(el.page)
      roomIds.push(el.roomId)
    }
  }
  for (const id of ids) delete d.elements[id]
  d.order = d.order.filter((id) => !set.has(id))
  // połączenia tracą powiązanie z usuniętymi punktami, ale zachowują geometrię
  for (const el of Object.values(d.elements)) {
    if (el.type !== 'line') continue
    if (el.fromElementId && set.has(el.fromElementId)) delete el.fromElementId
    if (el.toElementId && set.has(el.toElementId)) delete el.toElementId
  }
  if (roomPages.size) {
    reassignRooms(d, { pages: roomPages, alsoManaged: roomIds })
    pruneRooms(d, roomIds)
  }
}

const touched = (d: D, ids: Id[]) => reassignAfterChange(d, ids.map((id) => d.elements[id] as Element | undefined))

/** Punkt przyłączenia symbolu w przestrzeni strony. */
export function symbolPortPoint(el: SymbolElement): Point {
  const def = getSymbol(el.symbolId)
  const [px, py] = def ? symbolPort(def) : [0, 0]
  return apply(symbolMatrix(el), { x: px, y: py })
}


/** Aktualizuje końce połączeń przyklejonych do podanych symboli. */
export function syncConnections(d: D, symbolIds: Iterable<Id>) {
  const ids = new Set(symbolIds)
  if (!ids.size) return
  for (const el of Object.values(d.elements)) {
    if (el.type !== 'line') continue
    if (el.fromElementId && ids.has(el.fromElementId)) {
      const s = d.elements[el.fromElementId]
      if (s?.type === 'symbol') el.points[0] = symbolPortPoint(s as SymbolElement)
    }
    if (el.toElementId && ids.has(el.toElementId)) {
      const s = d.elements[el.toElementId]
      if (s?.type === 'symbol') el.points[el.points.length - 1] = symbolPortPoint(s as SymbolElement)
    }
  }
}

export function moveElements(d: D, ids: Id[], dx: number, dy: number) {
  if (dx === 0 && dy === 0) return
  const moved = new Set(ids)
  for (const id of ids) {
    const el = d.elements[id]
    if (!el || el.locked) continue
    if ('x' in el) {
      el.x += dx
      el.y += dy
    } else {
      const line = el as Draft<LineElement>
      line.points = line.points.map((p, i) => {
        // koniec przyklejony do symbolu, który się nie przesuwa – zostaje
        const last = i === line.points.length - 1
        if (el.type === 'line' && ((i === 0 && line.fromElementId && !moved.has(line.fromElementId)) || (last && line.toElementId && !moved.has(line.toElementId)))) return p
        return { x: p.x + dx, y: p.y + dy }
      })
    }
  }
  syncConnections(d, ids)
  touched(d, ids)
}

export function elementCenter(el: Element): Point {
  if (isPointElement(el)) return { x: el.x, y: el.y }
  const xs = el.points.map((p) => p.x)
  const ys = el.points.map((p) => p.y)
  return { x: (Math.min(...xs) + Math.max(...xs)) / 2, y: (Math.min(...ys) + Math.max(...ys)) / 2 }
}

/** Obraca elementy o `delta` stopni. Jeden element – wokół własnego punktu, wiele – wokół wspólnego środka. */
export function rotateElements(d: D, ids: Id[], delta: number, pivot?: Point) {
  const els = ids.map((id) => d.elements[id]).filter((e): e is Draft<Element> => !!e && !e.locked)
  if (!els.length || delta === 0) return
  let c = pivot
  if (!c) {
    if (els.length === 1) c = elementCenter(els[0] as Element)
    else {
      const centers = els.map((e) => elementCenter(e as Element))
      const xs = centers.map((p) => p.x)
      const ys = centers.map((p) => p.y)
      c = { x: (Math.min(...xs) + Math.max(...xs)) / 2, y: (Math.min(...ys) + Math.max(...ys)) / 2 }
    }
  }
  const m = compose(translate(c.x, c.y), rotM(delta), translate(-c.x, -c.y))
  for (const el of els) {
    if ('x' in el) {
      const p = apply(m, { x: el.x, y: el.y })
      el.x = p.x
      el.y = p.y
      el.rotation = normAngle(el.rotation + delta)
    } else {
      el.points = el.points.map((p) => apply(m, p))
    }
  }
  syncConnections(d, ids)
  touched(d, ids)
}

export function setRotation(d: D, ids: Id[], angle: number) {
  for (const id of ids) {
    const el = d.elements[id]
    if (el && (el.type === 'symbol' || el.type === 'text') && !el.locked) el.rotation = normAngle(angle)
  }
  syncConnections(d, ids)
  touched(d, ids)
}

export function setScale(d: D, ids: Id[], scale: number) {
  const s = Math.min(10, Math.max(0.1, scale))
  for (const id of ids) {
    const el = d.elements[id]
    if (el?.type === 'symbol' && !el.locked) el.scale = s
  }
  syncConnections(d, ids)
  touched(d, ids)
}

export function setPosition(d: D, id: Id, p: Point) {
  const el = d.elements[id]
  if (!el || el.locked) return
  if ('x' in el) moveElements(d, [id], p.x - el.x, p.y - el.y)
}

/** Kopie elementów z nowymi id, przesunięte o (dx, dy), opcjonalnie na inną stronę. Powiązania wewnątrz kopii są zachowane. */
export function cloneElements(els: Element[], dx: number, dy: number, page?: PageKey): Element[] {
  const map = new Map(els.map((e) => [e.id, newId(e.type[0])]))
  return els.map((src) => {
    const e = structuredClone(src) as Element
    e.id = map.get(src.id)!
    if (page) e.page = page
    if (isPointElement(e)) {
      e.x += dx
      e.y += dy
      if (e.type === 'symbol') {
        e.number = undefined
        e.numberManual = false
      }
    } else {
      e.points = e.points.map((p) => ({ x: p.x + dx, y: p.y + dy }))
      if (e.type === 'line') {
        e.fromElementId = e.fromElementId ? map.get(e.fromElementId) : undefined
        e.toElementId = e.toElementId ? map.get(e.toElementId) : undefined
        if (!e.fromElementId) delete e.fromElementId
        if (!e.toElementId) delete e.toElementId
      }
    }
    return e
  })
}

export function updateSymbolProps(d: D, ids: Id[], patch: Partial<SymbolElement['props']>) {
  for (const id of ids) {
    const el = d.elements[id]
    if (el?.type !== 'symbol') continue
    const props = el.props as Record<string, unknown>
    for (const [k, v] of Object.entries(patch)) {
      if (JSON.stringify(props[k]) === JSON.stringify(v)) continue
      if (v === undefined) delete props[k]
      else props[k] = v
    }
  }
}

export function setNumber(d: D, id: Id, value: string) {
  const el = d.elements[id]
  if (el?.type !== 'symbol') return
  const v = value.trim()
  if (v) {
    el.number = v
    el.numberManual = true
  } else {
    el.numberManual = false
    el.number = nextNumber(d as Project, { ...(el as SymbolElement), number: undefined })
  }
}

export function applyRenumber(d: D) {
  const res = renumber(d as Project)
  for (const [id, n] of Object.entries(res)) (d.elements[id] as SymbolElement).number = n
}

export function updateElement<T extends Element>(d: D, id: Id, patch: Partial<T>) {
  const el = d.elements[id] as Record<string, unknown> | undefined
  if (!el) return
  // przypisujemy tylko faktycznie zmienione pola, żeby nie tworzyć pustych pozycji historii
  for (const [k, v] of Object.entries(patch)) {
    if (JSON.stringify(el[k]) === JSON.stringify(v)) continue
    if (v === undefined) delete el[k]
    else el[k] = v
  }
  if (el.type === 'room' && 'points' in patch) touched(d, [id])
}

/**
 * Przesuwa wierzchołek linii, pomiaru lub obrysu pomieszczenia.
 * Koniec trasy / połączenia upuszczony na port symbolu zostaje do niego przyklejony; przeniesiony gdzie indziej – odklejony.
 */
export function moveVertex(d: D, id: Id, index: number, p: Point, symbolId?: Id) {
  const el = d.elements[id]
  if (!el || el.locked || !(el.type === 'line' || el.type === 'measure' || el.type === 'room')) return
  if (index < 0 || index >= el.points.length) return
  const cur = el.points[index]!
  if (cur.x === p.x && cur.y === p.y && el.type !== 'line') return
  el.points[index] = { x: p.x, y: p.y }
  if (el.type === 'line' && el.kind !== 'auxiliary') {
    const key = index === 0 ? 'fromElementId' : index === el.points.length - 1 ? 'toElementId' : null
    if (key) {
      if (symbolId && d.elements[symbolId]?.type === 'symbol') {
        if (el[key] !== symbolId) el[key] = symbolId
      } else if (el[key]) delete el[key]
    }
  }
  if (el.type === 'room') touched(d, [id])
}
