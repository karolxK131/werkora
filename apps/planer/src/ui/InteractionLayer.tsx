import { useEffect, useRef } from 'react'
import { viewToPage } from '../geometry/view'
import { currentPageData, currentView, getEditorStore, useEditor } from '../store/editor'
import { setCursor } from './cursor'
import { getTool, type ToolEvent } from '../tools/registry'
import { SYMBOL_DRAG_TYPE } from './LibraryPanel'
import { placeSymbolAt, placement } from '../tools/place'
import { grabsAt, hitTest } from '../tools/select'
import { pointerKind, setPointerKind } from '../tools/pointer'
import { useContextMenu } from './ContextMenu'

/**
 * Warstwa zdarzeń wskaźnika nad obszarem roboczym (przestrzeń ekranu).
 * Przelicza pozycję na współrzędne strony i przekazuje zdarzenia do aktywnego narzędzia.
 * Przesuwanie widoku: środkowy przycisk, spacja + lewy przycisk lub narzędzie „Rączka”.
 * Dotyk: dwa palce – przesuwanie i powiększanie (szczypanie); jeden palec na pustym miejscu w trybie
 * zaznaczania – przesuwanie; przytrzymanie – menu kontekstowe; podwójne stuknięcie – jak dwuklik.
 */
export function InteractionLayer({ children }: { children?: React.ReactNode }) {
  const ref = useRef<HTMLDivElement>(null)
  const tool = useEditor((s) => s.tool)
  const hasPage = useEditor((s) => s.currentPage !== null)
  const spaceDown = useRef(false)
  const pan = useRef<{ x: number; y: number; panX: number; panY: number; id: number } | null>(null)

  useEffect(() => {
    const kd = (e: KeyboardEvent) => {
      if (e.code === 'Space' && !isTyping(e)) {
        spaceDown.current = true
        ref.current?.classList.add('panning-ready')
        e.preventDefault()
      }
    }
    const ku = (e: KeyboardEvent) => {
      if (e.code === 'Space') {
        spaceDown.current = false
        ref.current?.classList.remove('panning-ready')
      }
    }
    window.addEventListener('keydown', kd)
    window.addEventListener('keyup', ku)
    return () => {
      window.removeEventListener('keydown', kd)
      window.removeEventListener('keyup', ku)
    }
  }, [])

  const toEvent = (e: React.PointerEvent): ToolEvent | null => {
    const st = getEditorStore().getState()
    const page = currentPageData(st)
    if (!page || !ref.current) return null
    const r = ref.current.getBoundingClientRect()
    const screen = { x: e.clientX - r.left, y: e.clientY - r.top }
    const view = currentView(st)
    return { screen, page: viewToPage(view, page, screen), view, pageSize: page, shift: e.shiftKey, ctrl: e.ctrlKey || e.metaKey, alt: e.altKey, button: e.button, target: e.target as Element, pointerId: e.pointerId }
  }

  // --- dotyk i pióro ---
  const g = useRef<Gestures>(newGestures())

  const startPan = (e: React.PointerEvent) => {
    const v = currentView(getEditorStore().getState())
    pan.current = { x: e.clientX, y: e.clientY, panX: v.panX, panY: v.panY, id: e.pointerId }
    ref.current?.classList.add('panning')
  }
  const endPan = () => {
    pan.current = null
    ref.current?.classList.remove('panning')
  }
  const clearLongPress = () => {
    if (g.current.longPress) clearTimeout(g.current.longPress)
    g.current.longPress = null
  }
  const flushPending = () => {
    const p = g.current.pending
    if (!p) return
    clearTimeout(p.timer)
    g.current.pending = null
    g.current.active = p.te.pointerId
    getTool(getEditorStore().getState().tool).down?.(p.te)
  }
  const abortActive = () => {
    const gs = g.current
    if (gs.pending) clearTimeout(gs.pending.timer)
    gs.pending = null
    clearLongPress()
    const st = getEditorStore().getState()
    // przerwane przeciąganie w narzędziu zaznaczania cofamy; w narzędziach rysowania zostawiamy już wstawione punkty
    if (gs.active !== null && st.tool === 'select') getTool('select').cancel?.()
    gs.active = null
    if (pan.current) endPan()
  }
  const pinchState = () => {
    const pts = [...g.current.touches.values()]
    const a = pts[0]!, b = pts[1]!
    return { cx: (a.x + b.x) / 2, cy: (a.y + b.y) / 2, dist: Math.max(1, Math.hypot(a.x - b.x, a.y - b.y)) }
  }

  const onPointerDown = (e: React.PointerEvent) => {
    if (!hasPage) return
    setPointerKind(e.pointerType)
    const st = getEditorStore().getState()
    const gs = g.current
    if (e.pointerType === 'touch') {
      gs.touches.set(e.pointerId, { x: e.clientX, y: e.clientY })
      ref.current?.setPointerCapture(e.pointerId)
      e.preventDefault()
      if (gs.touches.size >= 2) {
        // drugi palec: szczypanie (powiększenie) i przesuwanie dwoma palcami
        abortActive()
        gs.pinch = pinchState()
        return
      }
      if (gs.pinch) return
      const te = toEvent(e)
      if (!te) return
      gs.down = { x: e.clientX, y: e.clientY, t: performance.now() }
      if (st.tool === 'select') {
        gs.longPress = setTimeout(() => openContextMenuAt(e.clientX, e.clientY, te), LONG_PRESS_MS)
        if (!grabsAt(te)) {
          startPan(e)
          return
        }
      }
      if (st.tool === 'pan') {
        startPan(e)
        return
      }
      // krótkie opóźnienie: jeśli zaraz dojdzie drugi palec, to gest, a nie kliknięcie narzędziem
      gs.pending = { te, timer: setTimeout(flushPending, TOUCH_DEFER_MS) }
      return
    }
    if (e.button === 1 || (e.button === 0 && (spaceDown.current || st.tool === 'pan'))) {
      startPan(e)
      ref.current?.setPointerCapture(e.pointerId)
      e.preventDefault()
      return
    }
    const te = toEvent(e)
    if (!te) return
    ref.current?.setPointerCapture(e.pointerId)
    gs.down = { x: e.clientX, y: e.clientY, t: performance.now() }
    gs.active = e.pointerId
    getTool(st.tool).down?.(te)
  }

  const openContextMenuAt = (x: number, y: number, te: ToolEvent) => {
    const gs = g.current
    gs.longPress = null
    abortActive()
    gs.consumed = true
    const st = getEditorStore().getState()
    const hit = hitTest(te.page, te.view.zoom)
    if (hit && !st.selection.includes(hit)) st.select([hit])
    navigator.vibrate?.(15)
    useContextMenu.getState().open(x, y)
  }

  const onPointerMove = (e: React.PointerEvent) => {
    const gs = g.current
    if (e.pointerType === 'touch') {
      if (!gs.touches.has(e.pointerId)) return
      gs.touches.set(e.pointerId, { x: e.clientX, y: e.clientY })
      if (gs.pinch) {
        if (gs.touches.size < 2 || !ref.current) return
        const next = pinchState()
        const st = getEditorStore().getState()
        const v = currentView(st)
        st.setView({ ...v, panX: v.panX + next.cx - gs.pinch.cx, panY: v.panY + next.cy - gs.pinch.cy })
        const r = ref.current.getBoundingClientRect()
        st.zoomBy(next.dist / gs.pinch.dist, { x: next.cx - r.left, y: next.cy - r.top })
        gs.pinch = next
        return
      }
      if (gs.consumed) return
      const moved = gs.down ? Math.hypot(e.clientX - gs.down.x, e.clientY - gs.down.y) : 0
      if (moved > TAP_SLOP_PX) clearLongPress()
      if (gs.pending) {
        if (moved <= TAP_SLOP_PX) return
        flushPending()
      }
    }
    if (pan.current) {
      if (pan.current.id !== e.pointerId) return
      const st = getEditorStore().getState()
      const v = currentView(st)
      st.setView({ ...v, panX: pan.current.panX + e.clientX - pan.current.x, panY: pan.current.panY + e.clientY - pan.current.y })
      return
    }
    if (e.pointerType === 'touch' && gs.active !== e.pointerId) return
    const te = toEvent(e)
    if (!te) return
    setCursor(te.page)
    getTool(getEditorStore().getState().tool).move?.(te)
  }

  const onPointerUp = (e: React.PointerEvent) => {
    const gs = g.current
    const touch = e.pointerType === 'touch'
    if (touch) {
      if (!gs.touches.delete(e.pointerId)) return
      if (gs.pinch || gs.consumed) {
        // gest trwa, dopóki wszystkie palce nie zostaną podniesione
        if (gs.touches.size === 0) {
          gs.pinch = null
          gs.consumed = false
        } else if (gs.touches.size === 1) gs.pinch = null
        if (gs.touches.size > 0) gs.consumed = true
        return
      }
      clearLongPress()
      flushPending()
    }
    const tap = isTap(gs.down, e)
    if (pan.current) {
      const wasPan = pan.current.id === e.pointerId
      endPan()
      // stuknięcie w puste miejsce (bez przesunięcia) czyści zaznaczenie, jak kliknięcie myszą
      if (wasPan && touch && tap) {
        const st = getEditorStore().getState()
        if (st.tool === 'select' && st.selection.length) st.select([])
      }
      return
    }
    if (touch && gs.active !== e.pointerId) return
    gs.active = null
    const te = toEvent(e)
    if (!te) return
    const tool = getTool(getEditorStore().getState().tool)
    tool.up?.(te)
    // podwójne stuknięcie palcem lub piórem działa jak dwuklik (np. kończy trasę)
    if (e.pointerType !== 'mouse' && tap) {
      const now = performance.now()
      const last = gs.lastTap
      if (last && now - last.t < DOUBLE_TAP_MS && Math.hypot(e.clientX - last.x, e.clientY - last.y) < DOUBLE_TAP_PX) {
        gs.lastTap = null
        tool.dblclick?.(te)
      } else gs.lastTap = { t: now, x: e.clientX, y: e.clientY }
    }
  }

  const onPointerCancel = (e: React.PointerEvent) => {
    const gs = g.current
    if (e.pointerType === 'touch') {
      gs.touches.delete(e.pointerId)
      if (gs.touches.size < 2) gs.pinch = null
      if (gs.touches.size === 0) gs.consumed = false
    }
    abortActive()
    getTool(getEditorStore().getState().tool).cancel?.()
  }

  return (
    <div
      ref={ref}
      className={`interaction-layer tool-${tool}`}
      data-testid="interaction-layer"
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={onPointerUp}
      onPointerCancel={onPointerCancel}
      onPointerLeave={() => setCursor(null)}
      onDoubleClick={(e) => {
        // dotyk i pióro mają własne wykrywanie podwójnego stuknięcia
        if (pointerKind() !== 'mouse') return
        const te = toEvent(e as unknown as React.PointerEvent)
        if (te) getTool(getEditorStore().getState().tool).dblclick?.(te)
      }}
      onContextMenu={(e) => {
        e.preventDefault()
        // długie przytrzymanie palcem obsługujemy sami (openContextMenuAt)
        if (pointerKind() === 'touch') return
        const st = getEditorStore().getState()
        if (!hasPage || st.tool !== 'select') return
        const te = toEvent(e as unknown as React.PointerEvent)
        if (te) {
          const hit = hitTest(te.page, te.view.zoom)
          if (hit && !st.selection.includes(hit)) st.select([hit])
        }
        useContextMenu.getState().open(e.clientX, e.clientY)
      }}
      onDragOver={(e) => {
        if (e.dataTransfer.types.includes(SYMBOL_DRAG_TYPE)) {
          e.preventDefault()
          e.stopPropagation()
          e.dataTransfer.dropEffect = 'copy'
        }
      }}
      onDrop={(e) => {
        const symbolId = e.dataTransfer.getData(SYMBOL_DRAG_TYPE)
        if (!symbolId) return
        e.preventDefault()
        e.stopPropagation()
        const te = toEvent(e as unknown as React.PointerEvent)
        if (!te) return
        // to samo przyciąganie co przy kliknięciu: symbole ścienne do ściany (z obrotem), pozostałe do punktów/siatki; Alt wyłącza
        const pl = placement({ ...te, alt: e.altKey }, symbolId)
        const id = placeSymbolAt(symbolId, pl.x, pl.y, pl.rotation)
        if (id) {
          getEditorStore().getState().select([id])
          if (pl.wall) getEditorStore().getState().setStatus(`Przyklejono do ściany (obrót ${pl.rotation}°). Alt – wstawienie bez przyklejania.`)
        }
      }}
    >
      {children}
    </div>
  )
}

export function isTyping(e: KeyboardEvent): boolean {
  const t = e.target as HTMLElement | null
  return !!t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.tagName === 'SELECT' || t.isContentEditable)
}

const TOUCH_DEFER_MS = 90
const LONG_PRESS_MS = 550
const TAP_SLOP_PX = 10
const TAP_MAX_MS = 400
const DOUBLE_TAP_MS = 350
const DOUBLE_TAP_PX = 30

interface Gestures {
  touches: Map<number, { x: number; y: number }>
  pinch: { cx: number; cy: number; dist: number } | null
  pending: { te: ToolEvent; timer: ReturnType<typeof setTimeout> } | null
  active: number | null
  longPress: ReturnType<typeof setTimeout> | null
  /** palce, których gest został już obsłużony (szczypanie, menu) – ignorowane do podniesienia */
  consumed: boolean
  down: { x: number; y: number; t: number } | null
  lastTap: { t: number; x: number; y: number } | null
}

function newGestures(): Gestures {
  return { touches: new Map(), pinch: null, pending: null, active: null, longPress: null, consumed: false, down: null, lastTap: null }
}

function isTap(down: Gestures['down'], e: React.PointerEvent): boolean {
  return !!down && performance.now() - down.t < TAP_MAX_MS && Math.hypot(e.clientX - down.x, e.clientY - down.y) <= TAP_SLOP_PX
}
