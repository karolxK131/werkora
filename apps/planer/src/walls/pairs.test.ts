import { describe, expect, it } from 'vitest'
import { pairFaces, type FaceCandidate } from './pairs'

const opt = { dmin: 1.2, dmax: 40, minOverlap: 6 }
const h = (x0: number, x1: number, y: number, extra: Partial<FaceCandidate> = {}): FaceCandidate => ({ a: { x: x0, y }, b: { x: x1, y }, ...extra })
const v = (x: number, y0: number, y1: number, extra: Partial<FaceCandidate> = {}): FaceCandidate => ({ a: { x, y: y0 }, b: { x, y: y1 }, ...extra })

describe('ściana = pas między dwoma licami', () => {
  it('dwa grube kontury 14 pt od siebie: oba lica, pomieszczenie na zewnątrz pasa, lico na krawędzi kreski', () => {
    const f = pairFaces([h(0, 200, 100, { width: 1.4 }), h(0, 200, 114, { width: 1.4 })], opt)
    expect(f).toHaveLength(2)
    const top = f.find((x) => x.a.y < 107)!
    const bottom = f.find((x) => x.a.y > 107)!
    expect(top.a.y).toBeCloseTo(99.3, 5)
    expect(top.room!.y).toBe(-1)
    expect(bottom.a.y).toBeCloseTo(114.7, 5)
    expect(bottom.room!.y).toBe(1)
    expect(Math.abs(top.b.x - top.a.x)).toBeCloseTo(200, 5)
  })

  it('pojedyncza linia, mebel szerszy niż ściana i kreski bliżej niż najcieńsza ściana nie są ścianami', () => {
    expect(pairFaces([h(0, 200, 100)], opt)).toEqual([])
    // kanapa 90 cm w 1:50 ≈ 51 pt
    expect(pairFaces([h(0, 120, 100), h(0, 120, 151)], opt)).toEqual([])
    // dwie strony jednej kreski 0,5 pt
    expect(pairFaces([h(0, 120, 100), h(0, 120, 100.5)], opt)).toEqual([])
  })

  it('lico zostaje tylko tam, gdzie naprzeciw jest drugie lico (okno w ścianie przerywa pas)', () => {
    // dolne lico ciągłe 0..300, górne przerwane oknem 100..200
    const f = pairFaces([h(0, 300, 114), h(0, 100, 100), h(200, 300, 100)], opt)
    const long = f.filter((x) => Math.abs(x.a.y - 114) < 0.1)
    // część dolnego lica naprzeciw okna (z zapasem pół grubości przy narożnikach) odpada
    expect(long).toHaveLength(2)
    expect(Math.max(...long.map((x) => Math.min(x.a.x, x.b.x)))).toBeGreaterThan(190)
    expect(Math.min(...long.map((x) => Math.max(x.a.x, x.b.x)))).toBeLessThan(110)
  })

  it('wąski korytarz: lico ma partnera po obu stronach – wygrywa własna ściana', () => {
    // ściana A: 0..14, korytarz 14..44 (30 pt < dmax), ściana B: 44..58
    const f = pairFaces([v(0, 0, 300), v(14, 0, 300), v(44, 0, 300), v(58, 0, 300)], opt)
    const at = (x: number) => f.find((s) => Math.abs(s.a.x - x) < 0.1)
    expect(at(14)!.room!.x).toBe(1)
    expect(at(44)!.room!.x).toBe(-1)
    expect(at(0)!.room!.x).toBe(-1)
    expect(at(58)!.room!.x).toBe(1)
  })

  it('krawędzie wypełnień znają stronę materiału: przerwa między dwiema ścianami nie jest ścianą', () => {
    // dwie wypełnione ściany (wnętrze: górna y<100, dolna y>120) – między nimi pusto
    const f = pairFaces([h(0, 200, 100, { inward: { x: 0, y: -1 } }), h(0, 200, 120, { inward: { x: 0, y: 1 } })], opt)
    expect(f).toEqual([])
    const g = pairFaces([h(0, 200, 100, { inward: { x: 0, y: 1 } }), h(0, 200, 120, { inward: { x: 0, y: -1 } })], opt)
    expect(g).toHaveLength(2)
  })

  it('środkowa kreska ściany warstwowej nie jest licem', () => {
    const f = pairFaces([h(0, 200, 100), h(0, 200, 110), h(0, 200, 120)], opt)
    expect(f.some((x) => Math.abs(x.a.y - 110) < 0.1)).toBe(false)
    expect(f).toHaveLength(2)
  })

  it('lekko ukośne lica (zdjęcie) też tworzą parę', () => {
    const f = pairFaces([{ a: { x: 0, y: 100 }, b: { x: 300, y: 108 } }, { a: { x: 0, y: 120 }, b: { x: 300, y: 128 } }], { ...opt, angleTol: 0.06 })
    expect(f).toHaveLength(2)
  })
})
