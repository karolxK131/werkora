import { notifications } from '@mantine/notifications'

// Etap 4a (E4-01): sesja w cookie HttpOnly ustawianym przez serwer – skrypty strony nie widzą tokenu.
// Cookie „wyceny_csrf” (czytelne) służy jako znacznik zalogowania i token CSRF dla zapisów.
// W produkcji (HTTPS) ma prefiks „__Host-” (etap 7a, ASVS 3.3.3) – przeglądarka przyjmuje je tylko z Secure.
const CSRF_COOKIES = ['__Host-wyceny_csrf', 'wyceny_csrf']

export function csrfToken(): string | null {
  for (const name of CSRF_COOKIES) {
    const m = document.cookie.split('; ').find((c) => c.startsWith(`${name}=`))
    if (m) return decodeURIComponent(m.slice(name.length + 1))
  }
  return null
}

/** Czy przeglądarka ma (prawdopodobnie) aktywną sesję. Ostatecznie decyduje serwer (401 → logowanie). */
export function isLoggedIn(): boolean {
  return !!csrfToken()
}

/** Czyści znacznik sesji po stronie przeglądarki (cookie sesji usuwa serwer przy wylogowaniu). */
export function clearSession() {
  document.cookie = 'wyceny_csrf=; Max-Age=0; path=/'
  if (location.protocol === 'https:') document.cookie = '__Host-wyceny_csrf=; Max-Age=0; path=/; Secure'
}

/** Wylogowanie: sesja usuwana na serwerze, potem w przeglądarce. */
export async function logout() {
  try {
    await api('/auth/logout', { method: 'POST' })
  } catch {
    /* sesja mogła już wygasnąć */
  }
  clearSession()
}

function authHeaders(method: string): Record<string, string> {
  const headers: Record<string, string> = {}
  const t = csrfToken()
  if (t && !['GET', 'HEAD', 'OPTIONS'].includes(method)) headers['X-CSRF-Token'] = t
  return headers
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

export async function api<T = any>(path: string, opts: { method?: string; body?: any; form?: FormData } = {}): Promise<T> {
  let body: BodyInit | undefined
  if (opts.form) body = opts.form
  else if (opts.body !== undefined) body = JSON.stringify(opts.body)
  const method = opts.method || (body ? 'POST' : 'GET')
  const headers = authHeaders(method)
  if (opts.body !== undefined && !opts.form) headers['Content-Type'] = 'application/json'
  const r = await fetch(`/api${path}`, { method, headers, body, credentials: 'same-origin' })
  if (r.status === 401 && !path.startsWith('/auth/login') && !path.startsWith('/auth/logout') && !path.startsWith('/auth/mfa/verify')) {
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

/** Pobranie pliku (PDF, XLSX, CSV) z zachowaniem autoryzacji. */
export async function download(path: string, opts: { method?: string; body?: any } = {}) {
  const method = opts.method || 'GET'
  const headers = authHeaders(method)
  if (opts.body !== undefined) headers['Content-Type'] = 'application/json'
  const r = await fetch(`/api${path}`, {
    method,
    headers,
    body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
    credentials: 'same-origin',
  })
  if (!r.ok) {
    let b: any = null
    try {
      b = await r.json()
    } catch {
      /* */
    }
    throw new ApiError(r.status, detail(b))
  }
  const cd = r.headers.get('content-disposition') || ''
  const m = /filename="?([^";]+)"?/.exec(cd)
  const blob = await r.blob()
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = m ? m[1] : 'plik'
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 2000)
}

export function notifyError(e: unknown) {
  notifications.show({ color: 'red', title: 'Błąd', message: e instanceof Error ? e.message : String(e) })
}

export function notifyOk(message: string) {
  notifications.show({ color: 'teal', message })
}

export const fmtMoney = (v: string | number | null | undefined, cur = '') => {
  const n = Number(v || 0)
  return (
    n.toLocaleString('pl-PL', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + (cur ? ` ${cur}` : '')
  )
}

export const fmtNum = (v: string | number | null | undefined, max = 2) =>
  Number(v || 0).toLocaleString('pl-PL', { maximumFractionDigits: max })

export const fmtDate = (v?: string | null) => (v ? new Date(v).toLocaleDateString('pl-PL') : '')
export const fmtDateTime = (v?: string | null) => (v ? new Date(v).toLocaleString('pl-PL') : '')

export const STATUS: Record<string, { label: string; color: string }> = {
  new: { label: 'Nowy', color: 'gray' },
  in_progress: { label: 'W trakcie wyceny', color: 'blue' },
  ready: { label: 'Gotowy do wysłania', color: 'cyan' },
  sent: { label: 'Wysłany', color: 'indigo' },
  awaiting: { label: 'Oczekuje na odpowiedź', color: 'yellow' },
  accepted: { label: 'Zaakceptowany', color: 'teal' },
  rejected: { label: 'Odrzucony', color: 'red' },
  in_execution: { label: 'W realizacji', color: 'grape' },
  completed: { label: 'Zakończony', color: 'green' },
  archived: { label: 'Zarchiwizowany', color: 'dark' },
}

export const COST_LABELS: Record<string, string> = {
  M: 'Materiały',
  R: 'Robocizna',
  S: 'Sprzęt',
  T: 'Transport',
  D: 'Koszty dodatkowe',
}

export const METHODS: Record<string, string> = {
  detailed: 'Kalkulacja szczegółowa',
  simplified: 'Kalkulacja uproszczona',
  lump_sum: 'Wycena ryczałtowa',
  unit_price: 'Według cen jednostkowych',
  individual: 'Wycena indywidualna',
}
