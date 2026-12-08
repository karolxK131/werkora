// Miesiąc i miesięczna ewidencja (etap 4c) – typy i pomocnicze.

import { TONE } from './theme'

export type RecordItem = {
  id: number
  employee_id: number
  employee_name: string
  period_month: string
  revision: number
  status: 'generated' | 'confirmed' | 'superseded'
  contract_type: string
  norm_minutes: number | null
  worked_minutes: number
  night_minutes: number
  sunday_minutes: number
  holiday_minutes: number
  overtime_50_minutes: number
  overtime_100_minutes: number
  overtime_minutes: number
  absence_minutes: number
  warnings_count: number
  confirmed_at: string | null
}

export type RecordDay = {
  date: string
  weekday: string
  kind: string
  holiday: string | null
  sunday: boolean
  start: string | null
  end: string | null
  worked: number
  night: number
  overtime: number
  absence: string | null
  absence_minutes: number
}

export type RecordWarning = { code: string; message: string; work_date: string | null }

export type RecordDetail = RecordItem & {
  working_time_system: string | null
  fte: number | null
  totals: {
    norm_after_absences_minutes: number | null
    period_start: string
    period_end: string | null
    work_days: number
    over_fte_minutes?: number
    absences: { label: string; excused: boolean; days: number; minutes: number }[]
  }
  days: RecordDay[]
  warnings: RecordWarning[]
  rules_version: string
  generated_at: string
  generated_by: string | null
  confirmed_by: string | null
  overtime_daily_minutes: number
  overtime_weekly_minutes: number
}

export type Blocker = {
  employee_id: number
  employee_name: string
  week_start: string
  status: string | null
  timesheet_id: number | null
}

export type MonthStatus = {
  month: string
  locked: boolean
  past: boolean
  can_lock: boolean
  missing_rates?: string[]
  lock: { locked_at: string; locked_by: string | null } | null
  history: {
    locked_at: string
    locked_by: string | null
    unlocked_at: string | null
    unlocked_by: string | null
    unlock_reason: string | null
  }[]
  counts: Record<string, number>
  blockers: Blocker[]
  records: RecordItem[]
}

export type Reminder = { kind: string; level: 'error' | 'warning' | 'info'; message: string; link: string | null }

export const RECORD_STATUS: Record<string, { label: string; color: string }> = {
  generated: { label: 'Do potwierdzenia', color: TONE.warning },
  confirmed: { label: 'Potwierdzona', color: TONE.success },
  superseded: { label: 'Nieaktualna', color: TONE.neutral },
}

const MONTHS = ['styczeń', 'luty', 'marzec', 'kwiecień', 'maj', 'czerwiec', 'lipiec', 'sierpień', 'wrzesień',
  'październik', 'listopad', 'grudzień']

/** „2026-10” → „październik 2026”. */
export function monthLabel(m: string): string {
  const [y, mm] = m.slice(0, 7).split('-').map(Number)
  return `${MONTHS[mm - 1]} ${y}`
}

export function shiftMonth(m: string, delta: number): string {
  const [y, mm] = m.split('-').map(Number)
  const d = new Date(y, mm - 1 + delta, 1)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`
}

export function previousMonth(today: Date): string {
  return shiftMonth(`${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, '0')}`, -1)
}

/** 510 → „8:30”; null → „–”. */
export function hm(m: number | null | undefined): string {
  if (m === null || m === undefined) return '–'
  return `${Math.floor(m / 60)}:${String(m % 60).padStart(2, '0')}`
}
