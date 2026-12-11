import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { App } from './ui/App'
import { createEditorStore, setEditorStore } from './store/editor'
import { openPdf } from './pdf/pdfjs'
import './ui/app.css'
import { pageToView } from './geometry/view'
import { currentPageData, currentView } from './store/editor'
import { startPwa } from './pwa/pwa'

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

startPwa()

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
