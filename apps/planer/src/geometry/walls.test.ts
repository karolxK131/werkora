import { describe, expect, it } from 'vitest'
import { apply, rotate } from './matrix'
import { edgesOf, nearestWall, nearestWallOf, SegmentIndex, wallRotation } from './walls'

/** kierunek „do pomieszczenia” symbolu ściennego po obrocie: obraz wektora (0,−1) */
const facing = (deg: number) => apply(rotate(deg), { x: 0, y: -1 })

describe('ściany – przyciąganie i obrót symboli', () => {
  const room = edgesOf([{ x: 0, y: 0 }, { x: 100, y: 0 }, { x: 100, y: 80 }, { x: 0, y: 80 }], true)

  it('symbol przy każdej ścianie pomieszczenia jest skierowany do środka', () => {
    const cases = [
      { p: { x: 50, y: 4 }, rot: 180, at: { x: 50, y: 0 } }, // górna ściana – do środka = w dół
      { p: { x: 50, y: 76 }, rot: 0, at: { x: 50, y: 80 } }, // dolna – w górę
      { p: { x: 4, y: 40 }, rot: 90, at: { x: 0, y: 40 } }, // lewa – w prawo
      { p: { x: 96, y: 40 }, rot: 270, at: { x: 100, y: 40 } }, // prawa – w lewo
    ]
    for (const c of cases) {
      const hit = nearestWall(c.p, room, 10)!
      expect(hit.p.x).toBeCloseTo(c.at.x)
      expect(hit.p.y).toBeCloseTo(c.at.y)
      expect(hit.rotation).toBe(c.rot)
      const f = facing(hit.rotation)
      // kierunek symbolu wskazuje na kursor
      expect(f.x * (c.p.x - hit.p.x) + f.y * (c.p.y - hit.p.y)).toBeGreaterThan(0)
    }
  })

  it('poza zasięgiem – brak przyciągnięcia', () => {
    expect(nearestWall({ x: 50, y: 40 }, room, 10)).toBeNull()
  })

  it('ściana ukośna – obrót prostopadły do ściany, po stronie kursora', () => {
    const s = { a: { x: 0, y: 0 }, b: { x: 100, y: 100 } }
    const r1 = wallRotation(s, { x: 60, y: 40 }) // nad ścianą (prawa-górna strona)
    const r2 = wallRotation(s, { x: 40, y: 60 })
    expect(Math.abs(r1 - r2)).toBe(180)
    const f = facing(r1)
    expect(f.x).toBeCloseTo(Math.SQRT1_2)
    expect(f.y).toBeCloseTo(-Math.SQRT1_2)
  })

  it('drobne odchylenie od pionu/poziomu (PDF) zaokrągla do 90°', () => {
    expect(wallRotation({ a: { x: 0, y: 0 }, b: { x: 100, y: 0.8 } }, { x: 50, y: 20 })).toBe(180)
  })

  it('symbol można przesunąć na drugą stronę ściany (side ≠ punkt)', () => {
    const wall = [{ a: { x: 0, y: 50 }, b: { x: 100, y: 50 } }]
    expect(nearestWall({ x: 30, y: 50.5 }, wall, 5, { x: 30, y: 45 })!.rotation).toBe(0)
    expect(nearestWall({ x: 30, y: 50.5 }, wall, 5, { x: 30, y: 55 })!.rotation).toBe(180)
  })

  it('indeks kubełkowy zwraca odcinki w pobliżu', () => {
    const segs = [{ a: { x: 0, y: 0 }, b: { x: 500, y: 0 } }, { a: { x: 1000, y: 1000 }, b: { x: 1010, y: 1000 } }]
    const idx = new SegmentIndex(segs)
    expect(idx.near({ x: 250, y: 5 }, 10)).toEqual([segs[0]])
    expect(idx.near({ x: 1005, y: 1003 }, 10)).toEqual([segs[1]])
  })

  it('lico ze stroną pomieszczenia: symbol patrzy do pomieszczenia, nawet gdy kursor jest w murze', () => {
    const seg = { a: { x: 0, y: 100 }, b: { x: 200, y: 100 }, room: { x: 0, y: 1 } }
    const hit = nearestWallOf({ x: 50, y: 97 }, [{ seg, tol: 10 }])!
    expect(hit.p).toEqual({ x: 50, y: 100 })
    expect(hit.rotation).toBe(180)
  })

  it('każde lico ma własny promień: niepewne przyciąga tylko z bliska', () => {
    const strong = { a: { x: 0, y: 100 }, b: { x: 200, y: 100 }, room: { x: 0, y: -1 } }
    const weak = { a: { x: 0, y: 60 }, b: { x: 200, y: 60 } }
    expect(nearestWallOf({ x: 50, y: 70 }, [{ seg: strong, tol: 40 }, { seg: weak, tol: 5 }])!.seg).toBe(strong)
    expect(nearestWallOf({ x: 50, y: 63 }, [{ seg: strong, tol: 40 }, { seg: weak, tol: 5 }])!.seg).toBe(weak)
  })
})
