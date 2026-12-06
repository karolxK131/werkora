import { getEditorStore, useEditor } from '../store/editor'

export function LayersPanel() {
  const layers = useEditor((s) => s.project.layers)
  const counts = useEditor((s) => {
    const c: Record<string, number> = {}
    for (const el of Object.values(s.project.elements)) c[el.layerId] = (c[el.layerId] ?? 0) + 1
    return JSON.stringify(c)
  })
  const cnt = JSON.parse(counts) as Record<string, number>
  const toggle = (id: string, key: 'visible' | 'locked') =>
    getEditorStore().getState().exec(key === 'visible' ? 'Widoczność warstwy' : 'Blokada warstwy', (d) => {
      const l = d.layers.find((x) => x.id === id)
      if (l) l[key] = !l[key]
    })
  return (
    <div className="layers" data-testid="layers-panel">
      {layers.map((l) => (
        <div key={l.id} className="layer-row">
          <button className={`icon ${l.visible ? '' : 'off'}`} title={l.visible ? 'Ukryj warstwę' : 'Pokaż warstwę'} onClick={() => toggle(l.id, 'visible')} data-testid={`layer-vis-${l.id}`}>{l.visible ? '👁' : '◌'}</button>
          <button className={`icon ${l.locked ? 'on' : ''}`} title={l.locked ? 'Odblokuj warstwę' : 'Zablokuj warstwę'} onClick={() => toggle(l.id, 'locked')} data-testid={`layer-lock-${l.id}`}>{l.locked ? '🔒' : '🔓'}</button>
          <span className="layer-name">{l.name}</span>
          <span className="muted">{cnt[l.id] ?? 0}</span>
        </div>
      ))}
    </div>
  )
}
