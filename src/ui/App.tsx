import { useEffect, useState } from 'react'
import { Workspace } from './Workspace'
import { Toolbar } from './Toolbar'
import { StatusBar } from './StatusBar'
import { PagesPanel } from './PagesPanel'
import { InteractionLayer } from './InteractionLayer'
import { openFiles, pickFiles } from './files'
import { handleKeyDown } from './shortcuts'
import './editShortcuts'
import '../tools'
import { ElementsOverlay } from './ElementsOverlay'
import { ScreenOverlay } from './ScreenOverlay'
import { LibraryPanel } from './LibraryPanel'
import { PropertiesPanel } from './PropertiesPanel'
import { LayersPanel } from './LayersPanel'
import { Tabs } from './Tabs'
import { ToolButtons } from './ToolButtons'
import { CalibrationDialog } from './CalibrationDialog'
import { ChoiceDialog } from './ChoiceDialog'
import { ContextMenu } from './ContextMenu'
import { ShortcutsHelp, useHelp } from './ShortcutsHelp'
import { AutosaveBanner } from './FileMenu'
import { ReportsPanel } from './ReportsPanel'
import { Icon } from './icons'
import { startAutosave } from '../io/projectFile'
import { getEditorStore } from '../store/editor'
import { useTransient } from '../store/transient'

export function App() {
  const [dragOver, setDragOver] = useState(false)
  const open = async () => openFiles(await pickFiles())

  useEffect(() => {
    const kd = (e: KeyboardEvent) => {
      if (e.key === 'F1' || (e.key === '?' && !(e.target as HTMLElement).closest('input,textarea'))) {
        e.preventDefault()
        useHelp.getState().set(true)
        return
      }
      if ((e.ctrlKey || e.metaKey) && e.code === 'KeyO') {
        e.preventDefault()
        void open()
        return
      }
      handleKeyDown(e)
    }
    window.addEventListener('keydown', kd)
    // wyjście z narzędzia wstawiania usuwa podgląd symbolu
    const unsub = getEditorStore().subscribe((s, prev) => {
      if (s.tool !== prev.tool && s.tool !== 'place') useTransient.getState().set({ ghost: null, snapPoint: null })
      if (s.currentPage !== prev.currentPage) useTransient.getState().set({ preview: null, marquee: null, draft: null })
    })
    const stopAutosave = startAutosave()
    // sygnał gotowości (skróty klawiaturowe aktywne) – używany przez testy e2e
    document.documentElement.dataset.ready = '1'
    return () => {
      delete document.documentElement.dataset.ready
      window.removeEventListener('keydown', kd)
      unsub()
      stopAutosave()
    }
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
        <span className="brand"><span className="brand-mark"><Icon name="bolt" size={16} /></span>Planer Instalacji</span>
        <Toolbar onOpen={open} extra={<ToolButtons />} />
      </header>
      <aside className="panel panel-left">
        <Tabs testId="left-tabs" tabs={[{ id: 'library', label: 'Biblioteka', content: <LibraryPanel /> }, { id: 'pages', label: 'Strony', content: <PagesPanel /> }]} />
      </aside>
      <main className="center">
        <AutosaveBanner />
        <CalibrationDialog />
        <ChoiceDialog />
        <ContextMenu />
        <ShortcutsHelp />
        <Workspace overlay={<InteractionLayer><ScreenOverlay /></InteractionLayer>}>
          <ElementsOverlay />
        </Workspace>
      </main>
      <aside className="panel panel-right">
        <Tabs testId="right-tabs" tabs={[{ id: 'props', label: 'Właściwości', content: <PropertiesPanel /> }, { id: 'layers', label: 'Warstwy', content: <LayersPanel /> }, { id: 'reports', label: 'Zestawienie', content: <ReportsPanel /> }]} />
      </aside>
      <footer>
        <StatusBar />
      </footer>
    </div>
  )
}
