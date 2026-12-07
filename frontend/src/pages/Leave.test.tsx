import { fireEvent, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { fmtLeave } from '../leave'
import { renderApp } from '../test/render'
import Leave from './Leave'

const me = { id: 1, email: 'a@f.pl', name: 'Jan', role: 'EMPLOYEE', active: true, must_change_password: false,
  last_login_at: null, employee_id: 7, permissions: ['authenticated'], company_name: 'F' }
const types = [
  { id: 1, code: 'WYPOCZYNKOWY', name: 'Urlop wypoczynkowy', applies_to: ['UOP'], paid: true, has_entitlement: true,
    consumes_type_code: null, annual_limit_days: null, requires_approval: true, requires_document: false, staff_only: false },
  { id: 9, code: 'CHOROBA', name: 'Choroba (L4)', applies_to: ['UOP'], paid: true, has_entitlement: false,
    consumes_type_code: null, annual_limit_days: null, requires_approval: false, requires_document: true, staff_only: true },
]
const balance = { leave_type_id: 1, code: 'WYPOCZYNKOWY', name: 'Urlop wypoczynkowy', unit: 'minutes', year: 2026,
  entitled_minutes: 9600, carried_over_minutes: 0, adjustment_minutes: 0, used_minutes: 2400, planned_minutes: 0,
  remaining_minutes: 7200, day_minutes: 480, status: 'calculated' }

function mockApi() {
  document.cookie = 'kadry_csrf=x; path=/'
  const posts: { path: string; body: any }[] = []
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const path = url.replace('/api/v1', '').split('?')[0]
    let body: any = []
    if (init?.method === 'POST') posts.push({ path, body: JSON.parse(String(init.body)) })
    if (path === '/me') body = me
    else if (path === '/leave/types') body = types
    else if (path === '/me/leave/balances') body = [balance]
    else if (path === '/me/leave/requests/preview')
      body = { days: [], total_minutes: 2400, working_days: 5, balance, consumes_balance: null }
    else if (path === '/me/leave/requests' && init?.method === 'POST') body = { status: 'submitted' }
    return new Response(JSON.stringify(body), { headers: { 'content-type': 'application/json' } })
  }))
  return posts
}

afterEach(() => {
  vi.unstubAllGlobals()
  document.cookie = 'kadry_csrf=; Max-Age=0; path=/'
})

describe('Leave', () => {
  it('saldo w dniach pracownika (etat 1/2: dzień = 4 h)', () => {
    expect(fmtLeave(7200)).toBe('15 dni (120:00 h)')
    expect(fmtLeave(4800, 240)).toBe('20 dni (80:00 h)')
    expect(fmtLeave(480)).toBe('1 dzień (8:00 h)')
  })

  it('pokazuje saldo, podgląd wniosku i składa wniosek; choroby nie ma na liście pracownika', async () => {
    const posts = mockApi()
    renderApp(<Leave />, '/urlopy')
    await waitFor(() => expect(screen.getByText('15 dni (120:00 h)')).toBeTruthy())
    fireEvent.click(screen.getByRole('textbox', { name: 'Rodzaj' }))
    await waitFor(() => expect(screen.getByRole('option', { name: 'Urlop wypoczynkowy' })).toBeTruthy())
    expect(screen.queryByRole('option', { name: 'Choroba (L4)' })).toBeNull()
    fireEvent.click(screen.getByRole('option', { name: 'Urlop wypoczynkowy' }))
    fireEvent.change(screen.getByLabelText('Od'), { target: { value: '2026-12-14' } })
    fireEvent.change(screen.getByLabelText('Do'), { target: { value: '2026-12-18' } })
    await waitFor(() => expect(screen.getByText(/po wniosku zostanie 10 dni/)).toBeTruthy())
    fireEvent.click(screen.getByRole('button', { name: 'Złóż wniosek' }))
    await waitFor(() => expect(posts.some((p) => p.path === '/me/leave/requests')).toBe(true))
    const sent = posts.find((p) => p.path === '/me/leave/requests')!.body
    expect(sent).toMatchObject({ leave_type_id: 1, date_from: '2026-12-14', date_to: '2026-12-18' })
  })
})
