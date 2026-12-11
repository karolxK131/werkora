import { addElements } from '../commands/elements'
import { newId } from '../model/factory'
import type { MeasureElement } from '../model/types'
import { getEditorStore } from '../store/editor'
import { transient } from '../store/transient'
import { polylineTool, takeDraftPoints } from './line'
import { registerTool, type Tool } from './registry'

const st = () => getEditorStore().getState()

function finishMeasure(kind: 'distance' | 'area') {
  const pts = takeDraftPoints()
  const s = st()
  if (!s.currentPage || pts.length < (kind === 'area' ? 3 : 2)) {
    if (pts.length) s.setStatus(kind === 'area' ? 'Pole wymaga co najmniej 3 punktów.' : 'Pomiar wymaga co najmniej 2 punktów.')
    return
  }
  const el: MeasureElement = { id: newId('m'), type: 'measure', kind, page: s.currentPage, layerId: 'L-opisy', points: pts }
  s.exec(kind === 'area' ? 'Pomiar powierzchni' : 'Pomiar odległości', (d) => addElements(d, [el]))
  s.select([el.id])
}

registerTool('measure', polylineTool('auxiliary', () => finishMeasure('distance')))
registerTool('area', polylineTool('auxiliary', () => finishMeasure('area')))

/** Kalibracja: dwa kliknięcia, potem okno z długością rzeczywistą (CalibrationDialog). */
const calibBase = polylineTool('auxiliary', () => {})
const calib: Tool = {
  ...calibBase,
  down(e) {
    if (e.button !== 0) return
    calibBase.down!(e)
    if ((transient().draft?.points.length ?? 0) >= 2) {
      const [p1, p2] = takeDraftPoints()
      if (p1 && p2) transient().set({ calibration: { p1, p2 } })
    }
  },
  dblclick() {},
}
registerTool('calibrate', calib)
