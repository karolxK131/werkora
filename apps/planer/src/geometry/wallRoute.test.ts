import { describe, expect, it } from 'vitest'
import { routeAlongWalls } from './wallRoute'
import { edgesOf } from './walls'
import { polylineLength } from './measure'

const rect = (x0: number, y0: number, x1: number, y1: number) => edgesOf([{ x: x0, y: y0 }, { x: x1, y: y0 }, { x: x1, y: y1 }, { x: x0, y: y1 }], true)

describe('trasa po ścianach', () => {
  it('w jednym pomieszczeniu idzie po ścianach przez narożniki, krótszą stroną', () => {
    const walls = rect(0, 0, 100, 60)
    const path = routeAlongWalls({ x: 0, y: 10 }, { x: 100, y: 20 }, walls, { attachTol: 5, jumpTol: 10 })!
    expect(path).toEqual([{ x: 0, y: 10 }, { x: 0, y: 0 }, { x: 100, y: 0 }, { x: 100, y: 20 }])
    expect(polylineLength(path)).toBeCloseTo(130, 6)
  })

  it('punkt kawałek od ściany dochodzi do niej prostopadle', () => {
    const path = routeAlongWalls({ x: 2, y: 30 }, { x: 50, y: 58 }, rect(0, 0, 100, 60), { attachTol: 5, jumpTol: 10 })!
    expect(path[0]).toEqual({ x: 2, y: 30 })
    expect(path[1]).toEqual({ x: 0, y: 30 })
    expect(path[path.length - 1]).toEqual({ x: 50, y: 58 })
  })

  it('do drugiego pomieszczenia przechodzi przez ścianę w otworze drzwi (przeskok przy ościeżnicy)', () => {
    // dwa pokoje, ściana działowa grubości 4 między x = 100 a 104, otwór drzwi y 20–40
    const walls = [
      ...rect(0, 0, 204, 60),
      { a: { x: 100, y: 0 }, b: { x: 100, y: 20 } }, { a: { x: 100, y: 40 }, b: { x: 100, y: 60 } },
      { a: { x: 104, y: 0 }, b: { x: 104, y: 20 } }, { a: { x: 104, y: 40 }, b: { x: 104, y: 60 } },
    ]
    const path = routeAlongWalls({ x: 50, y: 60 }, { x: 150, y: 60 }, walls, { attachTol: 5, jumpTol: 8 })!
    expect(path).not.toBeNull()
    // po dolnej ścianie (wspólne lico zewnętrzne) – 100
    expect(polylineLength(path)).toBeCloseTo(100, 6)
  })

  it('obrysy dwóch pomieszczeń bez wspólnego lica: przeskok przez grubość ściany', () => {
    const walls = [...rect(0, 0, 100, 60), ...rect(104, 0, 204, 60)]
    const path = routeAlongWalls({ x: 50, y: 60 }, { x: 150, y: 60 }, walls, { attachTol: 5, jumpTol: 8 })!
    expect(polylineLength(path)).toBeCloseTo(100, 6)  // po licach obu pokoi i przez szczelinę 4
    expect(routeAlongWalls({ x: 50, y: 60 }, { x: 150, y: 60 }, walls, { attachTol: 5, jumpTol: 3 })).toBeNull()
  })

  it('bez ściany w pobliżu – brak drogi', () => {
    expect(routeAlongWalls({ x: 50, y: 30 }, { x: 60, y: 30 }, rect(0, 0, 100, 60), { attachTol: 5, jumpTol: 10 })).toBeNull()
  })
})
