import { describe, expect, it } from 'vitest'
import { allCategories, allSymbols, getSymbol, searchSymbols } from './library'

describe('biblioteka symboli', () => {
  it('zawiera wymagane grupy symboli', () => {
    const names = allSymbols().map((s) => s.name.toLowerCase())
    for (const want of ['gniazdo pojedyncze', 'gniazdo podwójne', 'gniazdo potrójne', 'siłowe', 'łącznik jednobiegunowy', 'schodowy', 'krzyżowy', 'wypust oświetleniowy', 'oprawa', 'rozdzielnica', 'punkt zasilania', 'czujnik', 'wentylator'])
      expect(names.some((n) => n.includes(want)), want).toBe(true)
    expect(allSymbols().length).toBeGreaterThanOrEqual(40)
  })

  it('każdy symbol ma znaną kategorię, poprawne granice i niepusty rysunek', () => {
    const cats = new Set(allCategories().map((c) => c.id))
    for (const s of allSymbols()) {
      expect(cats.has(s.category), s.id).toBe(true)
      expect(s.body.length, s.id).toBeGreaterThan(0)
      const [x0, y0, x1, y1] = s.bounds
      expect(x1 > x0 && y1 > y0, s.id).toBe(true)
      if (s.wall) expect(y1, `${s.id}: symbol ścienny nie może wychodzić za ścianę`).toBeLessThanOrEqual(0.3)
      for (const p of s.body) if (p.k === 'path') expect(p.d, s.id).toMatch(/^M[-\d]/)
    }
  })

  it('wyszukiwanie ignoruje polskie znaki i wielkość liter', () => {
    expect(searchSymbols('lacznik schodowy').map((s) => s.id)).toContain('el.l.sch')
    expect(searchSymbols('GNIAZDO podwójne').map((s) => s.id)).toContain('el.gn.2')
    expect(searchSymbols('rj45').map((s) => s.id)).toContain('el.t.lan')
    expect(searchSymbols('xyz-nie-ma')).toHaveLength(0)
  })

  it('getSymbol zwraca definicję po id', () => {
    expect(getSymbol('el.gn.1')?.countAs).toBe('outlet')
  })
})
