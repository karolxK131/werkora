import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { App } from './ui/App'
import { createEditorStore, setEditorStore } from './store/editor'
import { openPdf } from './pdf/pdfjs'
import './ui/app.css'

const store = createEditorStore(openPdf)
setEditorStore(store)
// dostęp dla testów e2e i diagnostyki
;(window as unknown as { __planer: typeof store }).__planer = store

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
