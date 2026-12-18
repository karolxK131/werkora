import { describe, expect, it } from 'vitest'
import { produce } from 'immer'
import { ampacity, nextCircuitLabel, parseCable, parseProtection, voltageDropPct } from './circuits'
import { emptyProject, PK } from '../test/fixtures'
import { calibrationFromPoints } from '../geometry/measure'
import { addElements, createSymbol } from '../commands/elements'
import { addCircuit, attachEndsToCircuit, deleteCircuit, updateCircuit } from '../commands/project'
import { buildReport } from '../reports/summary'
import type { LineElement } from './types'

describe('obwody – przewody i zabezpieczenia', () => {
  it('czyta przekrój z nazwy przewodu i zabezpieczenie', () => {
    expect(parseCable('YDYp 3×2,5')).toEqual({ cores: 3, mm2: 2.5 })
    expect(parseCable('YDY 5x4')).toEqual({ cores: 5, mm2: 4 })
    expect(parseCable('UTP kat. 6')).toBeNull()
    expect(parseCable('YTDY 4×0,5')).toBeNull()
    expect(parseProtection('B16')).toEqual({ amps: 16, poles: 1 })
    expect(parseProtection('C20 3P')).toEqual({ amps: 20, poles: 3 })
    expect(parseProtection('')).toBeNull()
  })

  it('obciążalność i spadek napięcia', () => {
    expect(ampacity({ cores: 3, mm2: 1.5 }, false)).toBe(16.5)
    expect(ampacity({ cores: 5, mm2: 2.5 }, true)).toBe(20)
    // 2000 W na 20 m przewodem 2,5 mm² (1f): 200·2000·20 / (56·2,5·230²) ≈ 1,08%
    expect(voltageDropPct(2000, 20, 2.5, false)).toBeCloseTo(1.08, 2)
    // 3f: 100·7000·15 / (56·2,5·400²) ≈ 0,47%
    expect(voltageDropPct(7000, 15, 2.5, true)).toBeCloseTo(0.469, 2)
  })

  it('kolejne oznaczenia obwodów', () => {
    expect(nextCircuitLabel([])).toBe('O1')
    expect(nextCircuitLabel(['O1', 'o2', 'G1'])).toBe('O3')
  })
})

/** Rozdzielnica i 3 gniazda w linii co 1 m (1 pt = 10 mm), trasy: RG→G1 (zasilanie), G1→G2, G2→G3 (mostki). */
function chain(opts: { protection?: string; cable?: string; powerW?: number } = {}) {
  let circuitId = ''
  const p = produce(emptyProject(), (d) => {
    d.pages[PK]!.calibration = calibrationFromPoints({ x: 0, y: 0 }, { x: 100, y: 0 }, 1000)
    d.settings.routeHeightCm = 30  // trasa na wysokości gniazd – bez pionów
    circuitId = addCircuit(d, 'sockets')
    updateCircuit(d, circuitId, { name: 'Gniazda salon', ...(opts.protection ? { protection: opts.protection } : {}), ...(opts.cable ? { cableType: opts.cable } : {}), powerW: opts.powerW })
    const rg = createSymbol('el.r.rg', PK, { x: 0, y: 0 })
    rg.props.mountingHeightCm = 30
    rg.id = 'rg'
    const gs = [1, 2, 3].map((i) => {
      const g = createSymbol('el.gn.1', PK, { x: i * 100, y: 0 })
      g.id = `g${i}`
      g.props.mountingHeightCm = 30
      return g
    })
    gs[0]!.props.circuitId = circuitId  // pozostałe dostaną obwód z tras
    const line = (id: string, a: string, b: string, x0: number, x1: number): LineElement => ({
      id, type: 'line', kind: 'route', page: PK, layerId: 'L-trasy', points: [{ x: x0, y: 0 }, { x: x1, y: 0 }],
      style: { color: '#000', width: 1, dash: 'solid' }, fromElementId: a, toElementId: b, circuitId,
    })
    addElements(d, [rg, ...gs, line('t1', 'rg', 'g1', 0, 100), line('t2', 'g1', 'g2', 100, 200), line('t3', 'g2', 'g3', 200, 300)])
    for (const t of ['t1', 't2', 't3']) attachEndsToCircuit(d, t)
  })
  return { p, circuitId }
}

describe('obwody – zestawienie', () => {
  it('mostki przypisują punkty do obwodu, przewód z obwodu, zapas przy rozdzielnicy', () => {
    const { p, circuitId } = chain()
    expect(['g1', 'g2', 'g3'].every((id) => p.elements[id]!.type === 'symbol' && (p.elements[id] as { props: { circuitId?: string } }).props.circuitId === circuitId)).toBe(true)
    expect((p.elements.rg as { props: { circuitId?: string } }).props.circuitId).toBeUndefined()
    const r = buildReport(p)
    const c = r.circuits[0]!
    // 3 m w rzucie + zapas: RG 100 cm + 5 końców w puszkach × 20 cm = 1 m → 5 m
    expect(c).toMatchObject({ label: 'O1', points: 3, routeLengthM: 5, cable: 'YDYp 3×2,5', protection: 'B16', board: 'RG1', farthestM: 3, unrouted: 0 })
    expect(c.warnings).toEqual([])
    expect(r.cables).toEqual([expect.objectContaining({ cable: 'YDYp 3×2,5', totalM: 5 })])
    const groups = r.materials.map((m) => `${m.group}:${m.name}:${m.qty}`)
    expect(groups).toContain('przewody:YDYp 3×2,5:6')  // 5 m + 5% naddatku, w górę
    expect(groups).toContain('aparatura:Wyłącznik nadprądowy B16:1')
    expect(groups).toContain('robocizna:Wykonanie punktu elektrycznego – gniazdo:3')
    expect(groups).toContain('robocizna:Podłączenie obwodu w rozdzielnicy:1')
  })

  it('ostrzega o za dużym zabezpieczeniu i spadku napięcia', () => {
    const { p } = chain({ protection: 'B25', cable: 'YDYp 3×1,5', powerW: 3680 })
    const c = buildReport(p).circuits[0]!
    // 200·3680·3 / (56·1,5·230²) ≈ 0,5% – w limicie
    expect(c.dropPct).toBeCloseTo(0.5, 1)
    expect(c.warnings.join(' ')).toContain('za duże')
    const far = produce(p, (d) => {
      d.pages[PK]!.calibration = calibrationFromPoints({ x: 0, y: 0 }, { x: 1, y: 0 }, 1000)  // 1 pt = 1 m → 300 m
    })
    expect(buildReport(far).circuits[0]!.warnings.join(' ')).toContain('spadek napięcia')
  })

  it('punkt bez trasy i obwód bez rozdzielnicy', () => {
    const { p, circuitId } = chain()
    const p2 = produce(p, (d) => {
      delete d.elements.t1
      d.order = d.order.filter((id) => id !== 't1')
      const g = createSymbol('el.gn.1', PK, { x: 500, y: 0 })
      g.props.circuitId = circuitId
      addElements(d, [g])
    })
    const c = buildReport(p2).circuits[0]!
    expect(c.unrouted).toBe(1)
    expect(c.warnings.join(' ')).toContain('nie dochodzi do rozdzielnicy')
  })

  it('usunięcie obwodu zostawia punkty i trasy bez obwodu', () => {
    const { p, circuitId } = chain()
    const p2 = produce(p, (d) => deleteCircuit(d, circuitId))
    expect(p2.circuits).toEqual([])
    expect(Object.values(p2.elements).some((e) => (e.type === 'line' && e.circuitId) || (e.type === 'symbol' && e.props.circuitId))).toBe(false)
  })
})

describe('obwody – domyślne zapasy z Ustawień Werkora', () => {
  it('nowy projekt bierze zapas w puszce i przy rozdzielnicy z ustawień', async () => {
    const { createProject, USER_DEFAULTS_KEY } = await import('./factory')
    localStorage.setItem(USER_DEFAULTS_KEY, JSON.stringify({ endReserveCm: 15, boardReserveCm: 150 }))
    try {
      expect(createProject().settings).toMatchObject({ endReserveCm: 15, boardReserveCm: 150 })
    } finally {
      localStorage.removeItem(USER_DEFAULTS_KEY)
    }
  })
})

describe('bruzdy, peszel i korytka', () => {
  it('pod tynkiem: bruzda = poziom w ścianie + piony; w peszlu dodatkowo rura; natynkowo korytko bez bruzdy', () => {
    const { p } = chain()
    const mats = (q: typeof p) => Object.fromEntries(buildReport(q).materials.map((m) => [m.name, m.qty]))
    expect(mats(p)['Wykucie bruzdy']).toBe(3)
    expect(mats(p)['Rura karbowana (peszel) Ø20']).toBeUndefined()
    const conduit = produce(p, (d) => { d.settings.routeMethod = 'conduit'; d.settings.routeHeightCm = 250 })
    // bruzda: 3 m poziomo + jedno zejście 2,2 m na punkt (RG, G1, G2, G3) = 3 + 8,8 = 11,8 m – zejście do G1 wspólne dla dwóch tras
    expect(mats(conduit)['Wykucie bruzdy']).toBe(12)
    // peszel – osobny dla każdego przewodu: 3 m + 6 zejść × 2,2 m = 16,2 m + 5%
    expect(mats(conduit)['Rura karbowana (peszel) Ø20']).toBe(18)
    const surface = produce(p, (d) => {
      (d.elements.t2 as LineElement).method = 'surface'
    })
    expect(mats(surface)['Korytko instalacyjne']).toBe(2)  // 1 m + 5%, w górę
    expect(mats(surface)['Wykucie bruzdy']).toBe(2)
  })
})

describe('wspólne bruzdy', () => {
  it('dwie trasy w tej samej bruździe liczone raz, równoległa obok (dalej niż 5 cm) osobno', () => {
    const { p, circuitId } = chain()
    const extra = (id: string, y: number, x0: number, x1: number): LineElement => ({
      id, type: 'line', kind: 'route', page: PK, layerId: 'L-trasy', points: [{ x: x0, y }, { x: x1, y }],
      style: { color: '#000', width: 1, dash: 'solid' }, circuitId,
    })
    const bruzda = (q: typeof p) => buildReport(q).materials.find((m) => m.name === 'Wykucie bruzdy')!.qty
    expect(bruzda(p)).toBe(3)
    // druga trasa po tej samej prostej, częściowo pokrywająca się (x 50–350): dokłada tylko 0,5 m
    const same = produce(p, (d) => addElements(d, [extra('x1', 0, 50, 350)]))
    expect(bruzda(same)).toBe(4)  // 3,5 m → w górę 4
    expect(buildReport(same).materials.find((m) => m.name === 'Wykucie bruzdy')!.note).toContain('3,5 m')
    // 2 mm obok (0,2 pt) – ta sama bruzda; 50 cm obok (50 pt) – osobna
    expect(bruzda(produce(p, (d) => addElements(d, [extra('x2', 0.2, 0, 300)])))).toBe(3)
    expect(bruzda(produce(p, (d) => addElements(d, [extra('x3', 50, 0, 300)])))).toBe(6)
  })
})

describe('fazy', () => {
  it('nowe obwody 1-fazowe trafiają na najmniej obciążoną fazę, 3-fazowe na wszystkie', async () => {
    const { phaseLoads, balancePhases, phaseAsymmetryPct } = await import('./circuits')
    const p = produce(emptyProject(), (d) => {
      const a = addCircuit(d, 'power3')
      updateCircuit(d, a, { powerW: 9000 })
      addCircuit(d, 'sockets')
      addCircuit(d, 'sockets')
      addCircuit(d, 'lighting')
      addCircuit(d, 'lowvoltage')
    })
    expect(p.circuits.map((c) => c.phase ?? null)).toEqual([null, 'L1', 'L2', 'L3', null])
    const l = phaseLoads(p.circuits)
    expect(l).toMatchObject({ L1: 4500, L2: 4500, L3: 3300, unassigned: 0, assumed: true })
    expect(phaseAsymmetryPct(l)).toBe(27)
    // wyrównanie: 1500, 1500, 300 na trzy fazy po 3000 W z siły
    const plan = balancePhases(p.circuits)
    expect(Object.values(plan).sort()).toEqual(['L1', 'L2', 'L3'])
  })
})

describe('schemat rozdzielnicy', () => {
  it('kolumny wg różnicówek, moduły, obudowa i aparaty w zestawieniu', async () => {
    const { autoRcdGroups, boardColumns, boardModules, boardSettings, boardEnclosure, buildBoardDiagram } = await import('../reports/boardDiagram')
    let p = produce(emptyProject(), (d) => {
      addCircuit(d, 'lighting')
      addCircuit(d, 'sockets')
      addCircuit(d, 'sockets')
      addCircuit(d, 'power3')
      addCircuit(d, 'lowvoltage')
    })
    const plan = autoRcdGroups(p.circuits)
    p = produce(p, (d) => { for (const c of d.circuits) if (plan[c.id]) c.rcd = plan[c.id] })
    const cols = boardColumns(p.circuits)
    expect(cols.map((c) => `${c.circuit.label}:${c.rcd ?? '-'}`)).toEqual(['O2:RCD1', 'O3:RCD1', 'O4:RCD1', 'O1:-'])
    // MCB 1+1+3+1 = 6, RCD 4P = 4, FR 3P = 3, SPD = 4 → 17 modułów, obudowa 2×12
    expect(boardModules(cols, boardSettings(p.settings))).toBe(17)
    expect(boardEnclosure(17)).toEqual({ rows: 2, modules: 24 })
    const d = buildBoardDiagram(p)
    expect(d.prims.some((x) => x.k === 'text' && x.t === 'RCD1')).toBe(true)
    expect(d.prims.some((x) => x.k === 'text' && x.t === 'B16 3P')).toBe(true)
  })

  it('aparatura rozdzielnicy w materiałach', () => {
    const { p, circuitId } = chain()
    const p2 = produce(p, (d) => updateCircuit(d, circuitId, { rcd: 'RCD1' }))
    const names = buildReport(p2).materials.filter((m) => m.group === 'aparatura').map((m) => `${m.name}:${m.qty}`)
    expect(names).toEqual(['Wyłącznik nadprądowy B16:1', 'Wyłącznik różnicowoprądowy 4P 40A 30mA typ A:1', 'Rozłącznik izolacyjny 3P 63A:1', 'Ogranicznik przepięć T1+T2:1', 'Obudowa rozdzielnicy 2×12 modułów:1'])  // 12 modułów + 20% rezerwy
  })
})
