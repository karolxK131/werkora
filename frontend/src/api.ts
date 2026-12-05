import { notifications } from '@mantine/notifications'

const TOKEN_KEY = 'wyceny_token'

export function getToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY)
  } catch {
    return null
  }
}

export function setToken(t: string | null) {
  try {
    if (t) localStorage.setItem(TOKEN_KEY, t)
    else localStorage.removeItem(TOKEN_KEY)
  } catch {
    /* brak dostępu do pamięci przeglądarki */
  }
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
  const headers: Record<string, string> = {}
  const t = getToken()
  if (t) headers.Authorization = `Bearer ${t}`
  let body: BodyInit | undefined
  if (opts.form) body = opts.form
  else if (opts.body !== undefined) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(opts.body)
  }
  const r = await fetch(`/api${path}`, { method: opts.method || (body ? 'POST' : 'GET'), headers, body })
  if (r.status === 401 && !path.startsWith('/auth/login')) {
    setToken(null)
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
  const headers: Record<string, string> = {}
  const t = getToken()
  if (t) headers.Authorization = `Bearer ${t}`
  if (opts.body !== undefined) headers['Content-Type'] = 'application/json'
  const r = await fetch(`/api${path}`, {
    method: opts.method || 'GET',
    headers,
    body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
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
