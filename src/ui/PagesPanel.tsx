import { useEffect, useRef } from 'react'
import { getEditorStore, useEditor } from '../store/editor'
import type { PageData } from '../model/types'

const THUMB_WIDTH = 150

function Thumb({ page, active, label }: { page: PageData; active: boolean; label: string }) {
  const ref = useRef<HTMLCanvasElement>(null)
  const source = useEditor((s) => s.sources[page.sourceId])
  useEffect(() => {
    if (!ref.current || !source) return
    const el = ref.current
    let job: { cancel(): void } | null = null
    const io = new IntersectionObserver((entries) => {
      if (entries.some((e) => e.isIntersecting) && !job) {
        job = source.pdf.render(page.index, el, (THUMB_WIDTH / page.width) * (window.devicePixelRatio || 1))
        io.disconnect()
      }
    })
    io.observe(el)
    return () => {
      io.disconnect()
      job?.cancel()
    }
  }, [source, page])
  return (
    <button className={`thumb ${active ? 'active' : ''}`} onClick={() => getEditorStore().getState().goToPage(page.key)} data-testid={`thumb-${page.key}`} title={label}>
      <canvas ref={ref} style={{ width: THUMB_WIDTH, height: (THUMB_WIDTH * page.height) / page.width }} />
      <span>{label}</span>
    </button>
  )
}

export function PagesPanel() {
  const order = useEditor((s) => s.project.pageOrder)
  const pages = useEditor((s) => s.project.pages)
  const sources = useEditor((s) => s.project.sources)
  const current = useEditor((s) => s.currentPage)
  if (order.length === 0) return <p className="muted pad">Brak stron. Zaimportuj PDF.</p>
  return (
    <div className="pages-panel">
      {order.map((key, i) => {
        const p = pages[key]!
        const src = sources.find((s) => s.id === p.sourceId)
        const label = p.label ?? `${i + 1}. ${src?.fileName ?? ''} – str. ${p.index + 1}`
        return <Thumb key={key} page={p} active={key === current} label={label} />
      })}
    </div>
  )
}
