import { describe, expect, it } from 'vitest'
import { produce } from 'immer'
import { buildReport } from './summary'
import { reportToCsv } from './csv'
import { PK, sampleProject } from '../test/fixtures'
import { addElements, deleteElements } from '../commands/elements'

describe('zestawienia', () => {
  const p = sampleProject()
  const r = buildReport(p)

  it('liczy punkty wg kategorii i modułów', () => {
    expect(r.totalPoints).toBe(6)
    const cat = Object.fromEntries(r.categories.map((c) => [c.category, c]))
    expect(cat.outlet).toMatchObject({ points: 3, modules: 4 }) // gniazdo podwójne = 2 moduły
    expect(cat.switch!.points).toBe(1)
    expect(cat.light!.points).toBe(1)
    expect(cat.board!.points).toBe(1)
  })

  it('liczy punkty wg typów i pomieszczeń', () => {
    expect(r.types.find((t) => t.symbolId === 'el.gn.1')!.count).toBe(2)
    const kuchnia = r.rooms.find((x) => x.room === 'Kuchnia')!
    expect(kuchnia.counts.outlet).toBe(2)
    expect(r.rooms.find((x) => x.room === 'Salon')!.total).toBe(3)
    expect(r.rooms[r.rooms.length - 1]!.room).toBe('(bez pomieszczenia)')
  })

  it('zestawienie obwodów i długości tras z zapasem', () => {
    const o1 = r.circuits.find((c) => c.label === 'O1')!
    expect(o1.points).toBe(3)
    expect(o1.routeLengthM).toBeCloseTo(1.5 + 1.4, 6)
    expect(o1.accuracy).toBe('calibrated')
    const r1 = r.routes.find((x) => x.id === 'r1')!
    expect(r1).toMatchObject({ lengthM: 1, reserveM: 0.5, totalM: 1.5 })
  })

  it('trasy na stronach bez skali nie mają długości i generują ostrzeżenie', () => {
    const r4 = r.routes.find((x) => x.id === 'r4')!
    expect(r4.lengthM).toBeNull()
    expect(r.cables.find((c) => c.cable === 'YDYp 5×4')!.totalM).toBeNull()
    expect(r.warnings.join(' ')).toContain('bez skali')
  })

  it('zakres strony i aktualizacja po zmianie projektu', () => {
    expect(buildReport(p, { page: PK }).totalPoints).toBe(5)
    const id = Object.values(p.elements).find((e) => e.type === 'symbol' && e.symbolId === 'el.gn.2')!.id
    const p2 = produce(p, (d) => deleteElements(d, [id]))
    expect(buildReport(p2).categories.find((c) => c.category === 'outlet')).toMatchObject({ points: 2, modules: 2 })
  })

  it('CSV: BOM, separator ;, przecinek dziesiętny, polskie znaki', () => {
    const csv = reportToCsv(r, 'Dom; parter')
    expect(csv.startsWith('﻿')).toBe(true)
    expect(csv).toContain('"Dom; parter"')
    expect(csv).toContain('Gniazdo podwójne z uziemieniem;1;2')
    expect(csv).toContain('O1;;;;;3;2,9;dokładny;YDYp 3×2,5;;;')
    expect(csv).toContain('Łączniki')
  })
})

describe('piony, zapasy i materiały', () => {
  // strona PK: 1 pt = 10 mm; trasa 100 pt = 1 m od gniazda (30 cm) do łącznika (110 cm) pod stropem (250 cm)
  function projectWithLinkedRoute(over: Partial<import('../model/types').ProjectSettings> = {}, routeHeightCm?: number) {
    const base = sampleProject()
    return produce(base, (d) => {
      Object.assign(d.settings, over)
      const ids = Object.values(d.elements)
      const g = ids.find((e) => e.type === 'symbol' && e.symbolId === 'el.gn.1')!
      const s = ids.find((e) => e.type === 'symbol' && e.symbolId === 'el.l.1')!
      addElements(d, [{ id: 'rv', type: 'line', kind: 'route', page: PK, layerId: 'L-trasy', points: [{ x: 0, y: 500 }, { x: 100, y: 500 }], style: { color: '#000', width: 1, dash: 'solid' }, cableType: 'YDY 3×1,5', fromElementId: g.id, toElementId: s.id, routeHeightCm }])
    })
  }

  it('dolicza piony z wysokości montażu i zapas na podłączonych końcach', () => {
    const r = buildReport(projectWithLinkedRoute({ routeHeightCm: 250, endReserveCm: 20 })).routes.find((x) => x.id === 'rv')!
    // piony: (250-30) + (250-110) = 360 cm; zapas 2 × 20 cm
    expect(r).toMatchObject({ lengthM: 1, verticalM: 3.6, reserveM: 0.4, totalM: 5 })
  })

  it('trasa w posadzce (wysokość z trasy nadpisuje ustawienia projektu)', () => {
    const r = buildReport(projectWithLinkedRoute({ endReserveCm: 0 }, 0)).routes.find((x) => x.id === 'rv')!
    expect(r).toMatchObject({ verticalM: 1.4, reserveM: 0, totalM: 2.4 })
  })

  it('materiały: przewód z naddatkiem w górę do pełnego metra, puszki wg modułów, osprzęt', () => {
    const rep = buildReport(projectWithLinkedRoute({ endReserveCm: 20, cableWastePercent: 10 }))
    const cable = rep.materials.find((m) => m.name === 'YDY 3×1,5')!
    expect(cable).toMatchObject({ unit: 'm', qty: 6 }) // 5 m × 1,1 = 5,5 → 6
    const r4 = rep.materials.find((m) => m.name === 'YDYp 5×4')!
    expect(r4.qty).toBeNull()
    // gniazda: 2 + 1 + 1 modułów, łącznik 1 → 5 puszek (oprawa i rozdzielnica bez puszki)
    expect(rep.materials.find((m) => m.group === 'puszki')!.qty).toBe(5)
    expect(rep.materials.filter((m) => m.group === 'osprzęt').reduce((s, m) => s + (m.qty ?? 0), 0)).toBe(6)
  })

  it('ostrzega o punktach bez wysokości montażu', () => {
    const p = produce(projectWithLinkedRoute(), (d) => {
      const s = Object.values(d.elements).find((e) => e.type === 'symbol' && e.symbolId === 'el.l.1')!
      if (s.type === 'symbol') delete s.props.mountingHeightCm
    })
    const rep = buildReport(p)
    expect(rep.routes.find((x) => x.id === 'rv')!.verticalM).toBe(2.2)
    expect(rep.warnings.join(' ')).toMatch(/bez wysokości montażu/)
  })

  it('powierzchnia pomieszczeń z obrysów (skala strony)', () => {
    const p = produce(sampleProject(), (d) => {
      const kuchnia = d.rooms.find((r) => r.name === 'Kuchnia')!
      // 300 × 200 pt przy 10 mm/pt = 3 × 2 m = 6 m²
      addElements(d, [{ id: 'room1', type: 'room', page: PK, layerId: 'L-pomieszczenia', roomId: kuchnia.id, points: [{ x: 600, y: 600 }, { x: 900, y: 600 }, { x: 900, y: 800 }, { x: 600, y: 800 }] }])
    })
    const k = buildReport(p).rooms.find((x) => x.room === 'Kuchnia')!
    expect(k.areaM2).toBe(6)
    expect(k.areaAccuracy).toBe('calibrated')
  })
})
