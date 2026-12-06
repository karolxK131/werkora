import { addElements, createSymbol, normAngle } from '../commands/elements'
import { getSymbol } from '../symbols/library'
import { getEditorStore } from '../store/editor'
import { transient } from '../store/transient'
import { registerTool, type Tool, type ToolEvent } from './registry'
import { snap } from './snapping'

const st = () => getEditorStore().getState()

export function placeSymbolAt(symbolId: string, x: number, y: number, rotation = transient().placeRotation) {
  const s = st()
  if (!s.currentPage) return null
  const el = createSymbol(symbolId, s.currentPage, { x, y }, rotation)
  el.scale = s.project.settings.symbolScale
  const name = getSymbol(symbolId)?.name ?? symbolId
  s.exec(`Wstaw: ${name}`, (d) => addElements(d, [el]))
  return el.id
}

function updateGhost(e: ToolEvent) {
  const id = st().activeSymbolId
  if (!id) return
  const r = snap(e.page, e.view.zoom, st().currentPage!, e.alt)
  transient().set({ ghost: { symbolId: id, x: r.p.x, y: r.p.y, rotation: transient().placeRotation }, snapPoint: r.snapped === 'point' ? r.p : null })
}

export function rotatePlacement(delta: number) {
  const t = transient()
  const rotation = normAngle(t.placeRotation + delta)
  t.set({ placeRotation: rotation, ghost: t.ghost ? { ...t.ghost, rotation } : null })
  st().setStatus(`Obrót wstawianego symbolu: ${rotation}°`)
}

export const placeTool: Tool = {
  move: updateGhost,
  down(e) {
    if (e.button !== 0) return
    const id = st().activeSymbolId
    if (!id) return
    const r = snap(e.page, e.view.zoom, st().currentPage!, e.alt)
    const newId = placeSymbolAt(id, r.p.x, r.p.y)
    if (newId) st().select([newId])
  },
  cancel() {
    transient().set({ ghost: null, snapPoint: null })
  },
  key(e) {
    if (e.code === 'KeyR' && !e.shiftKey && !e.ctrlKey && !e.metaKey) {
      rotatePlacement(e.altKey ? -90 : 90)
      return true
    }
    if (e.key === '[' || e.key === ']') {
      rotatePlacement(e.key === ']' ? 15 : -15)
      return true
    }
    if (e.key === 'Escape') {
      transient().set({ ghost: null, snapPoint: null })
      st().setActiveSymbol(null)
      return true
    }
    return false
  },
}

registerTool('place', placeTool)
