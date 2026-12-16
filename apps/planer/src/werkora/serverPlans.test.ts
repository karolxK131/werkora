import { describe, expect, it, vi } from 'vitest'
import { readSync, updateEntry, uploadPlan, SYNC_KEY } from './serverPlans'

function memStorage(): Storage {
  const m = new Map<string, string>()
  return {
    get length() { return m.size },
    clear: () => m.clear(), key: (i) => [...m.keys()][i] ?? null,
    getItem: (k) => m.get(k) ?? null, setItem: (k, v) => void m.set(k, v), removeItem: (k) => void m.delete(k),
  }
}

const bytes = new Uint8Array([0x50, 0x4b, 3, 4, 1])
const entry = { uid: '11111111-2222-4333-8444-555555555555', revision: 2, pending: false, name: 'Dom' }

describe('Werkora: plany na serwerze', () => {
  it('pamięta uid i rewizję projektu, uszkodzony stan = pusty', () => {
    const s = memStorage()
    const a = updateEntry('p_1', { name: 'Dom' }, s, null)
    expect(a.revision).toBe(0)
    expect(updateEntry('p_1', { name: 'Dom', revision: 3 }, s, null)).toEqual({ ...a, revision: 3 })
    expect(readSync(s, null).p_1?.uid).toBe(a.uid)
    s.setItem(SYNC_KEY, '{zepsute')
    expect(readSync(s, null)).toEqual({})
  })

  it('rewizja bazowa jest per karta: zapis w innej karcie nie podbija rewizji tej', () => {
    const shared = memStorage()
    const tab1 = memStorage()
    const tab2 = memStorage()
    updateEntry('p_1', { name: 'Dom', revision: 1 }, shared, tab1)
    // druga karta otwiera ten sam plan i zapisuje rewizję 2
    updateEntry('p_1', { name: 'Dom', revision: 2 }, shared, tab2)
    expect(readSync(shared, tab2).p_1?.revision).toBe(2)
    // pierwsza karta nadal startuje od swojej rewizji 1 – serwer zgłosi konflikt
    expect(readSync(shared, tab1).p_1?.revision).toBe(1)
  })

  it('zapis: rewizja w zapytaniu i CSRF, wynik zapisany', async () => {
    const f = vi.fn(async () => new Response(JSON.stringify({ revision: 3 }), { status: 200 }))
    expect(await uploadPlan(entry, bytes, 2, f as unknown as typeof fetch, 'wyceny_csrf=t')).toEqual({ kind: 'saved', revision: 3 })
    const [url, init] = f.mock.calls[0] as unknown as [string, RequestInit]
    expect(url).toBe(`/api/platform/plans/${entry.uid}?name=Dom&base_revision=2`)
    expect(init.method).toBe('PUT')
    expect((init.headers as Record<string, string>)['X-CSRF-Token']).toBe('t')
  })

  it('konflikt, brak sieci i błąd uprawnień', async () => {
    const conflict = vi.fn(async () => new Response(JSON.stringify({ revision: 5, detail: 'Zapisane przez Jan' }), { status: 409 }))
    expect(await uploadPlan(entry, bytes, 2, conflict as unknown as typeof fetch, '')).toEqual({ kind: 'conflict', revision: 5, detail: 'Zapisane przez Jan' })
    const offline = vi.fn(async () => { throw new TypeError('Failed to fetch') })
    expect(await uploadPlan(entry, bytes, 2, offline as unknown as typeof fetch, '')).toEqual({ kind: 'offline' })
    const gateway = vi.fn(async () => new Response('', { status: 502 }))
    expect((await uploadPlan(entry, bytes, 2, gateway as unknown as typeof fetch, '')).kind).toBe('offline')
    const denied = vi.fn(async () => new Response('{}', { status: 403 }))
    expect(await uploadPlan(entry, bytes, 2, denied as unknown as typeof fetch, '')).toEqual({ kind: 'error', message: 'Brak dostępu do modułu Projektowanie', sessionExpired: false })
    const expired = vi.fn(async () => new Response('', { status: 401 }))
    expect(await uploadPlan(entry, bytes, 2, expired as unknown as typeof fetch, '')).toMatchObject({ kind: 'error', sessionExpired: true })
  })

  it('zapis przekazuje powiązanie plan ↔ zlecenie (estimate_project_id), gdy jest znane', async () => {
    const f = vi.fn(async () => new Response(JSON.stringify({ revision: 1 }), { status: 200 }))
    await uploadPlan({ ...entry, revision: 0, estimateProjectId: 42 }, bytes, 0, f as unknown as typeof fetch, 'wyceny_csrf=t')
    expect(String((f.mock.calls[0] as unknown as [string])[0])).toContain('estimate_project_id=42')
    f.mockClear()
    await uploadPlan({ ...entry, revision: 0 }, bytes, 0, f as unknown as typeof fetch, 'wyceny_csrf=t')
    expect(String((f.mock.calls[0] as unknown as [string])[0])).not.toContain('estimate_project_id')
  })
})
