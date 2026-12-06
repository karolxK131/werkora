import { useEffect, useState } from 'react'
import { Workspace } from './Workspace'
import { Toolbar } from './Toolbar'
import { StatusBar } from './StatusBar'
import { PagesPanel } from './PagesPanel'
import { InteractionLayer } from './InteractionLayer'
import { openFiles, pickFiles } from './files'
import { handleKeyDown } from './shortcuts'

export function App() {
  const [dragOver, setDragOver] = useState(false)
  const open = async () => openFiles(await pickFiles())

  useEffect(() => {
    const kd = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.code === 'KeyO') {
        e.preventDefault()
        void open()
        return
      }
      handleKeyDown(e)
    }
    window.addEventListener('keydown', kd)
    return () => window.removeEventListener('keydown', kd)
  }, [])

  return (
    <div
      className={`app ${dragOver ? 'drag-over' : ''}`}
      onDragOver={(e) => {
        e.preventDefault()
        setDragOver(true)
      }}
      onDragLeave={() => setDragOver(false)}
      onDrop={(e) => {
        e.preventDefault()
        setDragOver(false)
        void openFiles(Array.from(e.dataTransfer.files))
      }}
    >
      <header className="app-header">
        <span className="brand">Planer Instalacji</span>
        <Toolbar onOpen={open} />
      </header>
      <aside className="panel panel-left">
        <div className="panel-title">Strony</div>
        <PagesPanel />
      </aside>
      <main className="center">
        <Workspace overlay={<InteractionLayer />} />
      </main>
      <aside className="panel panel-right">
        <div className="panel-title">Właściwości</div>
        <p className="muted pad">Zaznacz element, aby edytować jego właściwości.</p>
      </aside>
      <footer>
        <StatusBar />
      </footer>
    </div>
  )
}
