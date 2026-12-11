import { useMemo, useState } from 'react'
import { allCategories, searchSymbols } from '../symbols/library'
import { getEditorStore, useEditor } from '../store/editor'
import { SymbolPreview } from './SymbolGlyph'

export const SYMBOL_DRAG_TYPE = 'application/x-planer-symbol'

export function LibraryPanel() {
  const [q, setQ] = useState('')
  const [collapsed, setCollapsed] = useState<Record<string, boolean>>({})
  const active = useEditor((s) => (s.tool === 'place' ? s.activeSymbolId : null))
  const results = useMemo(() => searchSymbols(q), [q])
  const cats = allCategories().filter((c) => results.some((s) => s.category === c.id))
  return (
    <div className="library">
      <div className="lib-search">
        <input type="search" placeholder="Szukaj symbolu…" title="Wpisz nazwę, np. gniazdo, schodowy, LED" aria-label="Szukaj symbolu" value={q} onChange={(e) => setQ(e.target.value)} data-testid="lib-search" />
      </div>
      {cats.length === 0 ? <p className="muted pad">Brak symboli dla „{q}”.</p> : null}
      {cats.map((c) => (
        <section key={c.id} className="lib-cat">
          <button className="lib-cat-title" onClick={() => setCollapsed((x) => ({ ...x, [c.id]: !x[c.id] }))} aria-expanded={!collapsed[c.id]}>
            {collapsed[c.id] ? '▸' : '▾'} {c.name}
          </button>
          {!collapsed[c.id] && (
            <div className="lib-grid">
              {results.filter((s) => s.category === c.id).map((s) => (
                <button
                  key={s.id}
                  className={`lib-item ${active === s.id ? 'active' : ''}`}
                  title={`${s.name}\nKliknij, aby wstawiać na planie, albo przeciągnij na plan.`}
                  data-testid={`lib-${s.id}`}
                  draggable
                  onDragStart={(e) => {
                    e.dataTransfer.setData(SYMBOL_DRAG_TYPE, s.id)
                    e.dataTransfer.effectAllowed = 'copy'
                  }}
                  onClick={() => getEditorStore().getState().setActiveSymbol(active === s.id ? null : s.id)}
                >
                  <SymbolPreview def={s} />
                  <span>{s.name}</span>
                </button>
              ))}
            </div>
          )}
        </section>
      ))}
    </div>
  )
}
