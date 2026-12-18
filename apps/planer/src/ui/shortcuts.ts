import { getEditorStore } from '../store/editor'
import { getTool } from '../tools/registry'
import { isTyping } from './InteractionLayer'
import { pickFavorite, useFavorites } from './favorites'

export interface Shortcut {
  keys: string
  label: string
  run: (e: KeyboardEvent) => void
  match: (e: KeyboardEvent) => boolean
}

const ctrl = (e: KeyboardEvent) => e.ctrlKey || e.metaKey
const st = () => getEditorStore().getState()

export const shortcuts: Shortcut[] = [
  { keys: 'Ctrl+Z', label: 'Cofnij', match: (e) => ctrl(e) && !e.shiftKey && e.code === 'KeyZ', run: () => st().undo() },
  { keys: 'Ctrl+Y / Ctrl+Shift+Z', label: 'Ponów', match: (e) => ctrl(e) && (e.code === 'KeyY' || (e.shiftKey && e.code === 'KeyZ')), run: () => st().redo() },
  { keys: '+', label: 'Powiększ', match: (e) => !ctrl(e) && (e.key === '+' || e.key === '='), run: () => st().zoomBy(1.25) },
  { keys: '-', label: 'Pomniejsz', match: (e) => !ctrl(e) && (e.key === '-' || e.key === '_'), run: () => st().zoomBy(1 / 1.25) },
  { keys: 'Ctrl+0', label: 'Dopasuj stronę', match: (e) => ctrl(e) && e.key === '0', run: () => st().fit('page') },
  { keys: 'Shift+R', label: 'Obróć widok w prawo', match: (e) => e.shiftKey && !ctrl(e) && e.code === 'KeyR', run: () => st().rotateView(90) },
  { keys: 'Shift+L', label: 'Obróć widok w lewo', match: (e) => e.shiftKey && !ctrl(e) && e.code === 'KeyL', run: () => st().rotateView(-90) },
  { keys: 'PageDown', label: 'Następna strona', match: (e) => e.key === 'PageDown', run: () => st().goToPageOffset(1) },
  { keys: 'PageUp', label: 'Poprzednia strona', match: (e) => e.key === 'PageUp', run: () => st().goToPageOffset(-1) },
  { keys: 'H', label: 'Rączka (przesuwanie widoku)', match: (e) => !ctrl(e) && !e.shiftKey && e.code === 'KeyH', run: () => st().setTool('pan') },
  { keys: 'V / Esc', label: 'Zaznaczanie', match: (e) => !ctrl(e) && !e.shiftKey && e.code === 'KeyV', run: () => st().setActiveSymbol(null) },
  { keys: ', / .', label: 'Poprzedni / następny obwód (aktywny)', match: (e) => !ctrl(e) && !e.altKey && (e.code === 'Comma' || e.code === 'Period'), run: (e) => cycleCircuit(e.code === 'Period' ? 1 : -1) },
  // 1–9: kolejne symbole z paska ulubionych (w pomocy skrótów jeden wiersz)
  ...Array.from({ length: 9 }, (_, i): Shortcut => ({
    keys: i === 0 ? '1 … 9' : '',
    label: i === 0 ? 'Symbol z paska ulubionych (1 = pierwszy, 2 = drugi…)' : '',
    match: (e) => !ctrl(e) && !e.altKey && (e.code === `Digit${i + 1}` || e.code === `Numpad${i + 1}`) && !!useFavorites.getState().ids[i],
    run: () => pickFavorite(useFavorites.getState().ids[i]!),
  })),
]

const extra: Shortcut[] = []
export function addShortcuts(list: Shortcut[]) {
  extra.push(...list)
}
export function allShortcuts(): Shortcut[] {
  return [...extra, ...shortcuts]
}

export function handleKeyDown(e: KeyboardEvent) {
  if (isTyping(e)) return
  const tool = getTool(st().tool)
  if (tool.key?.(e)) {
    e.preventDefault()
    return
  }
  if (e.key === 'Escape') {
    st().setActiveSymbol(null)
    st().select([])
    return
  }
  for (const s of allShortcuts()) {
    if (s.match(e)) {
      e.preventDefault()
      s.run(e)
      return
    }
  }
}

/** Zmienia aktywny obwód na następny/poprzedni (wg oznaczenia); za ostatnim – brak obwodu. */
export function cycleCircuit(dir: 1 | -1) {
  const s = st()
  const list = [...s.project.circuits].sort((a, b) => a.label.localeCompare(b.label, 'pl', { numeric: true }))
  if (!list.length) return
  const ids: (string | null)[] = [null, ...list.map((c) => c.id)]
  const i = ids.indexOf(s.activeCircuitId && list.some((c) => c.id === s.activeCircuitId) ? s.activeCircuitId : null)
  const next = ids[(i + dir + ids.length) % ids.length]!
  s.setActiveCircuit(next)
  const c = list.find((x) => x.id === next)
  s.setStatus(c ? `Aktywny obwód: ${c.label} ${c.name}` : 'Bez aktywnego obwodu')
}
