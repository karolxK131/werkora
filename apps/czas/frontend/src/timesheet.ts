// Karty czasu (etap 4a): typy, etykiety i obliczenia podglądu.
// Serwer zawsze liczy minuty sam – podgląd służy tylko natychmiastowej informacji podczas wpisywania.

import { TONE } from './theme'

export type DayType =
  | 'work'
  | 'remote'
  | 'business_trip'
  | 'day_off'
  | 'holiday'
  | 'leave'
  | 'sick'
  | 'absence_excused'
  | 'absence_unexcused'
  | 'other'

export const WORK_TYPES: DayType[] = ['work', 'remote', 'business_trip']

export const DAY_TYPE_LABELS: Record<DayType, string> = {
  work: 'Praca',
  remote: 'Praca zdalna',
  business_trip: 'Delegacja',
  day_off: 'Wolne (harmonogram)',
  holiday: 'Święto',
  leave: 'Urlop',
  sick: 'Choroba',
  absence_excused: 'Nieobecność usprawiedliwiona',
  absence_unexcused: 'Nieobecność nieusprawiedliwiona',
  other: 'Inne',
}

export const TS_STATUS: Record<string, { label: string; color: string }> = {
  draft: { label: 'Wersja robocza', color: TONE.neutral },
  submitted: { label: 'Wysłana', color: TONE.info },
  approved: { label: 'Zatwierdzona', color: TONE.success },
  rejected: { label: 'Do poprawy', color: TONE.warning },
  locked: { label: 'Zablokowana', color: TONE.locked },
}

export const REVISION_ACTIONS: Record<string, string> = {
  submit: 'wysłanie',
  withdraw: 'wycofanie',
  approve: 'zatwierdzenie',
  reject: 'zwrot do poprawy',
  edit: 'poprawka po zwrocie',
  correct: 'korekta przełożonego',
  leave: 'wniosek urlopowy',
  lock: 'blokada miesiąca',
  unlock: 'odblokowanie miesiąca',
}

export type Allocation = {
  category: 'project' | 'internal' | 'other'
  project_id: number | null
  project_name?: string | null
  minutes: number
  note?: string | null
}

export type DayRow = {
  work_date: string
  day_type: DayType
  start_time: string | null
  end_time: string | null
  break_minutes: number
  comment: string | null
  allocations?: Allocation[]
}

export type BookableProject = { id: number; number: string | null; name: string }

export type DayOut = Omit<DayRow, 'allocations'> & {
  allocations?: Allocation[]
  worked_minutes: number
  night_minutes: number
  overtime_minutes: number
  leave_request_id?: number | null
}

/** Rodzaje dnia wpisywane w karcie – urlop i nieobecności przychodzą z wniosków (etap 5). */
export const EDITABLE_TYPES: DayType[] = ['work', 'remote', 'business_trip', 'day_off', 'holiday', 'other']

export type CalendarDay = {
  work_date: string
  holiday: string | null
  employed: boolean
  scheduled: boolean
  start_time: string | null
  end_time: string | null
  break_minutes: number
}

export type TsWarning = { code: string; message: string; work_date: string | null }

export type Revision = {
  revision_no: number
  changed_at: string
  user: string | null
  action: string
  reason: string | null
  status_before: string | null
  status_after: string
}

export type Timesheet = {
  id: number | null
  employee_id: number
  employee_name: string
  week_start: string
  status: string
  version: number
  total_minutes: number
  night_minutes: number
  employee_comment: string | null
  rejection_reason: string | null
  rejection_type: string | null
  submitted_at: string | null
  approved_at: string | null
  approved_by: string | null
  contract_type: string | null
  days: DayOut[]
  calendar: CalendarDay[]
  warnings: TsWarning[]
  revisions: Revision[]
  locked_dates?: string[]
  can_edit: boolean
  can_approve: boolean
}

export type TimesheetListItem = {
  id: number
  employee_id: number
  employee_name: string
  week_start: string
  status: string
  total_minutes: number
  warnings_count: number
  submitted_at: string | null
  version: number
}

export type Rows = Record<string, DayRow>

const pad = (n: number) => String(n).padStart(2, '0')

/** Data ISO (yyyy-mm-dd) bez przesunięć strefy czasowej. */
export function iso(d: Date): string {
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}

export function parseIso(s: string): Date {
  const [y, m, d] = s.split('-').map(Number)
  return new Date(y, m - 1, d)
}

export function addDays(s: string, n: number): string {
  const d = parseIso(s)
  d.setDate(d.getDate() + n)
  return iso(d)
}

/** Poniedziałek tygodnia zawierającego datę. */
export function mondayOf(s: string): string {
  const d = parseIso(s)
  return addDays(s, -((d.getDay() + 6) % 7))
}

const DOW = ['nd', 'pn', 'wt', 'śr', 'cz', 'pt', 'sb']
export function dayLabel(s: string): string {
  const d = parseIso(s)
  return `${DOW[d.getDay()]} ${pad(d.getDate())}.${pad(d.getMonth() + 1)}`
}

export function weekLabel(monday: string): string {
  const a = parseIso(monday)
  const b = parseIso(addDays(monday, 6))
  return `${pad(a.getDate())}.${pad(a.getMonth() + 1)} – ${pad(b.getDate())}.${pad(b.getMonth() + 1)}.${b.getFullYear()}`
}

/** 510 → „8:30 h”. */
export function fmtMin(m: number): string {
  return `${Math.floor(m / 60)}:${pad(m % 60)} h`
}

export const hhmm = (t: string | null) => (t ? t.slice(0, 5) : null)

const toMin = (t: string) => {
  const [h, m] = t.split(':').map(Number)
  return h * 60 + m
}

/** Podgląd czasu pracy dnia (zegarowo; zmianę czasu letni/zimowy uwzględnia dopiero serwer). */
export function previewMinutes(r: DayRow): number | null {
  if (!WORK_TYPES.includes(r.day_type)) return 0
  if (!r.start_time || !r.end_time) return null
  let span = toMin(r.end_time) - toMin(r.start_time)
  if (span === 0) return null // 08:00–08:00 to pomyłka, nie 24 h pracy (B1)
  if (span < 0) span += 24 * 60 // praca przez północ
  const worked = span - (r.break_minutes || 0)
  return worked > 0 ? worked : null
}

export function rowsFrom(days: DayRow[]): Rows {
  const out: Rows = {}
  for (const d of days)
    out[d.work_date] = {
      work_date: d.work_date,
      day_type: d.day_type,
      start_time: hhmm(d.start_time),
      end_time: hhmm(d.end_time),
      break_minutes: d.break_minutes,
      comment: d.comment,
      allocations: (d.allocations ?? []).map((a) => ({ category: a.category, project_id: a.project_id, minutes: a.minutes, note: a.note ?? null })),
    }
  return out
}

/** Dni do wysłania na serwer (w kolejności dat). */
export function rowsBody(rows: Rows): DayRow[] {
  return Object.values(rows)
    .sort((a, b) => a.work_date.localeCompare(b.work_date))
    .map((r) =>
      WORK_TYPES.includes(r.day_type)
        ? { ...r, allocations: (r.allocations ?? []).filter((a) => a.minutes > 0) }
        : { ...r, start_time: null, end_time: null, break_minutes: 0, allocations: [] },
    )
}

export function scheduleRow(c: CalendarDay): DayRow {
  return {
    work_date: c.work_date,
    day_type: 'work',
    start_time: hhmm(c.start_time) ?? '07:00',
    end_time: hhmm(c.end_time) ?? '15:00',
    break_minutes: c.break_minutes,
    comment: null,
    allocations: [],
  }
}

export const allocated = (r: DayRow) => (r.allocations ?? []).reduce((s, a) => s + (a.minutes || 0), 0)
