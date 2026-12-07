import { describe, expect, it } from 'vitest'
import { produce } from 'immer'
import { buildReport } from './summary'
import { reportToCsv } from './csv'
import { PK, sampleProject } from '../test/fixtures'
import { deleteElements } from '../commands/elements'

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
    expect(csv).toContain('O1;;3;2,9;dokładny;YDYp 3×2,5')
    expect(csv).toContain('Łączniki')
  })
})
