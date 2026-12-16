import { produce } from 'immer'
import type { Point } from '../geometry/matrix'
import { MM, snapToGrid } from '../geometry/snap'
import { elementBounds, hitElement, normRect, rectContains, rectIntersects } from '../geometry/hit'
import { moveVertex, moveElements, rotateElements, setRotation, setScale, symbolPortPoint } from '../commands/elements'
import { isWallSymbol, snapToWall } from './walls'
import { snap } from './snapping'
import { getEditorStore } from '../store/editor'
import { transient } from '../store/transient'
import { isPointElement, type Id, type Project } from '../model/types'
import { editableSelection } from './actions'
import { HANDLE_HIT_PX, selectionGeometry } from './handles'
import { registerTool, type Tool, type ToolEvent } from './registry'
import { slop } from './pointer'

const HIT_PX = 5
const DRAG_THRESHOLD_PX = 3

type Mode =
  | { kind: 'idle' }
  | { kind: 'pending-move'; start: Point; screen: Point; ids: Id[]; anchor: Point }
  | { kind: 'move'; start: Point; ids: Id[]; anchor: Point; dx: number; dy: number; rot?: number }
  | { kind: 'marquee'; start: Point; screenStart: Point; add: boolean }
  | { kind: 'rotate'; pivot: Point; startAngle: number; ids: Id[]; delta: number; base: number }
  | { kind: 'scale'; pivot: Point; startDist: number; ids: Id[]; base: number; scale: number }
  | { kind: 'vertex'; id: Id; index: number; p: Point | null; symbolId?: Id; screen: Point }

let mode: Mode = { kind: 'idle' }
const st = () => getEditorStore().getState()

/** Element pod kursorem (najwyżej położony), z pominięciem ukrytych i zablokowanych warstw. */
export function hitTest(p: Point, zoom: number, filter?: (el: import('../model/types').Element) => boolean): Id | null {
  const s = st()
  const hidden = new Set(s.project.layers.filter((l) => !l.visible || l.locked).map((l) => l.id))
  const tol = (HIT_PX * slop()) / zoom
  // dwa przebiegi: najpierw symbole, opisy i legenda (mniejsze obiekty), potem linie i pomiary
  for (const pass of [0, 1]) {
    for (let i = s.project.order.length - 1; i >= 0; i--) {
      const el = s.project.elements[s.project.order[i]!]!
      if (isPointElement(el) !== (pass === 0)) continue
      if (el.page !== s.currentPage || hidden.has(el.layerId) || (filter && !filter(el))) continue
      if (hitElement(el, p, tol, s.project)) return el.id
    }
  }
  return null
}

function angleDeg(c: Point, p: Point) {
  return (Math.atan2(p.y - c.y, p.x - c.x) * 180) / Math.PI
}

const preview = (fn: (d: import('immer').Draft<Project>) => void) => transient().set({ preview: produce(st().project, fn) })

/** Czy naciśnięcie w tym miejscu chwyci uchwyt albo element (inaczej palec przesuwa widok). */
export function grabsAt(e: ToolEvent): boolean {
  const geo = selectionGeometry(st())
  const r = HANDLE_HIT_PX * slop()
  const near = (p?: Point) => !!p && Math.hypot(e.screen.x - p.x, e.screen.y - p.y) <= r
  if (near(geo.rotate) || near(geo.scale) || geo.vertices?.some(near)) return true
  return hitTest(e.page, e.view.zoom) !== null
}

export const selectTool: Tool = {
  down(e: ToolEvent) {
    if (e.button !== 0) return
    const s = st()
    // uchwyty
    const geo = selectionGeometry(s)
    if (geo.rotate && geo.pivot && Math.hypot(e.screen.x - geo.rotate.x, e.screen.y - geo.rotate.y) <= HANDLE_HIT_PX * slop()) {
      const el = s.project.elements[s.selection[0]!]
      mode = { kind: 'rotate', pivot: geo.pivot, startAngle: angleDeg(geo.pivot, e.page), ids: editableSelection(), delta: 0, base: el?.type === 'symbol' ? el.rotation : 0 }
      return
    }
    if (geo.scale && geo.pivot && Math.hypot(e.screen.x - geo.scale.x, e.screen.y - geo.scale.y) <= HANDLE_HIT_PX * slop()) {
      const el = s.project.elements[s.selection[0]!]
      mode = { kind: 'scale', pivot: geo.pivot, startDist: Math.hypot(e.page.x - geo.pivot.x, e.page.y - geo.pivot.y), ids: editableSelection(), base: el?.type === 'symbol' ? el.scale : 1, scale: 1 }
      return
    }
    const vi = geo.vertices?.findIndex((v) => Math.hypot(e.screen.x - v.x, e.screen.y - v.y) <= HANDLE_HIT_PX * slop()) ?? -1
    if (vi >= 0) {
      mode = { kind: 'vertex', id: s.selection[0]!, index: vi, p: null, screen: e.screen }
      return
    }
    const hit = hitTest(e.page, e.view.zoom)
    if (hit) {
      if (e.shift || e.ctrl) {
        s.select([hit], 'toggle')
        if (!st().selection.includes(hit)) return
      } else if (!s.selection.includes(hit)) s.select([hit])
      const ids = editableSelection()
      const el = s.project.elements[hit]!
      const anchor = isPointElement(el) ? { x: el.x, y: el.y } : el.points[0]!
      mode = { kind: 'pending-move', start: e.page, screen: e.screen, ids, anchor }
    } else {
      if (!e.shift && !e.ctrl) s.select([])
      mode = { kind: 'marquee', start: e.page, screenStart: e.screen, add: e.shift || e.ctrl }
    }
  },

  move(e: ToolEvent) {
    const s = st()
    if (mode.kind === 'pending-move') {
      if (Math.hypot(e.screen.x - mode.screen.x, e.screen.y - mode.screen.y) < DRAG_THRESHOLD_PX * slop()) return
      mode = { kind: 'move', start: mode.start, ids: mode.ids, anchor: mode.anchor, dx: 0, dy: 0 }
    }
    switch (mode.kind) {
      case 'move': {
        let dx = e.page.x - mode.start.x
        let dy = e.page.y - mode.start.y
        const sn = transient().snap
        if (sn.grid && !e.alt) {
          const t = snapToGrid({ x: mode.anchor.x + dx, y: mode.anchor.y + dy }, sn.gridMm * MM)
          dx = t.x - mode.anchor.x
          dy = t.y - mode.anchor.y
        }
        if (e.shift) {
          // ruch tylko w poziomie lub w pionie
          if (Math.abs(dx) > Math.abs(dy)) dy = 0
          else dx = 0
        }
        // pojedynczy symbol ścienny przykleja się do ściany i obraca zgodnie z nią
        let rot: number | undefined
        const one = mode.ids.length === 1 ? s.project.elements[mode.ids[0]!] : undefined
        if (one?.type === 'symbol' && isWallSymbol(one.symbolId) && !e.shift) {
          const rx = e.page.x - mode.start.x
          const ry = e.page.y - mode.start.y
          const port = symbolPortPoint(one)
          const w = snapToWall({ x: mode.anchor.x + rx, y: mode.anchor.y + ry }, e.view.zoom, s.currentPage!, e.alt, { x: port.x + rx, y: port.y + ry })
          if (w) {
            dx = w.p.x - mode.anchor.x
            dy = w.p.y - mode.anchor.y
            rot = w.rotation
          }
          transient().set({ snapWall: w ? w.seg : null })
        }
        mode.dx = dx
        mode.dy = dy
        mode.rot = rot
        const ids = mode.ids
        preview((d) => {
          moveElements(d, ids, dx, dy)
          if (rot !== undefined) setRotation(d, ids, rot)
        })
        return
      }
      case 'vertex': {
        if (!mode.p && Math.hypot(e.screen.x - mode.screen.x, e.screen.y - mode.screen.y) < DRAG_THRESHOLD_PX * slop()) return
        const r = snap(e.page, e.view.zoom, s.currentPage!, e.alt, new Set([mode.id]))
        mode.p = r.p
        mode.symbolId = r.symbolId
        transient().set({ snapPoint: r.snapped === 'point' ? r.p : null })
        const m = mode
        preview((d) => moveVertex(d, m.id, m.index, r.p, r.symbolId))
        return
      }
      case 'marquee': {
        const r = normRect(mode.start, e.page)
        transient().set({ marquee: { ...r, crossing: e.screen.x < mode.screenStart.x } })
        return
      }
      case 'rotate': {
        let delta = angleDeg(mode.pivot, e.page) - mode.startAngle
        if (!e.alt) delta = Math.round((mode.base + delta) / 15) * 15 - mode.base
        mode.delta = delta
        const { ids, pivot } = mode
        preview((d) => rotateElements(d, ids, delta, pivot))
        s.setStatus(`Obrót: ${(((mode.base + delta) % 360) + 360) % 360}°`)
        return
      }
      case 'scale': {
        const dist = Math.hypot(e.page.x - mode.pivot.x, e.page.y - mode.pivot.y)
        let k = Math.max(0.1, (dist / (mode.startDist || 1)) * mode.base)
        if (!e.alt) k = Math.round(k * 10) / 10
        mode.scale = k
        const ids = mode.ids
        preview((d) => setScale(d, ids, k))
        s.setStatus(`Skala: ${k.toFixed(2)}`)
        return
      }
    }
  },

  up(e: ToolEvent) {
    const s = st()
    const m = mode
    mode = { kind: 'idle' }
    transient().set({ preview: null, marquee: null })
    switch (m.kind) {
      case 'move':
        transient().set({ snapWall: null })
        if (m.rot !== undefined) {
          const rot = m.rot
          s.exec('Przyklej do ściany', (d) => {
            moveElements(d, m.ids, m.dx, m.dy)
            setRotation(d, m.ids, rot)
          })
        } else if (m.dx || m.dy) s.exec(`Przesuń (${m.ids.length})`, (d) => moveElements(d, m.ids, m.dx, m.dy))
        return
      case 'rotate':
        if (m.delta) s.exec('Obróć', (d) => rotateElements(d, m.ids, m.delta, m.pivot))
        return
      case 'scale':
        if (m.scale !== m.base) s.exec('Zmień rozmiar', (d) => setScale(d, m.ids, m.scale))
        return
      case 'vertex': {
        transient().set({ snapPoint: null })
        if (m.p) {
          const p = m.p
          s.exec('Zmień kształt (wierzchołek)', (d) => moveVertex(d, m.id, m.index, p, m.symbolId))
          return
        }
        // samo kliknięcie w uchwyt (bez przeciągania) działa jak zwykłe kliknięcie – np. w symbol pod końcem trasy
        const hit = hitTest(e.page, e.view.zoom)
        if (hit && hit !== m.id) s.select([hit], e.shift || e.ctrl ? 'toggle' : 'replace')
        return
      }
      case 'marquee': {
        if (Math.hypot(e.screen.x - m.screenStart.x, e.screen.y - m.screenStart.y) < DRAG_THRESHOLD_PX * slop()) return
        // od lewej do prawej: tylko elementy w całości w ramce; od prawej do lewej: przecinane (konwencja CAD)
        const r = normRect(m.start, e.page)
        const crossing = e.screen.x < m.screenStart.x
        const hidden = new Set(s.project.layers.filter((l) => !l.visible || l.locked).map((l) => l.id))
        const ids = s.project.order.filter((id) => {
          const el = s.project.elements[id]!
          if (el.page !== s.currentPage || hidden.has(el.layerId)) return false
          const b = elementBounds(el, s.project)
          return crossing ? rectIntersects(r, b) : rectContains(r, b)
        })
        s.select(ids, m.add ? 'add' : 'replace')
        return
      }
    }
  },

  cancel() {
    mode = { kind: 'idle' }
    transient().set({ preview: null, marquee: null, snapWall: null })
  },
}

registerTool('select', selectTool)
