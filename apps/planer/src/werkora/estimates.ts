// Werkora (wspólna baza, faza 4b): zestawienie materiałów planu → pozycje wybranego zlecenia w Wycenach.
// Wysyłane tylko na żądanie użytkownika (przycisk w panelu Zestawienia); sam plan zostaje w przeglądarce.
import type { MaterialRow } from '../reports/summary'

export type EstimateJob = { id: number; number: string; name: string; client_name: string | null; status: string }
export type ImportResult = { project_id: number; section_id: number; matched: number; manual: number; skipped: number }

const CSRF_COOKIES = ['__Host-wyceny_csrf', 'wyceny_csrf']

/** Token CSRF sesji Werkora (czytelne cookie platformy) – wymagany przy zapisie. */
export function csrfToken(cookie: string = document.cookie): string | null {
  for (const name of CSRF_COOKIES) {
    const m = cookie.split('; ').find((c) => c.startsWith(`${name}=`))
    if (m) return decodeURIComponent(m.slice(name.length + 1))
  }
  return null
}

/** Treść żądania do Wycen: wszystkie materiały, ilość null = brak skali (Wyceny ją pominą i policzą). */
export function importBody(planName: string, materials: MaterialRow[]) {
  return {
    plan_name: (planName || 'Plan').slice(0, 200),
    source: 'planer' as const,
    lines: materials.map((m) => ({
      group: m.group, name: m.name, unit: m.unit, note: m.note,
      quantity: m.qty === null ? null : String(m.qty),
    })),
  }
}

async function errorText(r: Response): Promise<string> {
  try {
    const b = (await r.json()) as { detail?: unknown }
    if (typeof b.detail === 'string') return b.detail
  } catch {
    /* treść nie-JSON */
  }
  if (r.status === 401) return 'Sesja Werkora wygasła – zaloguj się ponownie'
  if (r.status === 403) return 'Brak uprawnień do edycji wycen'
  return `Błąd serwera (${r.status})`
}

/** Zlecenia z Wycen (otwarte – bez zakończonych, odrzuconych i zarchiwizowanych). */
export async function listJobs(fetchFn: typeof fetch = fetch): Promise<EstimateJob[]> {
  const status = 'new,in_progress,ready,sent,awaiting,accepted,in_execution'
  const r = await fetchFn(`/api/projects?status=${status}`, { credentials: 'same-origin', headers: { Accept: 'application/json' } })
  if (!r.ok) throw new Error(await errorText(r))
  return (await r.json()) as EstimateJob[]
}

export async function sendMaterials(jobId: number, planName: string, materials: MaterialRow[],
                                    fetchFn: typeof fetch = fetch, cookie?: string): Promise<ImportResult> {
  const r = await fetchFn(`/api/projects/${jobId}/plan-import`, {
    method: 'POST', credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json', Accept: 'application/json', 'X-CSRF-Token': csrfToken(cookie) ?? '' },
    body: JSON.stringify(importBody(planName, materials)),
  })
  if (!r.ok) throw new Error(await errorText(r))
  return (await r.json()) as ImportResult
}

/** Statusy zleceń, które Wyceny odrzucą przy wysyłce (zablokowane – najpierw „Wróć do wyceny”). */
export const LOCKED_STATUSES = ['sent', 'accepted', 'in_execution']

export function isLocked(j: EstimateJob): boolean {
  return LOCKED_STATUSES.includes(j.status)
}

/** Zlecenia pasujące do wpisanego tekstu (numer, nazwa, klient; bez rozróżniania wielkości liter i polskich znaków). */
export function filterJobs(jobs: EstimateJob[], query: string): EstimateJob[] {
  const norm = (t: string) => t.toLocaleLowerCase('pl').normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/ł/g, 'l')
  const q = norm(query.trim())
  if (!q) return jobs
  return jobs.filter((j) => norm([j.number, j.name, j.client_name ?? ''].join(' ')).includes(q))
}
