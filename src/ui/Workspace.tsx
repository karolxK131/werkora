import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { toCss } from '../geometry/matrix'
import { viewMatrix, visiblePageRect } from '../geometry/view'
import { currentPageData, currentView, getEditorStore, useEditor } from '../store/editor'
import type { RenderJob } from '../pdf/types'
import { Icon } from './icons'
import { openFiles, pickFiles } from './files'

const BASE_MAX_PIXELS = 4_000_000
const DETAIL_DEBOUNCE_MS = 120

/** Obszar roboczy: render PDF (warstwa bazowa + warstwa detalu) i nakładka edycyjna. */
export function Workspace({ children, overlay }: { children?: React.ReactNode; overlay?: React.ReactNode }) {
  const containerRef = useRef<HTMLDivElement>(null)
  const page = useEditor(currentPageData)
  const view = useEditor(currentView)
  const viewport = useEditor((s) => s.viewport)
  const source = useEditor((s) => (page ? s.sources[page.sourceId] : undefined))
  const baseRef = useRef<HTMLCanvasElement>(null)
  const detailHostRef = useRef<HTMLDivElement>(null)
  const [baseScale, setBaseScale] = useState(1)
  const [rendering, setRendering] = useState(false)

  // rozmiar obszaru roboczego
  useLayoutEffect(() => {
    const el = containerRef.current
    if (!el) return
    const ro = new ResizeObserver(() => {
      const r = el.getBoundingClientRect()
      getEditorStore().getState().setViewport({ width: Math.round(r.width), height: Math.round(r.height) })
    })
    ro.observe(el)
    return () => ro.disconnect()
  }, [])

  // warstwa bazowa – cała strona w umiarkowanej rozdzielczości
  useEffect(() => {
    if (!page || !source || !baseRef.current) return
    const scale = Math.min(3, Math.sqrt(BASE_MAX_PIXELS / (page.width * page.height)))
    setBaseScale(scale)
    setRendering(true)
    const job = source.pdf.render(page.index, baseRef.current, scale)
    job.promise.then(() => setRendering(false), (e) => {
      setRendering(false)
      getEditorStore().getState().setStatus(`Błąd renderowania: ${(e as Error).message}`)
    })
    if (detailHostRef.current) detailHostRef.current.replaceChildren()
    return () => job.cancel()
  }, [page, source])

  // warstwa detalu – tylko widoczny fragment w pełnej rozdzielczości ekranu
  const detailJob = useRef<RenderJob | null>(null)
  useEffect(() => {
    if (!page || !source) return
    const dpr = window.devicePixelRatio || 1
    const targetScale = view.zoom * dpr
    const host = detailHostRef.current
    if (targetScale <= baseScale * 1.05) {
      host?.replaceChildren()
      return
    }
    const t = setTimeout(() => {
      const rect = visiblePageRect(view, page, viewport)
      if (!rect || !host) return
      // margines, żeby drobne przesunięcia nie odsłaniały krawędzi
      const m = 64 / view.zoom
      const r = {
        x: Math.max(0, rect.x - m),
        y: Math.max(0, rect.y - m),
        width: 0,
        height: 0,
      }
      r.width = Math.min(page.width, rect.x + rect.width + m) - r.x
      r.height = Math.min(page.height, rect.y + rect.height + m) - r.y
      const canvas = document.createElement('canvas')
      canvas.className = 'pdf-detail'
      Object.assign(canvas.style, { left: `${r.x}px`, top: `${r.y}px`, width: `${r.width}px`, height: `${r.height}px` })
      detailJob.current?.cancel()
      const job = source.pdf.render(page.index, canvas, targetScale, r)
      detailJob.current = job
      job.promise.then(() => {
        if (detailJob.current === job) host.replaceChildren(canvas)
      }, () => {})
    }, DETAIL_DEBOUNCE_MS)
    return () => clearTimeout(t)
  }, [page, source, view, viewport, baseScale])

  useEffect(() => () => detailJob.current?.cancel(), [])

  const onWheel = useCallback((e: WheelEvent) => {
    e.preventDefault()
    const el = containerRef.current
    if (!el) return
    const r = el.getBoundingClientRect()
    const anchor = { x: e.clientX - r.left, y: e.clientY - r.top }
    const st = getEditorStore().getState()
    if (e.shiftKey && !e.ctrlKey) {
      const v = currentView(st)
      st.setView({ ...v, panX: v.panX - (e.deltaY || e.deltaX), panY: v.panY })
      return
    }
    const factor = Math.exp(-e.deltaY * (e.ctrlKey ? 0.01 : 0.0015))
    st.zoomBy(factor, anchor)
  }, [])

  useEffect(() => {
    const el = containerRef.current
    if (!el) return
    el.addEventListener('wheel', onWheel, { passive: false })
    return () => el.removeEventListener('wheel', onWheel)
  }, [onWheel])

  const m = page ? viewMatrix(view, page) : null
  // Podczas samego przesuwania (bez zmiany zoomu/obrotu) warstwa strony jest osobną warstwą kompozytora –
  // przeglądarka przesuwa gotowy obraz zamiast rysować nakładkę od nowa. Po 200 ms bezruchu wraca zwykłe
  // rysowanie (ostre przy każdym zoomie).
  const moving = usePanCompositing(view)

  return (
    <div ref={containerRef} className="workspace" data-testid="workspace" data-zoom={view.zoom.toFixed(4)} data-rotation={view.rotation}>
      {page && m ? (
        <div className={`page-layer${moving ? ' moving' : ''}`} data-testid="page-layer" style={{ width: page.width, height: page.height, transform: toCss(m) }}>
          <canvas ref={baseRef} className="pdf-base" data-testid="pdf-base" data-rendering={rendering ? '1' : '0'} style={{ width: page.width, height: page.height }} />
          <div ref={detailHostRef} className="pdf-detail-host" data-testid="pdf-detail" />
          {children}
        </div>
      ) : (
        <div className="workspace-empty">
          <div className="empty-card" data-testid="empty-state">
            <div className="empty-icon"><Icon name="upload" size={28} /></div>
            <h2>Zacznij od rzutu budynku</h2>
            <p>Przeciągnij tutaj PDF z rzutem, zdjęcie lub skan (JPG, PNG) albo projekt <code>.planer</code></p>
            <button className="primary big" onClick={async () => openFiles(await pickFiles())} data-testid="empty-open">Otwórz plik…</button>
            <p className="muted small">lub Ctrl+O</p>
            <ol className="empty-steps">
              <li><b>Otwórz</b> rzut w PDF albo zdjęcie</li>
              <li><b>Skalibruj</b> skalę (K) – długości będą dokładne</li>
              <li><b>Wstaw</b> symbole z biblioteki po lewej</li>
              <li><b>Eksportuj</b> gotowy PDF z zestawieniem</li>
            </ol>
          </div>
        </div>
      )}
      {overlay}
    </div>
  )
}

function usePanCompositing(view: { zoom: number; rotation: number; panX: number; panY: number }): boolean {
  const [moving, setMoving] = useState(false)
  const prev = useRef(view)
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null)
  useLayoutEffect(() => {
    const p = prev.current
    prev.current = view
    const panned = p.zoom === view.zoom && p.rotation === view.rotation && (p.panX !== view.panX || p.panY !== view.panY)
    if (!panned) {
      if (timer.current) clearTimeout(timer.current)
      setMoving(false)
      return
    }
    setMoving(true)
    if (timer.current) clearTimeout(timer.current)
    timer.current = setTimeout(() => setMoving(false), 200)
  }, [view.zoom, view.rotation, view.panX, view.panY])
  useEffect(() => () => { if (timer.current) clearTimeout(timer.current) }, [])
  return moving
}
