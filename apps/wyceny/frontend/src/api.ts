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
  // __Host- wymaga Secure także przy kasowaniu; przeglądarka ustawia je też na http://localhost (bezpieczny
  // kontekst), więc kasujemy zawsze w bezpiecznym kontekście – inaczej zostaje i powoduje pętlę logowania
  if (location.protocol === 'https:' || window.isSecureContext)
    document.cookie = '__Host-wyceny_csrf=; Max-Age=0; path=/; Secure'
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

// Wersjonowanie optymistyczne projektu: pamiętamy „id:rev” ostatnio wczytanego projektu i dołączamy je do zapisów,
// dzięki czemu nieaktualna karta (lub inna osoba) dostaje 409 zamiast po cichu nadpisywać cudze zmiany.
let seenProject: { id: number; rev: number } | null = null

/** Zapamiętuje stan projektu z odpowiedzi serwera (pełny projekt albo odpowiedź częściowa). */
export function rememberProject(p: any) {
  if (p && typeof p === 'object' && typeof p.id === 'number' && typeof p.rev === 'number' && 'calculation' in p) seenProject = { id: p.id, rev: p.rev }
}

/** Zdarzenie dla edytora wyceny: serwer odrzucił zapis, bo projekt zmienił się w innej karcie / przez inną osobę. */
export const PROJECT_CONFLICT_EVENT = 'werkora:project-conflict'

function authHeaders(method: string): Record<string, string> {
  const headers: Record<string, string> = {}
  const t = csrfToken()
  if (t && !['GET', 'HEAD', 'OPTIONS'].includes(method)) headers['X-CSRF-Token'] = t
  if (!['GET', 'HEAD', 'OPTIONS'].includes(method) && seenProject) {
    headers['X-Project-Rev'] = `${seenProject.id}:${seenProject.rev}`
    headers['X-Partial'] = '1' // serwer odsyła tylko zmienioną sekcję i sumy (duże kosztorysy)
  }
  return headers
}

export class ApiError extends Error {
  status: number
  /** 409 „projekt zmieniony w międzyczasie” (nagłówek X-Conflict) */
  conflict: boolean
  /** 409 „wymagane potwierdzenie” (nagłówek X-Confirm-Required) */
  needsConfirm: boolean
  constructor(status: number, msg: string, conflict = false, needsConfirm = false) {
    super(msg)
    this.status = status
    this.conflict = conflict
    this.needsConfirm = needsConfirm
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
    const conflict = r.headers.get('X-Conflict') === 'rev'
    if (conflict) window.dispatchEvent(new CustomEvent(PROJECT_CONFLICT_EVENT))
    throw new ApiError(r.status, detail(b), conflict, r.headers.get('X-Confirm-Required') === '1')
  }
  const ct = r.headers.get('content-type') || ''
  const out = await (ct.includes('application/json') ? r.json() : r.text())
  rememberProject(out)
  return out as T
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

/** Netto na m²: bez powierzchni „–” zamiast „0,00”. */
export const fmtPerM2 = (net: string | number | null | undefined, area: string | number | null | undefined) =>
  Number(area) > 0 ? fmtMoney(Number(net) / Number(area)) : '–'

export const fmtDate = (v?: string | null) => (v ? new Date(v).toLocaleDateString('pl-PL') : '')
export const fmtDateTime = (v?: string | null) => (v ? new Date(v).toLocaleString('pl-PL') : '')

// Statusy: neutralne (szare) w trakcie pracy, bursztyn – do wysłania, żółty – czeka na klienta,
// zielony – sukces, czerwony – odrzucenie. Bez dodatkowych barw konkurujących z akcentem.
export const STATUS: Record<string, { label: string; color: string; chart: string }> = {
  new: { label: 'Nowy', color: 'gray', chart: 'gray.3' },
  in_progress: { label: 'W trakcie wyceny', color: 'gray', chart: 'gray.6' },
  ready: { label: 'Gotowy do wysłania', color: 'amber', chart: 'amber.4' },
  sent: { label: 'Wysłany', color: 'yellow', chart: 'amber.7' },
  awaiting: { label: 'Oczekuje na odpowiedź', color: 'yellow', chart: 'yellow.5' },
  accepted: { label: 'Zaakceptowany', color: 'green', chart: 'green.6' },
  rejected: { label: 'Odrzucony', color: 'red', chart: 'red.6' },
  in_execution: { label: 'W realizacji', color: 'green', chart: 'teal.6' },
  completed: { label: 'Zakończony', color: 'green', chart: 'green.8' },
  archived: { label: 'Zarchiwizowany', color: 'gray', chart: 'gray.8' },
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
