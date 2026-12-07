import { currentView, getEditorStore, useEditor } from '../store/editor'
import { FileMenu } from './FileMenu'
import { useHelp } from './ShortcutsHelp'

const ZOOM_PRESETS = [0.1, 0.25, 0.5, 1, 2, 4, 8, 16, 32]

export function Toolbar({ onOpen, extra }: { onOpen: () => void; extra?: React.ReactNode }) {
  const st = getEditorStore().getState
  const hasPage = useEditor((s) => s.currentPage !== null)
  const view = useEditor(currentView)
  const pageIdx = useEditor((s) => (s.currentPage ? s.project.pageOrder.indexOf(s.currentPage) : -1))
  const pageCount = useEditor((s) => s.project.pageOrder.length)
  const canUndo = useEditor((s) => s.history.past.length > 0)
  const canRedo = useEditor((s) => s.history.future.length > 0)
  return (
    <div className="toolbar" role="toolbar">
      <FileMenu onOpen={onOpen} />
      <div className="tb-group">
        <button disabled={!canUndo} onClick={() => st().undo()} title="Cofnij (Ctrl+Z)" data-testid="btn-undo">↶</button>
        <button disabled={!canRedo} onClick={() => st().redo()} title="Ponów (Ctrl+Y)" data-testid="btn-redo">↷</button>
      </div>
      {extra}
      <div className="tb-group">
        <button disabled={!hasPage} onClick={() => st().zoomBy(1 / 1.25)} title="Pomniejsz (-)" data-testid="btn-zoom-out">−</button>
        <select
          disabled={!hasPage}
          value=""
          onChange={(e) => e.target.value && st().setZoom(Number(e.target.value))}
          data-testid="zoom-select"
          title="Powiększenie"
        >
          <option value="">{Math.round(view.zoom * 100)}%</option>
          {ZOOM_PRESETS.map((z) => (
            <option key={z} value={z}>{z * 100}%</option>
          ))}
        </select>
        <button disabled={!hasPage} onClick={() => st().zoomBy(1.25)} title="Powiększ (+)" data-testid="btn-zoom-in">+</button>
        <button disabled={!hasPage} onClick={() => st().fit('page')} title="Dopasuj stronę (Ctrl+0)" data-testid="btn-fit">Dopasuj</button>
        <button disabled={!hasPage} onClick={() => st().fit('width')} title="Dopasuj szerokość" data-testid="btn-fit-width">Szerokość</button>
        <button disabled={!hasPage} onClick={() => st().rotateView(-90)} title="Obróć widok w lewo (Shift+L)" data-testid="btn-rot-left">⟲</button>
        <button disabled={!hasPage} onClick={() => st().rotateView(90)} title="Obróć widok w prawo (Shift+R)" data-testid="btn-rot-right">⟳</button>
      </div>
      <div className="tb-group">
        <button disabled={pageIdx <= 0} onClick={() => st().goToPageOffset(-1)} title="Poprzednia strona (PageUp)" data-testid="btn-prev-page">◀</button>
        <span className="tb-label" data-testid="page-indicator">{pageCount ? `${pageIdx + 1} / ${pageCount}` : '– / –'}</span>
        <button disabled={pageIdx < 0 || pageIdx >= pageCount - 1} onClick={() => st().goToPageOffset(1)} title="Następna strona (PageDown)" data-testid="btn-next-page">▶</button>
      </div>
      <div className="tb-group">
        <button onClick={() => useHelp.getState().set(true)} title="Skróty klawiaturowe (F1)" data-testid="btn-help">?</button>
      </div>
    </div>
  )
}
