import { create } from 'zustand'
import { useEffect } from 'react'
import { getEditorStore } from '../store/editor'
import { copySelection, cutSelection, deleteSelection, duplicateSelection, paste, renumberAll, rotateSelection, selectAllOnPage, snapSelectionToWallsAction } from '../tools/actions'
import { isWallSymbol } from '../tools/walls'
import { insertLegend } from '../tools/text'

interface MenuState {
  at: { x: number; y: number } | null
  open(x: number, y: number): void
  close(): void
}
export const useContextMenu = create<MenuState>((set) => ({ at: null, open: (x, y) => set({ at: { x, y } }), close: () => set({ at: null }) }))

export function ContextMenu() {
  const { at, close } = useContextMenu()
  useEffect(() => {
    if (!at) return
    const h = (e: Event) => {
      if (!(e.target as Element).closest?.('.context-menu')) close()
    }
    const k = (e: KeyboardEvent) => e.key === 'Escape' && close()
    window.addEventListener('pointerdown', h, true)
    window.addEventListener('keydown', k)
    return () => {
      window.removeEventListener('pointerdown', h, true)
      window.removeEventListener('keydown', k)
    }
  }, [at, close])
  if (!at) return null
  const s = getEditorStore().getState()
  const sel = s.selection
  const first = sel[0] ? s.project.elements[sel[0]] : undefined
  const item = (label: string, keys: string, run: () => void, disabled = false, testId?: string) => (
    <button disabled={disabled} data-testid={testId} onClick={() => { close(); run() }}>
      <span>{label}</span><kbd>{keys}</kbd>
    </button>
  )
  return (
    <div className="context-menu" style={{ left: at.x, top: at.y }} role="menu" data-testid="context-menu">
      {item('Kopiuj', 'Ctrl+C', () => void copySelection(), !sel.length, 'ctx-copy')}
      {item('Wytnij', 'Ctrl+X', cutSelection, !sel.length)}
      {item('Wklej', 'Ctrl+V', () => paste(false), false, 'ctx-paste')}
      {item('Duplikuj', 'Ctrl+D', duplicateSelection, !sel.length, 'ctx-duplicate')}
      <hr />
      {item('Obróć o 90° w prawo', 'R', () => rotateSelection(90), !sel.length, 'ctx-rotate')}
      {item('Obróć o 90° w lewo', 'Alt+R', () => rotateSelection(-90), !sel.length)}
      {item('Przyklej zaznaczone do ścian', '', () => void snapSelectionToWallsAction(), !sel.some((id) => {
        const e = s.project.elements[id]
        return e?.type === 'symbol' && isWallSymbol(e.symbolId)
      }), 'ctx-snap-walls')}
      {item('Zaznacz wszystkie tego typu', '', () => {
        if (first?.type !== 'symbol') return
        s.select(s.project.order.filter((id) => {
          const e = s.project.elements[id]!
          return e.page === s.currentPage && e.type === 'symbol' && e.symbolId === first.symbolId
        }))
      }, first?.type !== 'symbol', 'ctx-select-type')}
      {item('Zaznacz wszystko na stronie', 'Ctrl+A', selectAllOnPage)}
      <hr />
      {item('Przenumeruj punkty', '', renumberAll)}
      {item('Wstaw legendę', '', insertLegend)}
      <hr />
      {item('Usuń', 'Del', deleteSelection, !sel.length, 'ctx-delete')}
    </div>
  )
}
