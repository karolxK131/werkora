import { useState } from 'react'
import { getSymbol } from '../symbols/library'
import { useEditor } from '../store/editor'
import { SymbolPreview } from './SymbolGlyph'
import { SYMBOL_DRAG_TYPE } from './LibraryPanel'
import { Icon } from './icons'
import { pickFavorite, useFavorites } from './favorites'
import { ActiveCircuitPicker } from './CircuitsPanel'

/** typ przeciągania używany do zmiany kolejności na pasku */
export const FAVORITE_DRAG_TYPE = 'application/x-planer-favorite'

/**
 * Pasek ulubionych symboli nad planem. Kliknięcie – wstawianie symbolu, przeciągnięcie na plan – wstawienie w miejscu upuszczenia,
 * przeciągnięcie w obrębie paska – zmiana kolejności, × – usunięcie. Dodawanie: gwiazdka w bibliotece albo przeciągnięcie symbolu z biblioteki na pasek.
 */
export function FavoritesBar() {
  const ids = useFavorites((s) => s.ids)
  const active = useEditor((s) => (s.tool === 'place' ? s.activeSymbolId : null))
  const [dropAt, setDropAt] = useState<number | null>(null)

  const accepts = (e: React.DragEvent) => e.dataTransfer.types.includes(SYMBOL_DRAG_TYPE) || e.dataTransfer.types.includes(FAVORITE_DRAG_TYPE)
  /** pozycja wstawienia z położenia kursora względem przycisków */
  const indexAt = (e: React.DragEvent) => {
    const items = [...(e.currentTarget as HTMLElement).querySelectorAll<HTMLElement>('[data-fav-index]')]
    for (const el of items) {
      const r = el.getBoundingClientRect()
      if (e.clientX < r.left + r.width / 2) return Number(el.dataset.favIndex)
    }
    return items.length
  }

  return (
    <div
      className={`fav-bar ${dropAt !== null ? 'fav-drop' : ''}`}
      role="toolbar"
      aria-label="Ulubione symbole"
      data-testid="fav-bar"
      onDragOver={(e) => {
        if (!accepts(e)) return
        e.preventDefault()
        e.stopPropagation()
        e.dataTransfer.dropEffect = e.dataTransfer.types.includes(FAVORITE_DRAG_TYPE) ? 'move' : 'copy'
        setDropAt(indexAt(e))
      }}
      onDragLeave={(e) => {
        if (!(e.currentTarget as HTMLElement).contains(e.relatedTarget as Node)) setDropAt(null)
      }}
      onDrop={(e) => {
        if (!accepts(e)) return
        e.preventDefault()
        e.stopPropagation()
        const at = indexAt(e)
        setDropAt(null)
        const moved = e.dataTransfer.getData(FAVORITE_DRAG_TYPE)
        const id = moved || e.dataTransfer.getData(SYMBOL_DRAG_TYPE)
        if (!id) return
        const from = ids.indexOf(id)
        // przy przenoszeniu w prawo pozycja przesuwa się o usunięty element
        useFavorites.getState().add(id, from >= 0 && from < at ? at - 1 : at)
      }}
    >
      <span className="fav-caption" title="Ulubione symbole: kliknij, aby wstawiać; klawisze 1–9 wybierają kolejne">
        <Icon name="starFilled" size={14} /> Ulubione
      </span>
      {ids.length === 0 ? (
        <span className="fav-empty muted" data-testid="fav-empty">Kliknij ☆ przy symbolu w bibliotece albo przeciągnij go tutaj.</span>
      ) : null}
      {ids.map((id, i) => {
        const def = getSymbol(id)
        if (!def) return null
        return (
          <div key={id} className={`fav-item ${active === id ? 'active' : ''} ${dropAt === i ? 'drop-before' : ''}`} data-fav-index={i}>
            <button
              className="fav-btn"
              aria-pressed={active === id}
              title={`${def.name}${i < 9 ? ` (klawisz ${i + 1})` : ''}\nKliknij, aby wstawiać, albo przeciągnij na plan.`}
              aria-label={def.name}
              data-testid={`fav-${id}`}
              draggable
              onDragStart={(e) => {
                e.dataTransfer.setData(SYMBOL_DRAG_TYPE, id)
                e.dataTransfer.setData(FAVORITE_DRAG_TYPE, id)
                e.dataTransfer.effectAllowed = 'copyMove'
              }}
              onClick={() => pickFavorite(id)}
            >
              <SymbolPreview def={def} size={28} />
              {i < 9 ? <span className="fav-key" aria-hidden>{i + 1}</span> : null}
            </button>
            <button className="fav-remove" title={`Usuń „${def.name}” z ulubionych`} aria-label={`Usuń ${def.name} z ulubionych`} data-testid={`fav-remove-${id}`} onClick={() => useFavorites.getState().remove(id)}>
              <Icon name="close" size={10} />
            </button>
          </div>
        )
      })}
      {dropAt !== null && dropAt >= ids.length ? <span className="fav-drop-end" aria-hidden /> : null}
      <ActiveCircuitPicker />
    </div>
  )
}
