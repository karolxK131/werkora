import { describe, expect, it } from 'vitest'
import { addDays, fmtMin, mondayOf, previewMinutes, rowsBody } from './timesheet'

const row = (start: string | null, end: string | null, brk = 0, day_type = 'work' as const) => ({
  work_date: '2026-11-23', day_type, start_time: start, end_time: end, break_minutes: brk, comment: null,
})

describe('timesheet helpers', () => {
  it('liczy podgląd czasu dnia jak serwer (T-01, T-02)', () => {
    expect(previewMinutes(row('07:00', '16:00', 30))).toBe(510)
    expect(previewMinutes(row('22:00', '06:00'))).toBe(480)
    expect(previewMinutes(row('07:00', null))).toBeNull()
    expect(previewMinutes(row('07:00', '07:30', 30))).toBeNull()
    expect(previewMinutes({ ...row(null, null), day_type: 'sick' })).toBe(0)
  })

  it('daty tygodnia bez przesunięć strefy', () => {
    expect(mondayOf('2026-11-29')).toBe('2026-11-23')
    expect(mondayOf('2026-11-23')).toBe('2026-11-23')
    expect(addDays('2026-10-24', 2)).toBe('2026-10-26')
    expect(fmtMin(510)).toBe('8:30 h')
  })

  it('dni nieobecności wysyła bez godzin', () => {
    const body = rowsBody({ '2026-11-23': { ...row('07:00', '15:00', 10), day_type: 'sick' } })
    expect(body[0]).toMatchObject({ start_time: null, end_time: null, break_minutes: 0 })
  })
})
