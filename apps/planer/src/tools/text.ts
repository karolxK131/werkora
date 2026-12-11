import { addElements } from '../commands/elements'
import { newId } from '../model/factory'
import type { LegendElement, TextElement } from '../model/types'
import { getEditorStore } from '../store/editor'
import { registerTool } from './registry'
import { snap } from './snapping'

const st = () => getEditorStore().getState()

registerTool('text', {
  down(e) {
    if (e.button !== 0) return
    const s = st()
    const r = snap(e.page, e.view.zoom, s.currentPage!, e.alt)
    const el: TextElement = { id: newId('t'), type: 'text', page: s.currentPage!, layerId: 'L-opisy', x: r.p.x, y: r.p.y, rotation: 0, text: 'Opis', size: 8, color: '#c00000' }
    s.exec('Dodaj opis', (d) => addElements(d, [el]))
    s.setTool('select')
    s.select([el.id])
    // fokus na polu treści w panelu właściwości
    setTimeout(() => (document.querySelector('[data-testid="prop-text"]') as HTMLTextAreaElement | null)?.select(), 50)
  },
})

/** Wstawia legendę w prawym dolnym rogu bieżącej strony. */
export function insertLegend() {
  const s = st()
  const page = s.currentPage ? s.project.pages[s.currentPage] : undefined
  if (!page) return
  const existing = Object.values(s.project.elements).find((e) => e.type === 'legend' && e.page === page.key)
  if (existing) {
    s.select([existing.id])
    s.setStatus('Legenda już jest na tej stronie.')
    return
  }
  const el: LegendElement = { id: newId('lg'), type: 'legend', page: page.key, layerId: 'L-opisy', x: page.width - 220, y: page.height - 200, rotation: 0, scale: 1, title: 'LEGENDA', scope: 'page' }
  s.exec('Wstaw legendę', (d) => addElements(d, [el]))
  s.select([el.id])
}
