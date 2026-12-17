// Werkora (wspólna baza, faza 5): plany Projektowania na serwerze firmy, z pracą bez sieci.
//
// Plik .planer trafia do /api/platform/plans/{uid}. Każdy zapis podaje rewizję, od której zaczęto zmiany –
// serwer odrzuca zapis z nieaktualnej rewizji (409), wtedy pytamy: nadpisać czy otworzyć wersję z serwera.
// Bez sieci zapis zostaje w autozapisie przeglądarki i jest oznaczony „do wysłania”; po powrocie sieci
// (zdarzenie online albo start programu) wysyłamy go sam. Stan synchronizacji: localStorage, po id projektu.
import { csrfToken } from './estimates'

export const SYNC_KEY = 'werkora.plans.v1'

export type SyncEntry = { uid: string; revision: number; pending: boolean; name: string; estimateProjectId?: number }
export type SyncState = Record<string, SyncEntry>
export type PlanMeta = { uid: string; name: string; revision: number; size: number; updated_at: string; updated_by: string | null }
export type SaveOutcome =
  | { kind: 'saved'; revision: number }
  | { kind: 'conflict'; revision: number; detail: string }
  | { kind: 'offline' }
  | { kind: 'error'; message: string; sessionExpired?: boolean }

/** Rewizja bazowa jest per karta (sessionStorage): druga karta tej samej przeglądarki, która zapisze plan,
 *  nie może podbić rewizji pierwszej – inaczej jej zapis nadpisałby cudze zmiany bez ostrzeżenia. */
const REV_PREFIX = 'werkora.plans.rev.'

function tabStorage(): Storage | null {
  try {
    return typeof sessionStorage === 'undefined' ? null : sessionStorage
  } catch {
    return null
  }
}

function tabRevision(projectId: string, uid: string, tab: Storage | null): number | null {
  try {
    const raw = tab?.getItem(REV_PREFIX + projectId)
    if (!raw) return null
    const v = JSON.parse(raw) as { uid?: string; revision?: number }
    return v.uid === uid && typeof v.revision === 'number' ? v.revision : null
  } catch {
    return null
  }
}

export function readSync(storage: Storage = localStorage, tab: Storage | null = tabStorage()): SyncState {
  let v: SyncState = {}
  try {
    const p = JSON.parse(storage.getItem(SYNC_KEY) ?? '{}') as SyncState
    if (p && typeof p === 'object') v = p
  } catch {
    return {}
  }
  const out: SyncState = {}
  for (const [id, e] of Object.entries(v)) {
    const r = tabRevision(id, e.uid, tab)
    out[id] = r === null ? e : { ...e, revision: r }
  }
  return out
}

export function writeSync(state: SyncState, storage: Storage = localStorage) {
  storage.setItem(SYNC_KEY, JSON.stringify(state))
}

export function entryFor(projectId: string, name: string, state: SyncState = readSync()): SyncEntry {
  return state[projectId] ?? { uid: crypto.randomUUID(), revision: 0, pending: false, name }
}

export function updateEntry(projectId: string, patch: Partial<SyncEntry> & { name: string }, storage: Storage = localStorage,
                            tab: Storage | null = tabStorage()): SyncEntry {
  const state = readSync(storage, tab)
  const next = { ...entryFor(projectId, patch.name, state), ...patch }
  state[projectId] = next
  writeSync(state, storage)
  try {
    tab?.setItem(REV_PREFIX + projectId, JSON.stringify({ uid: next.uid, revision: next.revision }))
  } catch {
    /* brak sessionStorage – zostaje rewizja ze wspólnego stanu */
  }
  return next
}

async function detail(r: Response): Promise<string> {
  try {
    const b = (await r.json()) as { detail?: unknown }
    if (typeof b.detail === 'string') return b.detail
  } catch {
    /* nie-JSON */
  }
  if (r.status === 401) return 'Sesja Werkora wygasła – zaloguj się ponownie'
  if (r.status === 403) return 'Brak dostępu do modułu Projektowanie'
  if (r.status === 413) return 'Plan jest za duży do zapisu na serwerze'
  return `Błąd serwera (${r.status})`
}

export async function uploadPlan(entry: SyncEntry, bytes: Uint8Array, baseRevision: number,
                                 fetchFn: typeof fetch = fetch, cookie?: string): Promise<SaveOutcome> {
  const q = new URLSearchParams({ name: entry.name.slice(0, 200) || 'Plan', base_revision: String(baseRevision) })
  if (entry.estimateProjectId) q.set('estimate_project_id', String(entry.estimateProjectId)) // powiązanie plan ↔ zlecenie (R2 4)
  let r: Response
  try {
    r = await fetchFn(`/api/platform/plans/${entry.uid}?${q}`, {
      method: 'PUT', credentials: 'same-origin', body: bytes as BodyInit,
      headers: { 'Content-Type': 'application/x-planer', Accept: 'application/json', 'X-CSRF-Token': csrfToken(cookie) ?? '' },
    })
  } catch {
    return { kind: 'offline' }
  }
  if (r.ok) return { kind: 'saved', revision: ((await r.json()) as { revision: number }).revision }
  if (r.status === 409) {
    const b = (await r.json().catch(() => ({}))) as { revision?: number; detail?: string }
    return { kind: 'conflict', revision: b.revision ?? baseRevision, detail: b.detail ?? 'Na serwerze jest nowsza wersja planu' }
  }
  if (r.status >= 500) return { kind: 'offline' } // serwer chwilowo niedostępny – jak brak sieci, ponowimy
  return { kind: 'error', message: await detail(r), sessionExpired: r.status === 401 }
}

export async function listPlans(fetchFn: typeof fetch = fetch): Promise<PlanMeta[]> {
  const r = await fetchFn('/api/platform/plans', { credentials: 'same-origin', headers: { Accept: 'application/json' } })
  if (!r.ok) throw new Error(await detail(r))
  return (await r.json()) as PlanMeta[]
}

export async function downloadPlan(uid: string, fetchFn: typeof fetch = fetch): Promise<{ bytes: Uint8Array; revision: number }> {
  const r = await fetchFn(`/api/platform/plans/${uid}`, { credentials: 'same-origin', cache: 'no-store' })
  if (!r.ok) throw new Error(await detail(r))
  return { bytes: new Uint8Array(await r.arrayBuffer()), revision: Number(r.headers.get('X-Plan-Revision') ?? '0') }
}
