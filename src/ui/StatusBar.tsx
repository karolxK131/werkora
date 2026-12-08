import { currentView, useEditor } from '../store/editor'
import { useCursor } from './cursor'
import { Icon } from './icons'
import { TOOL_INFO } from './toolInfo'

export function StatusBar() {
  const status = useEditor((s) => s.status)
  const view = useEditor(currentView)
  const cursor = useCursor()
  const dirty = useEditor((s) => s.dirty)
  const name = useEditor((s) => s.project.name)
  const tool = useEditor((s) => s.tool)
  const hasPage = useEditor((s) => s.currentPage !== null)
  const info = TOOL_INFO[tool]
  return (
    <div className="statusbar">
      <span className="sb-item sb-name" title={dirty ? 'Niezapisane zmiany' : 'Zapisano'}>
        {name}
        {dirty ? <span className="dirty-dot" aria-label="niezapisane zmiany"> •</span> : null}
      </span>
      {hasPage ? (
        <span className="sb-item sb-tool" data-testid="status-tool" title={info.hint}>
          <Icon name={info.icon} size={14} />
          {info.name}
          <span className="sb-hint">{info.hint}</span>
        </span>
      ) : null}
      <span className="sb-item sb-status" data-testid="status">{status}</span>
      <span className="sb-item sb-num" data-testid="cursor-pos">{cursor ? `X ${cursor.x.toFixed(1)}  Y ${cursor.y.toFixed(1)} pt` : ''}</span>
      <span className="sb-item sb-num">Zoom {Math.round(view.zoom * 100)}% · obrót {view.rotation}°</span>
    </div>
  )
}
