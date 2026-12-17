import { screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { renderApp } from '../test/render'

// tryb Werkora (build VITE_WERKORA=1): podmieniamy tylko przełącznik trybu, reszta modułu bez zmian
vi.mock('../werkora/mode', async (orig) => ({ ...(await orig<typeof import('../werkora/mode')>()), WERKORA: true }))

const users = [
  { id: 1, email: 'szef@f.pl', name: 'Szef', role: 'OWNER', active: true, must_change_password: false, last_login_at: null, employee_id: null },
  { id: 2, email: 'jan@f.pl', name: 'Jan', role: 'EMPLOYEE', active: true, must_change_password: false, last_login_at: '2026-12-16T08:00:00Z', employee_id: 5 },
  { id: 3, email: 'ola@f.pl', name: 'Ola', role: 'EMPLOYEE', active: true, must_change_password: false, last_login_at: null, employee_id: null },
]
const members = [
  { user_id: 10, name: 'Jan', email: 'JAN@f.pl', tenant_role: 'monter', active: true, modules: { TIME: 'employee' } },
  { user_id: 11, name: 'Nowy Monter', email: 'nowy@f.pl', tenant_role: 'monter', active: true, pending: true, modules: { TIME: 'employee', ESTIMATE: 'monter' } },
  { user_id: 12, name: 'Tylko Wyceny', email: 'w@f.pl', tenant_role: 'estimator', active: true, modules: { ESTIMATE: 'estimator' } },
]

function mockApi(platformRole: string) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => {
      const body =
        url === '/api/platform/me'
          ? { user: { id: 1, name: 'Szef', email: 'szef@f.pl' }, tenant: { id: 't', name: 'F', role: platformRole }, modules: [] }
          : url === '/api/platform/members'
            ? platformRole === 'owner' ? { members } : { detail: 'Brak uprawnień' }
            : url.endsWith('/me')
              ? { ...users[0], permissions: ['authenticated', 'user.manage'], company_name: 'F', werkora: true }
              : users
      const status = url === '/api/platform/members' && platformRole !== 'owner' ? 403 : 200
      return new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } })
    }),
  )
}

afterEach(() => vi.unstubAllGlobals())

describe('Czas pracy w Werkorze: Użytkownicy', () => {
  it('szef firmy: przycisk dodania osoby, kartoteka i osoby, które jeszcze nie weszły', async () => {
    mockApi('owner')
    const { default: Users } = await import('./Users')
    renderApp(<Users />)
    await waitFor(() => expect(screen.getByText('Nowy Monter')).toBeTruthy())
    expect(screen.getByRole('link', { name: /Dodaj osobę/ }).getAttribute('href')).toBe('/ustawienia/uzytkownicy?dodaj=1')
    expect(screen.getByText('Czeka na 1. logowanie')).toBeTruthy()
    expect(screen.queryByText('Tylko Wyceny')).toBeNull() // bez roli w Czasie pracy
    expect(screen.getAllByText('Jan').length).toBe(1) // ten sam e-mail (bez względu na wielkość liter) – bez duplikatu
    expect(screen.getByRole('link', { name: 'Kartoteka' }).getAttribute('href')).toBe('/pracownicy/5')
    expect(screen.getByText('brak')).toBeTruthy()
  })

  it('administrator Czasu bez roli administratora firmy nie widzi przycisków Werkory', async () => {
    mockApi('member')
    const { default: Users } = await import('./Users')
    renderApp(<Users />)
    await waitFor(() => expect(screen.getByText('Ola')).toBeTruthy())
    expect(screen.queryByRole('link', { name: /Dodaj osobę/ })).toBeNull()
    expect(screen.getByText(/ustawia właściciel lub administrator firmy/)).toBeTruthy()
  })
})
