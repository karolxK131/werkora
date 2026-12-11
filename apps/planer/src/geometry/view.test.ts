import { describe, expect, it } from 'vitest'
import { fitView, pageToView, rotateViewBy, viewToPage, visiblePageRect, zoomAt, type ViewRotation } from './view'

const page = { width: 1190.55, height: 841.89 }
const rotations: ViewRotation[] = [0, 90, 180, 270]
const zooms = [0.25, 1, 4, 16]

describe('przeliczanie współrzędnych widoku', () => {
  for (const rotation of rotations)
    for (const zoom of zooms)
      it(`round-trip strona -> widok -> strona (obrót ${rotation}, zoom ${zoom})`, () => {
        const view = { zoom, rotation, panX: 37.5, panY: -12.25 }
        for (const p of [{ x: 0, y: 0 }, { x: 100.123, y: 700.5 }, { x: page.width, y: page.height }]) {
          const back = viewToPage(view, page, pageToView(view, page, p))
          expect(back.x).toBeCloseTo(p.x, 9)
          expect(back.y).toBeCloseTo(p.y, 9)
        }
      })

  it('obrót 90° stawia lewy górny róg strony w prawym górnym rogu', () => {
    const v = { zoom: 1, rotation: 90 as const, panX: 0, panY: 0 }
    expect(pageToView(v, page, { x: 0, y: 0 })).toEqual({ x: page.height, y: 0 })
    expect(pageToView(v, page, { x: 0, y: page.height })).toEqual({ x: 0, y: 0 })
  })

  it('dopasowanie do okna mieści całą stronę i ją centruje', () => {
    const vp = { width: 1000, height: 800 }
    for (const r of rotations) {
      const v = fitView(page, vp, r)
      const rect = visiblePageRect(v, page, vp)!
      expect(rect.width).toBeCloseTo(page.width, 6)
      expect(rect.height).toBeCloseTo(page.height, 6)
    }
  })

  it('zoom do kursora zachowuje punkt pod kursorem', () => {
    for (const rotation of rotations) {
      const v = { zoom: 1, rotation, panX: 10, panY: 20 }
      const anchor = { x: 333, y: 222 }
      const before = viewToPage(v, page, anchor)
      const after = viewToPage(zoomAt(v, page, 7.3, anchor), page, anchor)
      expect(after.x).toBeCloseTo(before.x, 9)
      expect(after.y).toBeCloseTo(before.y, 9)
    }
  })

  it('obrót widoku zachowuje punkt w środku okna', () => {
    const vp = { width: 900, height: 700 }
    const v = { zoom: 2, rotation: 0 as const, panX: -100, panY: -50 }
    const c = { x: 450, y: 350 }
    const before = viewToPage(v, page, c)
    const r = rotateViewBy(v, page, vp, 90)
    expect(r.rotation).toBe(90)
    const after = viewToPage(r, page, c)
    expect(after.x).toBeCloseTo(before.x, 9)
    expect(after.y).toBeCloseTo(before.y, 9)
    expect(rotateViewBy(v, page, vp, -90).rotation).toBe(270)
  })
})
