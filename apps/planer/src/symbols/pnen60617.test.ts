import { describe, expect, it } from 'vitest'
import { allCategories, getSymbol, searchSymbols } from './library'
import { PNEN_CATEGORIES, PNEN_SYMBOLS } from './pnen60617'

/** Punkty końcowe i kontrolne ścieżki (M/L/C/S/A) – przybliżenie obrysu do sprawdzenia granic. */
function pathPoints(d: string): [number, number][] {
  const out: [number, number][] = []
  for (const m of d.matchAll(/([MLCSA])([^MLCSAZ]*)/g)) {
    const n = m[2]!.trim().split(/[\s,]+/).filter(Boolean).map(Number)
    if (m[1] === 'A') for (let i = 0; i + 6 < n.length + 1; i += 7) out.push([n[i + 5]!, n[i + 6]!])
    else for (let i = 0; i + 1 < n.length; i += 2) out.push([n[i]!, n[i + 1]!])
  }
  return out
}

describe('symbole PN-EN 60617', () => {
  it('są zarejestrowane w bibliotece w osobnych grupach', () => {
    const cats = allCategories().map((c) => c.id)
    for (const c of PNEN_CATEGORIES) expect(cats).toContain(c.id)
    expect(PNEN_SYMBOLS.length).toBeGreaterThanOrEqual(70)
    for (const s of PNEN_SYMBOLS) {
      expect(getSymbol(s.id), s.id).toBe(s)
      expect(s.id.startsWith('pn.'), s.id).toBe(true)
      expect(s.category.startsWith('pn-'), s.id).toBe(true)
    }
  })

  it('rysunek mieści się w granicach symbolu (zaznaczanie)', () => {
    for (const s of PNEN_SYMBOLS) {
      const [x0, y0, x1, y1] = s.bounds
      for (const p of s.body) {
        if (p.k !== 'path') continue
        for (const [x, y] of pathPoints(p.d)) {
          expect(x >= x0 - 0.35 && x <= x1 + 0.35 && y >= y0 - 0.35 && y <= y1 + 0.35, `${s.id}: punkt (${x}, ${y}) poza ${s.bounds}`).toBe(true)
        }
      }
    }
  })

  it('najważniejsze symbole z tablicy są dostępne z wyszukiwarki', () => {
    for (const q of ['wyłącznik nadprądowy', 'rozłącznik', 'bezpiecznik', 'ogranicznik przepięć', 'uziemienie', 'przewód pe', 'lampa sodowa', 'projektor', 'grzejnik', 'pralka', 'licznik energii', 'amperomierz', 'transformator', 'silnik', 'falownik', 'dioda led', 'łącznik pociągany', 'gniazdo transformator'])
      expect(searchSymbols(q).some((s) => s.id.startsWith('pn.')), q).toBe(true)
    expect(searchSymbols('pn-en 60617').length).toBe(PNEN_SYMBOLS.length)
  })
})
