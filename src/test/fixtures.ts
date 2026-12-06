import { createProject, pageKey } from '../model/factory'
import type { LineElement, Project } from '../model/types'
import { addElements, createSymbol } from '../commands/elements'
import { ensureCircuit, ensureRoom } from '../commands/project'
import { calibrationFromPoints } from '../geometry/measure'
import { produce } from 'immer'

export const PK = pageKey('src', 0)
export const PK2 = pageKey('src', 1)

export function emptyProject(): Project {
  const p = createProject('Test')
  p.sources.push({ id: 'src', fileName: 'rzut.pdf', sha256: 'x', byteLength: 1, pageCount: 2 })
  for (const k of [PK, PK2]) {
    const index = k === PK ? 0 : 1
    p.pages[k] = { key: k, sourceId: 'src', index, width: 1190, height: 842, rotate: 0, box: [0, 0, 1190, 842] }
    p.pageOrder.push(k)
  }
  return p
}

/** Projekt przykładowy: 2 pomieszczenia, 2 obwody, trasy na skalibrowanej stronie (1 pt = 10 mm). */
export function sampleProject(): Project {
  return produce(emptyProject(), (d) => {
    d.pages[PK]!.calibration = calibrationFromPoints({ x: 0, y: 0 }, { x: 100, y: 0 }, 1000)
    const kuchnia = ensureRoom(d, 'Kuchnia')
    const salon = ensureRoom(d, 'Salon')
    const o1 = ensureCircuit(d, 'O1')
    const o2 = ensureCircuit(d, 'O2')
    const g1 = createSymbol('el.gn.2', PK, { x: 100, y: 100 })
    g1.props = { ...g1.props, roomId: kuchnia, circuitId: o1 }
    const g2 = createSymbol('el.gn.1', PK, { x: 200, y: 100 })
    g2.props = { ...g2.props, roomId: kuchnia, circuitId: o1 }
    const g3 = createSymbol('el.gn.1', PK, { x: 300, y: 100 })
    g3.props = { ...g3.props, roomId: salon, circuitId: o1 }
    const l1 = createSymbol('el.o.wyp', PK, { x: 400, y: 300 })
    l1.props = { ...l1.props, roomId: salon, circuitId: o2 }
    const s1 = createSymbol('el.l.1', PK, { x: 420, y: 100 })
    s1.props = { ...s1.props, roomId: salon, circuitId: o2 }
    const rg = createSymbol('el.r.rg', PK2, { x: 50, y: 50 })
    const route = (id: string, pts: [number, number][], circuitId: string | undefined, cable: string, reserveMm?: number, page = PK): LineElement => ({
      id, type: 'line', kind: 'route', page, layerId: 'L-trasy', points: pts.map(([x, y]) => ({ x, y })), style: { color: '#c00000', width: 1, dash: 'solid' }, circuitId, cableType: cable, reserveMm,
    })
    addElements(d, [g1, g2, g3, l1, s1, rg,
      route('r1', [[100, 90], [200, 90]], o1, 'YDYp 3×2,5', 500), // 100 pt = 1 m + 0,5 m
      route('r2', [[200, 90], [300, 90], [300, 50]], o1, 'YDYp 3×2,5'), // 1,4 m
      route('r3', [[420, 95], [400, 300]], o2, 'YDYp 3×1,5'),
      route('r4', [[10, 10], [110, 10]], undefined, 'YDYp 5×4', undefined, PK2), // strona bez skali
    ])
  })
}
