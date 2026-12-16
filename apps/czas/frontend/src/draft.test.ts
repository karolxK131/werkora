import { beforeEach, describe, expect, it } from 'vitest'
import { clearDraft, loadDraft, saveDraft } from './draft'

describe('szkic karty', () => {
  beforeEach(() => localStorage.clear())
  it('zapisuje, odczytuje i czyści', () => {
    expect(loadDraft('2026-11-23')).toBeNull()
    saveDraft('2026-11-23', { rows: {}, comment: 'x', version: 2, at: '2026-11-23T10:00:00Z' })
    expect(loadDraft('2026-11-23')?.comment).toBe('x')
    expect(loadDraft('2026-11-30')).toBeNull()
    clearDraft('2026-11-23')
    expect(loadDraft('2026-11-23')).toBeNull()
  })
  it('uszkodzony zapis nie psuje ekranu', () => {
    localStorage.setItem('czas-karta-szkic:2026-11-23', '{nie json')
    expect(loadDraft('2026-11-23')).toBeNull()
  })
})
