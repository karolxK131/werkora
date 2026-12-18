import { describe, expect, it } from 'vitest'
import { extractSegments, pickWallSegments, type OpCodes, type StyledSegment } from './vectorSegments'

const OPS: OpCodes = { save: 10, restore: 11, transform: 12, constructPath: 91, paintFormXObjectBegin: 74, paintFormXObjectEnd: 75, setLineWidth: 2, setDash: 3, fill: [22] }
// strona A4 pionowa: przestrzeń użytkownika PDF (Y w górę) -> strona (Y w dół)
const TO_PAGE = [1, 0, 0, -1, 0, 842] as const

describe('linie wektorowe z PDF', () => {
  it('prostokąt (lico ściany) z transformacją i zamknięciem ścieżki', () => {
    const rect = new Float32Array([0, 100, 100, 1, 300, 100, 1, 300, 300, 1, 100, 300, 4])
    const segs = extractSegments([OPS.save, OPS.transform, OPS.constructPath, OPS.restore], [null, [0.5, 0, 0, 0.5, 0, 0], [22, [rect], null], null], TO_PAGE, OPS)
    expect(segs).toHaveLength(4)
    expect(segs[0]).toMatchObject({ a: { x: 50, y: 792 }, b: { x: 150, y: 792 }, width: 0 })
    expect(segs[3]).toMatchObject({ a: { x: 50, y: 692 }, b: { x: 50, y: 792 } })
    // krawędzie wypełnienia wiedzą, gdzie jest wnętrze (materiał ściany): górna krawędź – wnętrze niżej
    expect(segs[0]!.inward!.y).toBeCloseTo(-1)
    expect(segs[3]!.inward!.x).toBeCloseTo(1)
  })

  it('pomija krótkie odcinki i krzywe, przywraca macierz po restore', () => {
    const path = new Float32Array([0, 0, 0, 1, 3, 0, 2, 10, 10, 20, 20, 30, 0, 1, 30, 50])
    const segs = extractSegments([OPS.save, OPS.transform, OPS.restore, OPS.constructPath], [null, [2, 0, 0, 2, 0, 0], null, [20, [path], null]], TO_PAGE, OPS)
    expect(segs).toMatchObject([{ a: { x: 30, y: 842 }, b: { x: 30, y: 792 } }])
  })

  it('formularze XObject z własną macierzą', () => {
    const path = new Float32Array([0, 0, 0, 1, 50, 0])
    const segs = extractSegments([OPS.paintFormXObjectBegin, OPS.constructPath, OPS.paintFormXObjectEnd, OPS.constructPath], [[[1, 0, 0, 1, 10, 20], null], [20, [path], null], null, [20, [path], null]], TO_PAGE, OPS)
    expect(segs[0]).toMatchObject({ a: { x: 10, y: 822 }, b: { x: 60, y: 822 } })
    expect(segs[1]).toMatchObject({ a: { x: 0, y: 842 }, b: { x: 50, y: 842 } })
  })

  it('grubość i przerywanie kreski z transformacji i stanu grafiki', () => {
    const path = new Float32Array([0, 0, 0, 1, 50, 0])
    const segs = extractSegments(
      [OPS.setLineWidth!, OPS.transform, OPS.constructPath, OPS.setDash!, OPS.constructPath],
      [[0.5], [2, 0, 0, 2, 0, 0], [20, [path], null], [[3, 2], 0], [20, [path], null]],
      TO_PAGE,
      OPS,
    )
    expect(segs.map((s) => [s.width, s.dashed])).toEqual([[1, false], [1, true]])
  })

  it('ściany = kreski wyraźnie grubsze od najczęstszej, bez przerywanych; wypełnienia też', () => {
    const seg = (x: number, width: number, dashed = false, len = 100): StyledSegment => ({ a: { x, y: 0 }, b: { x, y: len }, width, dashed })
    const segs = [seg(0, 0.24, false, 5000), seg(1, 0.48), seg(2, 1.44), seg(3, 1.44, true), seg(4, 0)]
    expect(pickWallSegments(segs).map((s) => s.a.x)).toEqual([2, 4])
    // rysunek bez osobnej grubej kreski – brak ścian z wektorów
    expect(pickWallSegments([seg(0, 0.5, false, 1000), seg(1, 0.6)])).toEqual([])
  })
})
