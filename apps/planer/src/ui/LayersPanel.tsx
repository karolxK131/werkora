import { Icon } from './icons'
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
          <button className={`icon ${l.visible ? '' : 'off'}`} title={l.visible ? 'Ukryj warstwę' : 'Pokaż warstwę'} aria-label={l.visible ? `Ukryj warstwę ${l.name}` : `Pokaż warstwę ${l.name}`} onClick={() => toggle(l.id, 'visible')} data-testid={`layer-vis-${l.id}`}><Icon name={l.visible ? 'eye' : 'eyeOff'} size={16} /></button>
          <button className={`icon ${l.locked ? 'on' : ''}`} title={l.locked ? 'Odblokuj warstwę' : 'Zablokuj warstwę'} aria-label={l.locked ? `Odblokuj warstwę ${l.name}` : `Zablokuj warstwę ${l.name}`} onClick={() => toggle(l.id, 'locked')} data-testid={`layer-lock-${l.id}`}><Icon name={l.locked ? 'lock' : 'unlock'} size={16} /></button>
          <span className="layer-name">{l.name}</span>
          <span className="muted">{cnt[l.id] ?? 0}</span>
        </div>
      ))}
    </div>
  )
}
