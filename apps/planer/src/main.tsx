import { pdfWallIndex, wallCount } from './tools/walls'
import { symbolPortPoint } from './commands/elements'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { App } from './ui/App'
import { createEditorStore, setEditorStore } from './store/editor'
import { openPdf } from './pdf/pdfjs'
import './ui/app.css'
import { pageToView } from './geometry/view'
import { currentPageData, currentView } from './store/editor'
import { startPwa } from './pwa/pwa'
import { WERKORA, WerkoraGate } from './werkora/WerkoraGate'
import './werkora/werkora.css'

const store = createEditorStore(openPdf)
setEditorStore(store)
// dostęp dla testów e2e i diagnostyki
;(window as unknown as { __planer: typeof store }).__planer = store
;(window as unknown as { __planerPageToScreen: (x: number, y: number) => { x: number; y: number } }).__planerPageToScreen = (x, y) => {
  const s = store.getState()
  const page = currentPageData(s)!
  const ws = document.querySelector('[data-testid="workspace"]')!.getBoundingClientRect()
  const p = pageToView(currentView(s), page, { x, y })
  return { x: ws.left + p.x, y: ws.top + p.y }
}

;(window as unknown as { __planerWalls: typeof wallCount }).__planerWalls = wallCount
;(window as unknown as { __planerWallSegs: (k: string) => unknown }).__planerWallSegs = (k) => pdfWallIndex(k as never)?.segments ?? null
;(window as unknown as { __planerPort: (id: string) => { x: number; y: number } | null }).__planerPort = (id) => {
  const el = store.getState().project.elements[id]
  return el?.type === 'symbol' ? symbolPortPoint(el) : null
}

startPwa()
if (WERKORA) document.documentElement.classList.add('werkora')

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    {WERKORA ? (
      <WerkoraGate>
        <App />
      </WerkoraGate>
    ) : (
      <App />
    )}
  </StrictMode>,
)
