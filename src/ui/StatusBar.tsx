import { currentView, useEditor } from '../store/editor'
import { useCursor } from './cursor'

export function StatusBar() {
  const status = useEditor((s) => s.status)
  const view = useEditor(currentView)
  const cursor = useCursor()
  const dirty = useEditor((s) => s.dirty)
  const name = useEditor((s) => s.project.name)
  return (
    <div className="statusbar">
      <span className="sb-item">{name}{dirty ? ' •' : ''}</span>
      <span className="sb-item" data-testid="cursor-pos">{cursor ? `X ${cursor.x.toFixed(1)}  Y ${cursor.y.toFixed(1)} pt` : ''}</span>
      <span className="sb-item">Zoom {Math.round(view.zoom * 100)}% · obrót {view.rotation}°</span>
      <span className="sb-item sb-status" data-testid="status">{status}</span>
    </div>
  )
}
