import { describe, expect, it, vi } from 'vitest'
import { csrfToken, importBody, sendMaterials } from './estimates'
import type { MaterialRow } from '../reports/summary'

const rows: MaterialRow[] = [
  { group: 'przewody', name: 'YDYp 3x1,5', unit: 'm', qty: 137, note: '' },
  { group: 'osprzęt', name: 'Gniazdo 2P+Z', unit: 'szt.', qty: null, note: 'brak skali' },
]

describe('Werkora: materiały do Wycen', () => {
  it('czyta token CSRF platformy (także z prefiksem __Host-)', () => {
    expect(csrfToken('a=1; wyceny_csrf=abc%3D')).toBe('abc=')
    expect(csrfToken('__Host-wyceny_csrf=x; wyceny_csrf=y')).toBe('x')
    expect(csrfToken('a=1')).toBeNull()
  })

  it('buduje treść z ilościami jako tekst, brak skali = null', () => {
    const b = importBody('', rows)
    expect(b.plan_name).toBe('Plan')
    expect(b.lines).toEqual([
      { group: 'przewody', name: 'YDYp 3x1,5', unit: 'm', note: '', quantity: '137' },
      { group: 'osprzęt', name: 'Gniazdo 2P+Z', unit: 'szt.', note: 'brak skali', quantity: null },
    ])
  })

  it('wysyła z nagłówkiem CSRF i zgłasza błąd serwera po polsku', async () => {
    const ok = vi.fn(async () => new Response(JSON.stringify({ project_id: 5, section_id: 9, matched: 1, manual: 0, skipped: 1 }), { status: 200 }))
    const res = await sendMaterials(5, 'Parter', rows, ok as unknown as typeof fetch, 'wyceny_csrf=t1')
    expect(res.section_id).toBe(9)
    const [url, init] = ok.mock.calls[0] as unknown as [string, RequestInit]
    expect(url).toBe('/api/projects/5/plan-import')
    expect((init.headers as Record<string, string>)['X-CSRF-Token']).toBe('t1')
    const denied = vi.fn(async () => new Response('{}', { status: 403 }))
    await expect(sendMaterials(5, 'P', rows, denied as unknown as typeof fetch, '')).rejects.toThrow('Brak uprawnień do edycji wycen')
  })
})

describe('lista zleceń w „Do Wycen”', () => {
  const jobs = [
    { id: 1, number: 'W/2026/001', name: 'Łazienka', client_name: 'Żółć Jan', status: 'new' },
    { id: 2, number: 'W/2026/002', name: 'Dom', client_name: null, status: 'in_execution' },
  ]
  it('szuka po numerze, nazwie i kliencie bez polskich znaków; blokuje zlecenia w realizacji', async () => {
    const m = await import('./estimates')
    expect(m.filterJobs(jobs, 'lazienka').map((j) => j.id)).toEqual([1])
    expect(m.filterJobs(jobs, 'zolc').map((j) => j.id)).toEqual([1])
    expect(m.filterJobs(jobs, '002').map((j) => j.id)).toEqual([2])
    expect(m.filterJobs(jobs, '  ').length).toBe(2)
    expect(jobs.map(m.isLocked)).toEqual([false, true])
  })
})

describe('„Do Wycen”: ponowne wysłanie zastępuje sekcję z tego planu (D-W8)', () => {
  const uid = '11111111-2222-4333-8444-555555555555'
  it('dołącza identyfikator planu do treści i do żądania', async () => {
    const m = await import('./estimates')
    expect(m.importBody('Parter', rows, uid).plan_uid).toBe(uid)
    expect('plan_uid' in m.importBody('Parter', rows)).toBe(false)
    const f = vi.fn(async () => new Response(JSON.stringify({ project_id: 5, section_id: 9, matched: 0, manual: 1, skipped: 0, replaced: true, replaced_items: 4 }), { status: 200 }))
    const res = await m.sendMaterials(5, 'Parter', rows, f as unknown as typeof fetch, 'wyceny_csrf=t1', uid)
    expect(res.replaced).toBe(true)
    const [, init] = f.mock.calls[0] as unknown as [string, RequestInit]
    expect(JSON.parse(String(init.body)).plan_uid).toBe(uid)
  })

  it('lista powiązań i tekst ostrzeżenia; błąd sieci nie blokuje wysyłki', async () => {
    const m = await import('./estimates')
    const link = { project_id: 5, project_number: 'W/1', project_name: 'Dom', status: 'new', locked: false, section_id: 9, section_name: 'Projektowanie: Parter', items: 6 }
    const ok = vi.fn(async () => new Response(JSON.stringify([link]), { status: 200 }))
    expect(await m.listPlanLinks(uid, ok as unknown as typeof fetch)).toEqual([link])
    expect(String((ok.mock.calls[0] as unknown as [string])[0])).toBe(`/api/plan-links?plan_uid=${uid}`)
    const down = vi.fn(async () => { throw new TypeError('offline') })
    expect(await m.listPlanLinks(uid, down as unknown as typeof fetch)).toEqual([])
    expect(m.replaceWarning(link)).toBe('Zastąpi sekcję „Projektowanie: Parter” w zleceniu W/1 Dom; ręczne zmiany w tej sekcji zostaną utracone.')
  })
})
