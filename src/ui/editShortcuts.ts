import { addShortcuts } from './shortcuts'
import { copySelection, cutSelection, deleteSelection, duplicateSelection, nudgeSelection, paste, rotateSelection, selectAllOnPage } from '../tools/actions'

const ctrl = (e: KeyboardEvent) => e.ctrlKey || e.metaKey
const nudgeMode = (e: KeyboardEvent) => (e.altKey ? 'fine' : e.shiftKey ? 'coarse' : 'grid') as 'fine' | 'coarse' | 'grid'

addShortcuts([
  { keys: 'Delete / Backspace', label: 'Usuń zaznaczone', match: (e) => e.key === 'Delete' || e.key === 'Backspace', run: deleteSelection },
  { keys: 'Ctrl+C', label: 'Kopiuj', match: (e) => ctrl(e) && e.code === 'KeyC', run: () => void copySelection() },
  { keys: 'Ctrl+X', label: 'Wytnij', match: (e) => ctrl(e) && e.code === 'KeyX', run: cutSelection },
  { keys: 'Ctrl+V', label: 'Wklej (z przesunięciem)', match: (e) => ctrl(e) && !e.shiftKey && e.code === 'KeyV', run: () => paste(false) },
  { keys: 'Ctrl+Shift+V', label: 'Wklej w tym samym miejscu', match: (e) => ctrl(e) && e.shiftKey && e.code === 'KeyV', run: () => paste(true) },
  { keys: 'Ctrl+D', label: 'Duplikuj', match: (e) => ctrl(e) && e.code === 'KeyD', run: duplicateSelection },
  { keys: 'Ctrl+A', label: 'Zaznacz wszystko na stronie', match: (e) => ctrl(e) && e.code === 'KeyA', run: selectAllOnPage },
  { keys: 'R / Alt+R', label: 'Obróć zaznaczone o 90° (w prawo / w lewo)', match: (e) => !ctrl(e) && !e.shiftKey && e.code === 'KeyR', run: (e) => rotateSelection(e.altKey ? -90 : 90) },
  { keys: '[ / ]', label: 'Obróć zaznaczone o 15°', match: (e) => !ctrl(e) && (e.key === '[' || e.key === ']'), run: (e) => rotateSelection(e.key === ']' ? 15 : -15) },
  { keys: 'Strzałki', label: 'Przesuń o krok siatki (Shift ×10, Alt 0,25 pt)', match: (e) => !ctrl(e) && e.key.startsWith('Arrow'), run: (e) => {
    const d = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key] as [number, number]
    nudgeSelection(d[0], d[1], nudgeMode(e))
  } },
])
