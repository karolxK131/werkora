import { describe, expect, it } from 'vitest'
import { fmtPerM2, rememberProject } from './api'
import { mergePartial } from './pages/ProjectEditor'

const project = (rev: number, sections: any[], res: any[]) => ({
  id: 7,
  rev,
  sections,
  calculation: { net: '100.00', sections: res },
})

describe('odpowiedź częściowa projektu', () => {
  it('podmienia tylko zmienioną sekcję i bierze sumy z odpowiedzi', () => {
    const old = project(1, [{ id: 1, name: 'A' }, { id: 2, name: 'B' }], [{ id: '1', value: '10' }, { id: '2', value: '90' }])
    const part = { id: 7, rev: 2, partial: true, sections: [{ id: 2, name: 'B2' }], calculation: { net: '120.00', sections: [{ id: '2', value: '110' }] } }
    const merged = mergePartial(old, part)
    expect(merged.partial).toBeUndefined()
    expect(merged.rev).toBe(2)
    expect(merged.sections.map((s: any) => s.name)).toEqual(['A', 'B2'])
    expect(merged.calculation.net).toBe('120.00')
    expect(merged.calculation.sections.map((s: any) => s.value)).toEqual(['10', '110'])
  })

  it('bez bazy w pamięci zwraca null (trzeba pobrać projekt)', () => {
    expect(mergePartial(null, { id: 7, partial: true, sections: [], calculation: { sections: [] } })).toBeNull()
  })

  it('pełna odpowiedź przechodzi bez zmian', () => {
    const full = project(3, [], [])
    expect(mergePartial(project(1, [], []), full)).toBe(full)
  })
})

describe('pomocnicze', () => {
  it('netto na m² bez powierzchni to myślnik', () => {
    expect(fmtPerM2('1000', null)).toBe('–')
    expect(fmtPerM2('1000', '0')).toBe('–')
    expect(fmtPerM2('1000', '50')).toContain('20')
  })

  it('zapamiętuje tylko pełne stany projektu', () => {
    expect(() => rememberProject({ id: 1 })).not.toThrow()
    expect(() => rememberProject(project(1, [], []))).not.toThrow()
  })
})
