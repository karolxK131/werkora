// Werkora: dostęp do modułu Projektowanie po wspólnym logowaniu, także bez internetu.
//
// Planer działa w przeglądarce (local-first). Po zalogowaniu w Werkora program pyta serwer o moduły
// (GET /api/platform/me) i zapamiętuje potwierdzenie dostępu na OFFLINE_DAYS dni – w tym czasie Projektowanie
// otwiera się także bez sieci (tablet na budowie). Plany zostają w przeglądarce; na serwer trafia tylko zestawienie materiałów wysłane przyciskiem „Do Wycen”.
import type { WerkoraModule } from './ModuleSwitcher'

export const OFFLINE_DAYS = 7
const DAY = 24 * 3600 * 1000
export const CACHE_KEY = 'werkora.access.v1'

export type Fetched =
  | { kind: 'ok'; modules: WerkoraModule[]; userName: string; tenantName: string | null }
  | { kind: 'unauthenticated' } // serwer odpowiedział: brak (ważnej) sesji
  | { kind: 'offline' } // brak połączenia z serwerem

export type Cached = { modules: WerkoraModule[]; userName: string; tenantName: string | null; checkedAt: number }

export type Access =
  | { kind: 'granted'; modules: WerkoraModule[]; userName: string; tenantName: string | null; offline: boolean; checkedAt: number }
  | { kind: 'login' }
  | { kind: 'no-module'; modules: WerkoraModule[] }
  | { kind: 'offline-expired' }

export function decide(f: Fetched, cached: Cached | null, now: number): Access {
  if (f.kind === 'ok') {
    if (!f.modules.some((m) => m.code === 'PROJECTS')) return { kind: 'no-module', modules: f.modules }
    return { kind: 'granted', modules: f.modules, userName: f.userName, tenantName: f.tenantName, offline: false, checkedAt: now }
  }
  if (f.kind === 'unauthenticated') return { kind: 'login' }
  if (cached && now - cached.checkedAt <= OFFLINE_DAYS * DAY && cached.modules.some((m) => m.code === 'PROJECTS'))
    return { kind: 'granted', modules: cached.modules, userName: cached.userName, tenantName: cached.tenantName, offline: true, checkedAt: cached.checkedAt }
  return { kind: 'offline-expired' }
}

export async function fetchPlatform(fetchFn: typeof fetch = fetch): Promise<Fetched> {
  let r: Response
  try {
    r = await fetchFn('/api/platform/me', { credentials: 'same-origin', headers: { Accept: 'application/json' } })
  } catch {
    return { kind: 'offline' }
  }
  if (r.status === 401 || r.status === 403) return { kind: 'unauthenticated' }
  if (!r.ok) return { kind: 'offline' } // błąd serwera = jak brak sieci: decyduje zapamiętany dostęp
  try {
    const body = (await r.json()) as { modules?: WerkoraModule[]; user?: { name?: string }; tenant?: { name?: string } | null }
    return { kind: 'ok', modules: body.modules ?? [], userName: body.user?.name ?? '', tenantName: body.tenant?.name ?? null }
  } catch {
    return { kind: 'offline' }
  }
}

export function readCache(storage: Storage = localStorage): Cached | null {
  try {
    const v = JSON.parse(storage.getItem(CACHE_KEY) ?? 'null') as Cached | null
    return v && Array.isArray(v.modules) && typeof v.checkedAt === 'number' ? v : null
  } catch {
    return null
  }
}

export function writeCache(a: Access, storage: Storage = localStorage) {
  if (a.kind === 'granted' && !a.offline)
    storage.setItem(CACHE_KEY, JSON.stringify({ modules: a.modules, userName: a.userName, tenantName: a.tenantName, checkedAt: a.checkedAt } satisfies Cached))
  if (a.kind === 'login' || a.kind === 'no-module') storage.removeItem(CACHE_KEY)
}

/** Adres logowania Werkora z powrotem do Projektowania po zalogowaniu. */
export function loginUrl(here = location.pathname): string {
  return `/login?next=${encodeURIComponent(here)}`
}
