import { useEffect, useRef } from 'react'
import { viewToPage } from '../geometry/view'
import { currentPageData, currentView, getEditorStore, useEditor } from '../store/editor'
import { setCursor } from './cursor'
import { getTool, type ToolEvent } from '../tools/registry'
import { SYMBOL_DRAG_TYPE } from './LibraryPanel'
import { placeSymbolAt } from '../tools/place'
import { snap } from '../tools/snapping'
import { hitTest } from '../tools/select'
import { useContextMenu } from './ContextMenu'

/**
 * Warstwa zdarzeń wskaźnika nad obszarem roboczym (przestrzeń ekranu).
 * Przelicza pozycję na współrzędne strony i przekazuje zdarzenia do aktywnego narzędzia.
 * Przesuwanie widoku: środkowy przycisk, spacja + lewy przycisk lub narzędzie „Rączka”.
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

  const onPointerDown = (e: React.PointerEvent) => {
    if (!hasPage) return
    const st = getEditorStore().getState()
    if (e.button === 1 || (e.button === 0 && (spaceDown.current || st.tool === 'pan'))) {
      const v = currentView(st)
      pan.current = { x: e.clientX, y: e.clientY, panX: v.panX, panY: v.panY, id: e.pointerId }
      ref.current?.setPointerCapture(e.pointerId)
      ref.current?.classList.add('panning')
      e.preventDefault()
      return
    }
    const te = toEvent(e)
    if (!te) return
    ref.current?.setPointerCapture(e.pointerId)
    getTool(st.tool).down?.(te)
  }

  const onPointerMove = (e: React.PointerEvent) => {
    if (pan.current) {
      const st = getEditorStore().getState()
      const v = currentView(st)
      st.setView({ ...v, panX: pan.current.panX + e.clientX - pan.current.x, panY: pan.current.panY + e.clientY - pan.current.y })
      return
    }
    const te = toEvent(e)
    if (!te) return
    setCursor(te.page)
    getTool(getEditorStore().getState().tool).move?.(te)
  }

  const onPointerUp = (e: React.PointerEvent) => {
    if (pan.current) {
      pan.current = null
      ref.current?.classList.remove('panning')
      return
    }
    const te = toEvent(e)
    if (!te) return
    getTool(getEditorStore().getState().tool).up?.(te)
  }

  return (
    <div
      ref={ref}
      className={`interaction-layer tool-${tool}`}
      data-testid="interaction-layer"
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={onPointerUp}
      onPointerCancel={() => getTool(getEditorStore().getState().tool).cancel?.()}
      onPointerLeave={() => setCursor(null)}
      onDoubleClick={(e) => {
        const te = toEvent(e as unknown as React.PointerEvent)
        if (te) getTool(getEditorStore().getState().tool).dblclick?.(te)
      }}
      onContextMenu={(e) => {
        e.preventDefault()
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
        const r = snap(te.page, te.view.zoom, getEditorStore().getState().currentPage!, e.altKey)
        const id = placeSymbolAt(symbolId, r.p.x, r.p.y)
        if (id) getEditorStore().getState().select([id])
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
