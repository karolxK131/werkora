// Urlopy i nieobecności (etap 5): typy i formatowanie sald.
import { fmtMin } from './timesheet'
import { TONE } from './theme'

export type LeaveType = {
  id: number
  code: string
  name: string
  applies_to: string[]
  paid: boolean
  has_entitlement: boolean
  consumes_type_code: string | null
  annual_limit_days: number | null
  requires_approval: boolean
  requires_document: boolean
  staff_only: boolean
}

export type Balance = {
  leave_type_id: number
  code: string
  name: string
  unit: 'minutes' | 'days'
  year: number
  entitled_minutes?: number
  carried_over_minutes?: number
  adjustment_minutes?: number
  used_minutes?: number
  planned_minutes?: number
  remaining_minutes?: number
  day_minutes?: number
  status?: string
  limit_days?: number
  used_days?: number
  planned_days?: number
  remaining_days?: number
}

export type LeaveRequest = {
  id: number
  employee_id: number
  employee_name: string
  leave_type_id: number
  leave_type: string
  code: string
  date_from: string
  date_to: string
  partial_minutes: number | null
  total_minutes: number
  working_days: number
  status: string
  reason: string | null
  decision_comment: string | null
  decided_by: string | null
  decided_at: string | null
  created_at: string
  balance: Balance | null
  can_decide: boolean
  can_cancel: boolean
}

export type Preview = {
  days: { work_date: string; minutes: number }[]
  total_minutes: number
  working_days: number
  balance: Balance | null
  consumes_balance: Balance | null
}

export type CalendarItem = {
  id: number | null
  employee_id: number
  employee_name: string
  date_from: string
  date_to: string
  status: string
  leave_type: string | null
}

export type Entitlement = {
  id: number
  employee_id: number
  employee_name: string
  leave_type: string
  code: string
  year: number
  entitled_minutes: number
  carried_over_minutes: number
  carry_manual: boolean
  adjustment_minutes: number
  adjustment_reason: string | null
  used_minutes: number
  planned_minutes: number
  remaining_minutes: number
  day_minutes: number
  status: string
  calculation: Record<string, unknown>
}

export const LEAVE_STATUS: Record<string, { label: string; color: string }> = {
  submitted: { label: 'Oczekuje', color: TONE.info },
  approved: { label: 'Zatwierdzony', color: TONE.success },
  rejected: { label: 'Odrzucony', color: TONE.danger },
  cancelled: { label: 'Anulowany', color: TONE.neutral },
}

const num = (n: number) => n.toLocaleString('pl-PL', { maximumFractionDigits: 2 })

/** Saldo w dniach i godzinach, np. „15 dni (120:00 h)”. Dzień = norma dobowa pracownika (8 h × etat). */
export function fmtLeave(minutes: number, dayMinutes = 480): string {
  const days = minutes / (dayMinutes || 480)
  const word = Math.abs(days) === 1 ? 'dzień' : 'dni'
  return `${num(days)} ${word} (${fmtMin(Math.max(0, minutes))})`
}

/** Wymiar w dniach urlopowych (dzień w wymiarze = 8 h). */
export const entitlementDays = (minutes: number) => num(minutes / 480)

export function fmtRange(a: string, b: string): string {
  const f = (s: string) => new Date(s + 'T00:00:00').toLocaleDateString('pl-PL', { day: '2-digit', month: '2-digit' })
  return a === b ? f(a) + '.' + a.slice(0, 4) : `${f(a)} – ${f(b)}.${b.slice(0, 4)}`
}
