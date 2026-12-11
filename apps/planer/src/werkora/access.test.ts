import { describe, expect, it, vi } from 'vitest'
import { CACHE_KEY, OFFLINE_DAYS, decide, fetchPlatform, loginUrl, readCache, writeCache, type Cached } from './access'
import type { WerkoraModule } from './ModuleSwitcher'

const P: WerkoraModule = { code: 'PROJECTS', name: 'Projektowanie', path: '/plan/', color: '#166534', role: 'designer' }
const T: WerkoraModule = { code: 'TIME', name: 'Czas pracy', path: '/czas/', color: '#1D4ED8', role: 'employee' }
const DAY = 24 * 3600 * 1000
const NOW = Date.UTC(2026, 11, 12)
const cached = (daysAgo: number, modules = [T, P]): Cached => ({ modules, userName: 'Karol', tenantName: 'Firma', checkedAt: NOW - daysAgo * DAY })

function memoryStorage(): Storage {
  const m = new Map<string, string>()
  return {
    get length() {
      return m.size
    },
    clear: () => m.clear(),
    getItem: (k) => m.get(k) ?? null,
    key: (i) => [...m.keys()][i] ?? null,
    removeItem: (k) => void m.delete(k),
    setItem: (k, v) => void m.set(k, v),
  }
}

describe('Werkora: dostęp do Projektowania', () => {
  it('online z modułem – dostęp i zapamiętanie', () => {
    const a = decide({ kind: 'ok', modules: [T, P], userName: 'Karol', tenantName: 'Firma' }, null, NOW)
    expect(a).toMatchObject({ kind: 'granted', offline: false })
    const s = memoryStorage()
    writeCache(a, s)
    expect(readCache(s)?.checkedAt).toBe(NOW)
  })

  it('online bez modułu – blokada i usunięcie zapamiętanego dostępu', () => {
    const s = memoryStorage()
    s.setItem(CACHE_KEY, JSON.stringify(cached(1)))
    const a = decide({ kind: 'ok', modules: [T], userName: 'K', tenantName: null }, readCache(s), NOW)
    expect(a.kind).toBe('no-module')
    writeCache(a, s)
    expect(readCache(s)).toBeNull()
  })

  it('brak sesji – logowanie, zapamiętany dostęp nie pomaga', () => {
    expect(decide({ kind: 'unauthenticated' }, cached(0), NOW).kind).toBe('login')
  })

  it(`bez sieci – dostęp do ${OFFLINE_DAYS} dni od ostatniego potwierdzenia`, () => {
    expect(decide({ kind: 'offline' }, cached(OFFLINE_DAYS), NOW)).toMatchObject({ kind: 'granted', offline: true })
    expect(decide({ kind: 'offline' }, cached(OFFLINE_DAYS + 0.01), NOW).kind).toBe('offline-expired')
    expect(decide({ kind: 'offline' }, null, NOW).kind).toBe('offline-expired')
    expect(decide({ kind: 'offline' }, cached(1, [T]), NOW).kind).toBe('offline-expired')
  })

  it('odpowiedzi serwera', async () => {
    const res = (status: number, body: unknown = {}) => vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status }))
    expect(await fetchPlatform(res(200, { modules: [P], user: { name: 'K' }, tenant: { name: 'F' } }))).toEqual({ kind: 'ok', modules: [P], userName: 'K', tenantName: 'F' })
    expect((await fetchPlatform(res(401))).kind).toBe('unauthenticated')
    expect((await fetchPlatform(res(403))).kind).toBe('unauthenticated')
    expect((await fetchPlatform(res(502))).kind).toBe('offline')
    expect((await fetchPlatform(vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))).kind).toBe('offline')
  })

  it('logowanie wraca do Projektowania', () => {
    expect(loginUrl('/plan/')).toBe('/login?next=%2Fplan%2F')
  })
})
