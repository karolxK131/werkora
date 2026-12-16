import { addElements } from '../commands/elements'
import { isSelfIntersecting } from '../geometry/measure'
import { createRoomOutline } from '../commands/rooms'
import { getEditorStore } from '../store/editor'
import { polylineTool, takeDraftPoints } from './line'
import { registerTool } from './registry'

const st = () => getEditorStore().getState()

/** Obrys pomieszczenia: klikanie wierzchołków, Enter / dwuklik / prawy przycisk zamyka obrys. */
function finishRoom() {
  const pts = takeDraftPoints()
  const s = st()
  if (!s.currentPage) return
  if (pts.length < 3) {
    if (pts.length) s.setStatus('Obrys pomieszczenia wymaga co najmniej 3 punktów.')
    return
  }
  // ostatni punkt kliknięty w pierwszy – nie dublujemy wierzchołka
  const first = pts[0]!
  const last = pts[pts.length - 1]!
  if (pts.length > 3 && Math.hypot(last.x - first.x, last.y - first.y) < 0.5) pts.pop()
  if (isSelfIntersecting(pts)) {
    s.setStatus('Obrys przecina sam siebie (kokardka) – pole nie dałoby się policzyć. Narysuj obrys ponownie, bez krzyżowania boków.')
    return
  }
  const { outline, room } = createRoomOutline(s.project, s.currentPage, pts)
  s.exec('Obrys pomieszczenia', (d) => {
    if (room) d.rooms.push(room)
    addElements(d, [outline])
  })
  s.select([outline.id])
  s.setStatus('Dodano pomieszczenie – nadaj mu nazwę w panelu Właściwości. Punkty w obrysie zostały przypisane automatycznie.')
}

registerTool('room', polylineTool('auxiliary', finishRoom))
