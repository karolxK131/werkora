import { describe, expect, it } from 'vitest'
import { hm, monthLabel, previousMonth, shiftMonth } from './records'

describe('records', () => {
  it('formats months', () => {
    expect(monthLabel('2026-10')).toBe('październik 2026')
    expect(monthLabel('2026-01-01')).toBe('styczeń 2026')
    expect(shiftMonth('2026-01', -1)).toBe('2025-12')
    expect(shiftMonth('2026-12', 1)).toBe('2027-01')
    expect(previousMonth(new Date(2026, 0, 15))).toBe('2025-12')
  })
  it('formats minutes', () => {
    expect(hm(510)).toBe('8:30')
    expect(hm(0)).toBe('0:00')
    expect(hm(null)).toBe('–')
  })
})
