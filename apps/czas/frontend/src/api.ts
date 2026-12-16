import { notifications } from '@mantine/notifications'
import { TONE } from './theme'
import { PLATFORM_CSRF_COOKIES, WERKORA, platformLoginUrl, platformLogout, readCookie } from './werkora/mode'

// Sesja w cookie HttpOnly ustawianym przez serwer – skrypty strony nie widzą tokenu.
// Cookie „kadry_csrf” (czytelne) jest znacznikiem zalogowania i tokenem CSRF dla zapisów.
const CSRF_COOKIE = 'kadry_csrf'
const BASE = '/api/v1'

export function csrfToken(): string | null {
  // W Werkorze sesję daje platforma – jej cookie CSRF jest też znacznikiem zalogowania.
  return readCookie(WERKORA ? [CSRF_COOKIE, ...PLATFORM_CSRF_COOKIES] : [CSRF_COOKIE])
}

/** Czy przeglądarka ma (prawdopodobnie) aktywną sesję. Ostatecznie decyduje serwer (401 → logowanie). */
export const isLoggedIn = () => !!csrfToken()

export function clearSession() {
  document.cookie = `${CSRF_COOKIE}=; Max-Age=0; path=/`
}

export class ApiError extends Error {
  status: number
  constructor(status: number, msg: string) {
    super(msg)
    this.status = status
  }
}

function detail(body: any): string {
  if (!body) return 'Błąd'
  if (typeof body.detail === 'string') return body.detail
  if (Array.isArray(body.detail))
    return body.detail
      .map((d: any) => `${(d.loc || []).slice(1).join('.')}: ${String(d.msg || '').replace(/^Value error, /, '')}`)
      .join('; ')
  return 'Błąd'
}

/** Brak sieci (fetch rzuca TypeError „Failed to fetch” / „Load failed”) – komunikat po polsku. */
export const OFFLINE_MSG = 'Brak połączenia z internetem. Zmiany są zapamiętane na tym urządzeniu i zostaną zapisane po powrocie sieci.'
export const SESSION_MSG = 'Sesja wygasła – zaloguj się ponownie. Wpisane zmiany nie zostały zapisane na serwerze, ale są zapamiętane na tym urządzeniu.'

export async function api<T = any>(
  path: string,
  opts: { method?: string; body?: unknown; keepOn401?: boolean; onHeaders?: (h: Headers) => void } = {},
): Promise<T> {
  const method = opts.method || (opts.body !== undefined ? 'POST' : 'GET')
  const headers: Record<string, string> = {}
  const t = csrfToken()
  if (t && !['GET', 'HEAD', 'OPTIONS'].includes(method)) headers['X-CSRF-Token'] = t
  const form = opts.body instanceof FormData   // pliki: przeglądarka ustawia multipart z granicą
  if (opts.body !== undefined && !form) headers['Content-Type'] = 'application/json'
  let r: Response
  try {
    r = await fetch(`${BASE}${path}`, {
      method,
      headers,
      body: form ? (opts.body as FormData) : opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
      credentials: 'same-origin',
    })
  } catch {
    throw new ApiError(0, OFFLINE_MSG)
  }
  if (r.status === 401 && !path.startsWith('/auth/')) {
    // ekran z niezapisanymi zmianami (karta) sam obsługuje wygaśnięcie sesji i zachowuje szkic
    if (opts.keepOn401) throw new ApiError(401, SESSION_MSG)
    clearSession()
    window.location.href = WERKORA ? platformLoginUrl() : '/login'
    throw new ApiError(401, 'Sesja wygasła')
  }
  if (!r.ok) {
    let b: any = null
    try {
      b = await r.json()
    } catch {
      /* pusta odpowiedź */
    }
    throw new ApiError(r.status, detail(b))
  }
  opts.onHeaders?.(r.headers)
  if (r.status === 204 || r.headers.get('content-length') === '0') return undefined as T // np. anulowanie stawki
  const ct = r.headers.get('content-type') || ''
  return (ct.includes('application/json') ? r.json() : r.text()) as Promise<T>
}

export async function logout() {
  if (WERKORA) {
    await platformLogout()
    clearSession()
    return
  }
  try {
    await api('/auth/logout', { method: 'POST' })
  } catch {
    /* sesja mogła już wygasnąć */
  }
  clearSession()
}

export function notifyError(e: unknown) {
  notifications.show({ color: TONE.danger, title: 'Błąd', message: e instanceof Error ? e.message : String(e) })
}

export function notifyOk(message: string) {
  notifications.show({ color: TONE.success, message })
}

export const fmtDateTime = (v?: string | null) => (v ? new Date(v).toLocaleString('pl-PL') : '–')

export type Role = 'OWNER' | 'ADMIN' | 'MANAGER' | 'EMPLOYEE' | 'ACCOUNTANT'

export const ROLE_LABELS: Record<Role, string> = {
  OWNER: 'Szef (właściciel)',
  ADMIN: 'Administrator',
  MANAGER: 'Kierownik',
  EMPLOYEE: 'Pracownik',
  ACCOUNTANT: 'Księgowość',
}

export type User = {
  id: number
  email: string
  name: string
  role: Role
  active: boolean
  must_change_password: boolean
  last_login_at: string | null
  employee_id: number | null
}

export type Me = User & { permissions: string[]; company_name: string; werkora?: boolean }

// ---------------- etap 3: kartoteki ----------------

export type ContractType = 'UOP' | 'UZ'
export const CONTRACT_LABELS: Record<string, string> = {
  UOP: 'Umowa o pracę',
  UZ: 'Umowa zlecenie',
  UOD: 'Umowa o dzieło',
  B2B: 'B2B',
}
export const WTS_LABELS: Record<string, string> = {
  podstawowy: 'Podstawowy',
  zadaniowy: 'Zadaniowy',
  ruchomy: 'Ruchomy czas pracy',
  rownowazny: 'Równoważny',
  brak: '—',
}
export const STATUS_LABELS: Record<string, { label: string; color: string }> = {
  active: { label: 'Aktywny', color: TONE.success },
  planned: { label: 'Od przyszłej daty', color: TONE.info },
  ended: { label: 'Zakończony', color: TONE.neutral },
}

export type Terms = {
  id: number
  valid_from: string
  valid_to: string | null
  contract_type: ContractType
  contract_subtype: string | null
  fte: string
  working_time_system: string
  settlement_months: number
  schedule_id: number | null
  position_id: number | null
  team_id: number | null
  manager_user_id: number | null
  requires_formal_record: boolean
  leave_policy: string
  contractual_leave_days: number | null
  change_reason: string | null
}

export type EmployeeListItem = {
  id: number
  first_name: string
  last_name: string
  employee_no: string | null
  email: string | null
  phone: string | null
  status: 'active' | 'planned' | 'ended'
  contract_type: ContractType | null
  fte: string | null
  position: string | null
  team: string | null
  team_id: number | null
  manager_user_id: number | null
  user_id: number | null
}

export type Employee = EmployeeListItem & {
  address_street: string | null
  address_postal_code: string | null
  address_city: string | null
  cooperation_start: string
  cooperation_end: string | null
  prior_seniority_months: number
  education_seniority_months: number
  notes: string | null
  current_terms: Terms | null
}

export type PayTerms = {
  id: number
  component: 'base' | 'fixed' | 'additional'
  pay_kind: 'hourly' | 'monthly' | 'daily' | 'lump_sum'
  unit: string
  amount: string
  currency: string
  cost_hourly_rate: string | null
  employer_cost_factor: string | null
  valid_from: string
  valid_to: string | null
  status: string
  label: string | null
}

export const PAY_KIND_LABELS: Record<string, string> = {
  hourly: 'stawka godzinowa',
  monthly: 'wynagrodzenie miesięczne',
  daily: 'stawka dzienna',
  lump_sum: 'jednorazowo',
}
export const COMPONENT_LABELS: Record<string, string> = {
  base: 'Podstawa',
  fixed: 'Stały składnik',
  additional: 'Dodatkowy składnik',
}

export type Team = { id: number; name: string; manager_user_id: number | null }
export type Position = { id: number; name: string }
export type ScheduleDay = {
  day_index: number
  is_working: boolean
  start_time: string | null
  end_time: string | null
  break_min: number
}
export type Schedule = { id: number; name: string; daily_norm_min: number; days: ScheduleDay[] }
export type Currency = { code: string; name: string }

export const fmtDate = (v?: string | null) => (v ? new Date(v + 'T00:00:00').toLocaleDateString('pl-PL') : '–')
export const fmtAmount = (v: string | number, cur = '') =>
  Number(v).toLocaleString('pl-PL', { minimumFractionDigits: 2, maximumFractionDigits: 4 }) + (cur ? ` ${cur}` : '')
export const fmtFte = (v?: string | null) => {
  if (!v) return '–'
  const n = Number(v)
  const known: Record<string, string> = { '1': 'pełny etat', '0.5': '1/2 etatu', '0.75': '3/4 etatu', '0.25': '1/4 etatu' }
  return known[String(n)] ?? `${n.toLocaleString('pl-PL')} etatu`
}
export const isoToday = () => new Date().toISOString().slice(0, 10)

/** Liczba kart wysłanych (czekających na zatwierdzenie) – z nagłówka X-Total-Count, bez pobierania całej listy. */
export async function countSubmittedTimesheets(): Promise<number> {
  let total = 0
  const items = await api<unknown[]>('/timesheets?status=submitted&limit=1', {
    onHeaders: (h) => (total = Number(h.get('X-Total-Count') ?? 0)),
  })
  return total || items.length
}
