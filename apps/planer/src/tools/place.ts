import { addElements, createSymbol, normAngle } from '../commands/elements'
import { getSymbol } from '../symbols/library'
import { activeCircuit, getEditorStore } from '../store/editor'
import { transient } from '../store/transient'
import { registerTool, type Tool, type ToolEvent } from './registry'
import { snap } from './snapping'
import { isWallSymbol, snapToWall, wallsReady } from './walls'

const st = () => getEditorStore().getState()

export function placeSymbolAt(symbolId: string, x: number, y: number, rotation = transient().placeRotation) {
  const s = st()
  if (!s.currentPage) return null
  const el = createSymbol(symbolId, s.currentPage, { x, y }, rotation)
  el.scale = s.project.settings.symbolScale
  // punkt trafia do aktywnego obwodu (rozdzielnica nie należy do jednego obwodu)
  const circuit = activeCircuit(s)
  if (circuit && getSymbol(symbolId)?.countAs !== 'board') el.props.circuitId = circuit.id
  const name = getSymbol(symbolId)?.name ?? symbolId
  s.exec(`Wstaw: ${name}`, (d) => addElements(d, [el]))
  return el.id
}

/** Miejsce i obrót wstawianego symbolu: symbole ścienne przyklejają się do ściany, pozostałe – do punktów/siatki. */
export function placement(e: ToolEvent, symbolId: string) {
  const page = st().currentPage!
  if (isWallSymbol(symbolId)) {
    const w = snapToWall(e.page, e.view.zoom, page, e.alt)
    if (w) return { x: w.p.x, y: w.p.y, rotation: w.rotation, wall: w.seg, snapPoint: null }
  }
  const r = snap(e.page, e.view.zoom, page, e.alt)
  return { x: r.p.x, y: r.p.y, rotation: transient().placeRotation, wall: null, snapPoint: r.snapped === 'point' ? r.p : null }
}

function updateGhost(e: ToolEvent) {
  const id = st().activeSymbolId
  if (!id) return
  const pl = placement(e, id)
  transient().set({ ghost: { symbolId: id, x: pl.x, y: pl.y, rotation: pl.rotation }, snapPoint: pl.snapPoint, snapWall: pl.wall })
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
    const pl = placement(e, id)
    const newId = placeSymbolAt(id, pl.x, pl.y, pl.rotation)
    if (newId) {
      st().select([newId])
      if (pl.wall) st().setStatus(`Przyklejono do ściany (obrót ${pl.rotation}°). Alt – wstawienie bez przyklejania.`)
      else if (isWallSymbol(id) && !e.alt && transient().snap.walls)
        st().setStatus(
          wallsReady.has(st().currentPage!)
            ? 'Brak ściany w pobliżu – wstawiono bez przyklejania. Zielone linie to wykryte ściany; brakującą ścianę dorysuj linią pomocniczą.'
            : 'Trwa wykrywanie ścian na planie – wstawiono bez przyklejania. Za chwilę punkty będą się przyklejać.',
        )
    }
  },
  cancel() {
    transient().set({ ghost: null, snapPoint: null, snapWall: null })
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
      transient().set({ ghost: null, snapPoint: null, snapWall: null })
      st().setActiveSymbol(null)
      return true
    }
    return false
  },
}

registerTool('place', placeTool)
