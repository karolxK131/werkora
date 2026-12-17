import { cloneElements, deleteElements, addElements, moveElements, rotateElements, applyRenumber } from '../commands/elements'
import { MM } from '../geometry/snap'
import { snapSelectionMessage, snapSelectionToWalls } from './walls'
import { getEditorStore } from '../store/editor'
import { transient } from '../store/transient'
import type { Element, Id } from '../model/types'

const st = () => getEditorStore().getState()

/** Zaznaczone elementy, które można edytować (niezablokowane, na odblokowanej warstwie). */
export function editableSelection(): Id[] {
  const s = st()
  const locked = new Set(s.project.layers.filter((l) => l.locked).map((l) => l.id))
  return s.selection.filter((id) => {
    const el = s.project.elements[id]
    return el && !el.locked && !locked.has(el.layerId)
  })
}

export function deleteSelection() {
  const ids = editableSelection()
  if (!ids.length) return
  st().exec(`Usuń (${ids.length})`, (d) => deleteElements(d, ids))
  st().select([])
}

export function rotateSelection(delta: number) {
  const ids = editableSelection()
  if (!ids.length) return
  st().exec(`Obróć o ${delta}°`, (d) => rotateElements(d, ids, delta))
}

export function nudgeSelection(dxSteps: number, dySteps: number, mode: 'grid' | 'fine' | 'coarse') {
  const ids = editableSelection()
  if (!ids.length) return
  const step = mode === 'fine' ? 0.25 : transient().snap.gridMm * MM * (mode === 'coarse' ? 10 : 1)
  st().exec('Przesuń', (d) => moveElements(d, ids, dxSteps * step, dySteps * step), `nudge:${ids.join(',')}`)
}

// ---- schowek ----
let clipboard: { els: Element[]; page: string; pasteCount: number } | null = null
const PASTE_OFFSET = 10

export function copySelection(): number {
  const s = st()
  const els = s.selection.map((id) => s.project.elements[id]).filter((e): e is Element => !!e)
  if (!els.length) return 0
  clipboard = { els: structuredClone(els), page: els[0]!.page, pasteCount: 0 }
  s.setStatus(`Skopiowano ${els.length} el.`)
  return els.length
}

export function cutSelection() {
  if (copySelection()) deleteSelection()
}

export function paste(inPlace = false) {
  const s = st()
  if (!clipboard || !s.currentPage) return
  const samePage = clipboard.page === s.currentPage
  if (samePage && !inPlace) clipboard.pasteCount++
  const off = samePage && !inPlace ? PASTE_OFFSET * clipboard.pasteCount : 0
  const copies = cloneElements(clipboard.els, off, off, s.currentPage)
  s.exec(`Wklej (${copies.length})`, (d) => addElements(d, copies))
  s.select(copies.map((c) => c.id))
}

export function duplicateSelection() {
  const s = st()
  const els = s.selection.map((id) => s.project.elements[id]).filter((e): e is Element => !!e)
  if (!els.length) return
  const copies = cloneElements(els, PASTE_OFFSET, PASTE_OFFSET)
  s.exec(`Duplikuj (${copies.length})`, (d) => addElements(d, copies))
  s.select(copies.map((c) => c.id))
}

export function selectAllOnPage() {
  const s = st()
  const hidden = new Set(s.project.layers.filter((l) => !l.visible).map((l) => l.id))
  s.select(s.project.order.filter((id) => {
    const el = s.project.elements[id]!
    return el.page === s.currentPage && !hidden.has(el.layerId)
  }))
}

export function renumberAll() {
  st().exec('Przenumeruj punkty', (d) => applyRenumber(d))
}

/** „Przyklej zaznaczone do ścian” – menu kontekstowe i panel właściwości. */
export function snapSelectionToWallsAction() {
  const s = st()
  const zoom = s.currentPage ? (s.views[s.currentPage]?.zoom ?? 1) : 1
  const r = snapSelectionToWalls(s.selection, zoom)
  s.setStatus(snapSelectionMessage(r))
  return r
}
