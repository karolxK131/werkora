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
import { FavoritesBar } from './FavoritesBar'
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
import { CircuitsPanel } from './CircuitsPanel'
import { Icon } from './icons'
import { InstallButton, UpdateBanner } from './PwaBanner'
import { startAutosave } from '../io/projectFile'
import { getEditorStore } from '../store/editor'
import { useTransient } from '../store/transient'
import { pdfWallIndex } from '../tools/walls'

export function App() {
  const [dragOver, setDragOver] = useState(false)
  // na węższych ekranach (tablet) panele boczne są wysuwane nad obszar roboczy
  const [drawer, setDrawer] = useState<'left' | 'right' | null>(null)
  const toggle = (d: 'left' | 'right') => setDrawer((cur) => (cur === d ? null : d))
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
      if (s.tool !== prev.tool && s.tool !== 'place') useTransient.getState().set({ ghost: null, snapPoint: null, snapWall: null })
      // wybranie narzędzia lub symbolu w wysuniętej bibliotece chowa ją, żeby od razu wstawiać na planie
      if (s.tool !== prev.tool || s.activeSymbolId !== prev.activeSymbolId) setDrawer((d) => (d === 'left' ? null : d))
      if (s.currentPage !== prev.currentPage) useTransient.getState().set({ preview: null, marquee: null, draft: null })
      // ściany strony wykrywane w tle od chwili wybrania symbolu do wstawienia – gotowe, zanim padnie pierwsze kliknięcie
      if (s.currentPage && (s.tool === 'place' || s.tool === 'route') && (s.tool !== prev.tool || s.currentPage !== prev.currentPage || s.sources !== prev.sources)) pdfWallIndex(s.currentPage)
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
      className={`app ${dragOver ? 'drag-over' : ''}${drawer ? ` show-${drawer}` : ''}`}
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
        <button className="icon-btn drawer-btn" onClick={() => toggle('left')} aria-pressed={drawer === 'left'} title="Biblioteka i strony" aria-label="Biblioteka i strony" data-testid="btn-drawer-left"><Icon name="sidebarLeft" /></button>
        <span className="brand"><span className="brand-mark"><Icon name="bolt" size={16} /></span>Planer Instalacji</span>
        <Toolbar onOpen={open} extra={<ToolButtons />} />
        <InstallButton />
        <button className="icon-btn drawer-btn drawer-btn-right" onClick={() => toggle('right')} aria-pressed={drawer === 'right'} title="Właściwości, warstwy, zestawienie" aria-label="Właściwości, warstwy, zestawienie" data-testid="btn-drawer-right"><Icon name="sidebarRight" /></button>
      </header>
      <aside className="panel panel-left">
        <Tabs testId="left-tabs" tabs={[{ id: 'library', label: 'Biblioteka', content: <LibraryPanel /> }, { id: 'pages', label: 'Strony', content: <PagesPanel /> }]} />
      </aside>
      {drawer && <div className="drawer-scrim" onClick={() => setDrawer(null)} data-testid="drawer-scrim" />}
      <main className="center">
        <AutosaveBanner />
        <UpdateBanner />
        <CalibrationDialog />
        <ChoiceDialog />
        <ContextMenu />
        <ShortcutsHelp />
        <FavoritesBar />
        <div className="center-body">
          <Workspace overlay={<InteractionLayer><ScreenOverlay /></InteractionLayer>}>
            <ElementsOverlay />
          </Workspace>
        </div>
      </main>
      <aside className="panel panel-right">
        <Tabs testId="right-tabs" tabs={[{ id: 'props', label: 'Właściwości', content: <PropertiesPanel /> }, { id: 'circuits', label: 'Obwody', content: <CircuitsPanel /> }, { id: 'layers', label: 'Warstwy', content: <LayersPanel /> }, { id: 'reports', label: 'Zestawienie', content: <ReportsPanel /> }]} />
      </aside>
      <footer>
        <StatusBar />
      </footer>
    </div>
  )
}
