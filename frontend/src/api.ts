import { notifications } from '@mantine/notifications'

// Sesja w cookie HttpOnly ustawianym przez serwer – skrypty strony nie widzą tokenu.
// Cookie „kadry_csrf” (czytelne) jest znacznikiem zalogowania i tokenem CSRF dla zapisów.
const CSRF_COOKIE = 'kadry_csrf'
const BASE = '/api/v1'

export function csrfToken(): string | null {
  const m = document.cookie.split('; ').find((c) => c.startsWith(`${CSRF_COOKIE}=`))
  return m ? decodeURIComponent(m.slice(CSRF_COOKIE.length + 1)) : null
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
    return body.detail.map((d: any) => `${(d.loc || []).slice(1).join('.')}: ${d.msg}`).join('; ')
  return 'Błąd'
}

export async function api<T = any>(path: string, opts: { method?: string; body?: unknown } = {}): Promise<T> {
  const method = opts.method || (opts.body !== undefined ? 'POST' : 'GET')
  const headers: Record<string, string> = {}
  const t = csrfToken()
  if (t && !['GET', 'HEAD', 'OPTIONS'].includes(method)) headers['X-CSRF-Token'] = t
  if (opts.body !== undefined) headers['Content-Type'] = 'application/json'
  const r = await fetch(`${BASE}${path}`, {
    method,
    headers,
    body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
    credentials: 'same-origin',
  })
  if (r.status === 401 && !path.startsWith('/auth/')) {
    clearSession()
    window.location.href = '/login'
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
  const ct = r.headers.get('content-type') || ''
  return (ct.includes('application/json') ? r.json() : r.text()) as Promise<T>
}

export async function logout() {
  try {
    await api('/auth/logout', { method: 'POST' })
  } catch {
    /* sesja mogła już wygasnąć */
  }
  clearSession()
}

export function notifyError(e: unknown) {
  notifications.show({ color: 'red', title: 'Błąd', message: e instanceof Error ? e.message : String(e) })
}

export function notifyOk(message: string) {
  notifications.show({ color: 'teal', message })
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
}

export type Me = User & { permissions: string[]; company_name: string }
