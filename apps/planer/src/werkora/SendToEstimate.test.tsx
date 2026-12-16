import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { MaterialRow } from '../reports/summary'
import { SendToEstimate } from './SendToEstimate'

const jobs = [{ id: 5, number: 'W/1', name: 'Dom', client_name: 'Kowalski', status: 'new' }]
const link = { project_id: 5, project_number: 'W/1', project_name: 'Dom', status: 'new', locked: false, section_id: 9, section_name: 'Projektowanie: Parter', items: 6 }
const json = (d: unknown) => new Response(JSON.stringify(d), { status: 200, headers: { 'Content-Type': 'application/json' } })
const rows: MaterialRow[] = [{ group: 'przewody', name: 'YDYp', unit: 'm', qty: 10, note: '' }]

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  localStorage.clear()
})

describe('okno „Do Wycen” – ostrzeżenie przed zastąpieniem sekcji', () => {
  it('ostrzega, gdy plan jest już w wybranym zleceniu, i wysyła plan_uid; po wysyłce zapamiętuje zlecenie planu', async () => {
    const calls: { url: string; init?: RequestInit }[] = []
    vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
      calls.push({ url: String(url), init })
      if (String(url).startsWith('/api/plan-links')) return json([link])
      if (String(url).startsWith('/api/projects?')) return json(jobs)
      return json({ project_id: 5, section_id: 9, matched: 0, manual: 1, skipped: 0, replaced: true, replaced_items: 6, section_name: 'Projektowanie: Parter' })
    }))
    render(<SendToEstimate planName="Parter" planId="p_test" materials={rows} onClose={() => undefined} />)
    const select = await screen.findByTestId('estimate-job')
    await waitFor(() => expect(screen.getByRole('option', { name: /ten plan jest już w zleceniu/ })).toBeTruthy())
    expect(screen.queryByTestId('replace-warning')).toBeNull()
    fireEvent.change(select, { target: { value: '5' } })
    expect((await screen.findByTestId('replace-warning')).textContent).toBe('Zastąpi sekcję „Projektowanie: Parter” w zleceniu W/1 Dom; ręczne zmiany w tej sekcji zostaną utracone.')
    fireEvent.click(screen.getByTestId('btn-send-estimate'))
    expect(await screen.findByText(/Zastąpiono sekcję/)).toBeTruthy()
    const post = calls.find((c) => c.init?.method === 'POST')!
    const uid = JSON.parse(String(post.init!.body)).plan_uid as string
    expect(uid).toMatch(/^[0-9a-f-]{36}$/)
    expect(calls.some((c) => c.url.includes(`plan_uid=${uid}`))).toBe(true)
    const state = JSON.parse(localStorage.getItem('werkora.plans.v1')!) as Record<string, { uid: string; estimateProjectId: number }>
    expect(state.p_test).toMatchObject({ uid, estimateProjectId: 5 })
  })

  it('bez wcześniejszej sekcji nie ostrzega', async () => {
    vi.stubGlobal('fetch', vi.fn(async (url: string) => (String(url).startsWith('/api/plan-links') ? json([]) : json(jobs))))
    render(<SendToEstimate planName="Parter" planId="p_test2" materials={rows} onClose={() => undefined} />)
    fireEvent.change(await screen.findByTestId('estimate-job'), { target: { value: '5' } })
    expect(screen.queryByTestId('replace-warning')).toBeNull()
    expect(screen.getByTestId('btn-send-estimate').textContent).toBe('Wyślij')
  })
})
