import { screen, waitFor } from '@testing-library/react'
import { Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { renderApp } from '../test/render'
import EmployeeDetail from './EmployeeDetail'

const terms = {
  id: 1,
  valid_from: '2025-01-01',
  valid_to: null,
  contract_type: 'UOP',
  contract_subtype: null,
  fte: '1.0000',
  working_time_system: 'podstawowy',
  settlement_months: 1,
  schedule_id: null,
  position_id: null,
  team_id: null,
  manager_user_id: null,
  requires_formal_record: true,
  leave_policy: 'kodeks',
  contractual_leave_days: null,
  change_reason: null,
}
const employee = {
  id: 7,
  first_name: 'Jan',
  last_name: 'Kowalski',
  employee_no: null,
  email: null,
  phone: null,
  status: 'active',
  contract_type: 'UOP',
  fte: '1.0000',
  position: 'Elektryk',
  team: null,
  team_id: null,
  manager_user_id: null,
  user_id: null,
  address_street: null,
  address_postal_code: null,
  address_city: null,
  cooperation_start: '2025-01-01',
  cooperation_end: null,
  prior_seniority_months: 0,
  education_seniority_months: 0,
  notes: null,
  current_terms: terms,
}

function mockApi(role: string, permissions: string[]) {
  document.cookie = 'kadry_csrf=x; path=/'
  const calls: string[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => {
      calls.push(url)
      const path = url.replace('/api/v1', '')
      const body =
        path === '/me'
          ? { id: 1, email: 'a@f.pl', name: 'A', role, active: true, must_change_password: false, last_login_at: null, permissions, company_name: 'F' }
          : path === '/employees/7'
            ? employee
            : path === '/employees/7/terms'
              ? [terms]
              : path === '/employees/7/pay-terms'
                ? [{ id: 1, component: 'base', pay_kind: 'hourly', unit: 'hour', amount: '22.0000', currency: 'EUR', cost_hourly_rate: null, employer_cost_factor: null, valid_from: '2025-01-01', valid_to: null, status: 'active', label: null }]
                : []
      return new Response(JSON.stringify(body), { headers: { 'content-type': 'application/json' } })
    }),
  )
  return calls
}

const page = () => (
  <Routes>
    <Route path="/pracownicy/:id" element={<EmployeeDetail />} />
  </Routes>
)

afterEach(() => {
  vi.unstubAllGlobals()
  document.cookie = 'kadry_csrf=; Max-Age=0; path=/'
})

describe('EmployeeDetail', () => {
  it('administrator nie widzi wynagrodzenia i nie pyta o nie serwera', async () => {
    const calls = mockApi('ADMIN', ['authenticated', 'employee.manage', 'user.manage'])
    renderApp(page(), '/pracownicy/7')
    await waitFor(() => expect(screen.getByText('Działania')).toBeTruthy())
    expect(screen.queryByText('Wynagrodzenie')).toBeNull()
    expect(calls.some((u) => u.includes('pay-terms'))).toBe(false)
  })

  it('szef widzi stawkę w walucie', async () => {
    mockApi('OWNER', ['authenticated', 'employee.manage', 'pay.view', 'pay.manage'])
    renderApp(page(), '/pracownicy/7')
    await waitFor(() => expect(screen.getByText('Wynagrodzenie')).toBeTruthy())
    await waitFor(() => expect(screen.getByText(/22,00 EUR/)).toBeTruthy())
  })
})
