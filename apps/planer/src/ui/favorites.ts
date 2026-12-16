import { create } from 'zustand'
import { getSymbol } from '../symbols/library'
import { getEditorStore } from '../store/editor'

/**
 * Ulubione symbole – pasek nad planem. Lista należy do urządzenia/przeglądarki (localStorage),
 * a nie do pliku projektu: to ustawienie pracy montera/projektanta, wspólne dla wszystkich planów.
 */
export const FAVORITES_KEY = 'werkora-planer-ulubione'
export const FAVORITES_MAX = 24
export const DEFAULT_FAVORITES = ['el.gn.1', 'el.gn.2', 'el.l.1', 'el.l.sch', 'el.o.wyp', 'el.o.downlight']

function load(storage: Storage | undefined = globalThis.localStorage): string[] {
  try {
    const raw = storage?.getItem(FAVORITES_KEY)
    if (raw === null || raw === undefined) return DEFAULT_FAVORITES.filter((id) => getSymbol(id))
    const list: unknown = JSON.parse(raw)
    if (!Array.isArray(list)) return []
    return [...new Set(list.filter((x): x is string => typeof x === 'string' && !!getSymbol(x)))].slice(0, FAVORITES_MAX)
  } catch {
    return []
  }
}

function save(ids: string[]) {
  try {
    globalThis.localStorage?.setItem(FAVORITES_KEY, JSON.stringify(ids))
  } catch {
    /* tryb prywatny / brak miejsca – ulubione działają do zamknięcia karty */
  }
}

interface FavoritesState {
  ids: string[]
  has(id: string): boolean
  /** dodaje (albo przenosi, jeśli już jest) na pozycję index; domyślnie na koniec */
  add(id: string, index?: number): void
  remove(id: string): void
  toggle(id: string): void
  reload(): void
}

export const useFavorites = create<FavoritesState>((set, get) => {
  const commit = (ids: string[]) => {
    set({ ids })
    save(ids)
  }
  return {
    ids: load(),
    has: (id) => get().ids.includes(id),
    add(id, index) {
      if (!getSymbol(id)) return
      const rest = get().ids.filter((x) => x !== id)
      if (rest.length >= FAVORITES_MAX) {
        try {
          getEditorStore().getState().setStatus(`Ulubione są pełne (maks. ${FAVORITES_MAX} symboli) – usuń któryś, żeby dodać nowy.`)
        } catch {
          /* edytor jeszcze nie wystartował (testy) */
        }
        return
      }
      const at = index === undefined ? rest.length : Math.max(0, Math.min(index, rest.length))
      commit([...rest.slice(0, at), id, ...rest.slice(at)])
    },
    remove(id) {
      commit(get().ids.filter((x) => x !== id))
    },
    toggle(id) {
      if (get().has(id)) get().remove(id)
      else get().add(id)
    },
    reload() {
      set({ ids: load() })
    },
  }
})

/** Wybiera ulubiony symbol do wstawiania (ponowne kliknięcie aktywnego wraca do zaznaczania). */
export function pickFavorite(id: string) {
  const st = getEditorStore().getState()
  st.setActiveSymbol(st.tool === 'place' && st.activeSymbolId === id ? null : id)
}
