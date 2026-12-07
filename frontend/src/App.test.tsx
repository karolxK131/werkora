import { screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import { renderApp } from './test/render'

const me = (role: string, permissions: string[], extra = {}) => ({
  id: 1,
  email: 'a@firma.pl',
  name: 'Anna',
  role,
  active: true,
  must_change_password: false,
  last_login_at: null,
  permissions,
  company_name: 'Firma',
  ...extra,
})

function mockFetch(body: unknown) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => new Response(JSON.stringify(body), { headers: { 'content-type': 'application/json' } })),
  )
}

afterEach(() => {
  vi.unstubAllGlobals()
  document.cookie = 'kadry_csrf=; Max-Age=0; path=/'
})

describe('App', () => {
  it('bez sesji pokazuje logowanie', () => {
    renderApp(<App />)
    expect(screen.getByText('Zaloguj się, aby kontynuować')).toBeTruthy()
  })

  it('menu zależy od uprawnień', async () => {
    document.cookie = 'kadry_csrf=x; path=/'
    mockFetch(me('EMPLOYEE', ['authenticated', 'report.export']))
    renderApp(<App />)
    await waitFor(() => expect(screen.getByText('Dzień dobry, Anna')).toBeTruthy())
    expect(screen.queryByText('Użytkownicy')).toBeNull()
    expect(screen.getByText('Moje konto')).toBeTruthy()
  })

  it('szef widzi zarządzanie użytkownikami', async () => {
    document.cookie = 'kadry_csrf=x; path=/'
    mockFetch(me('OWNER', ['authenticated', 'user.manage', 'settings.manage']))
    renderApp(<App />)
    await waitFor(() => expect(screen.getByText('Użytkownicy')).toBeTruthy())
    expect(screen.getByText('Ustawienia firmy')).toBeTruthy()
  })

  it('hasło startowe wymusza zmianę hasła', async () => {
    document.cookie = 'kadry_csrf=x; path=/'
    mockFetch(me('EMPLOYEE', ['authenticated'], { must_change_password: true }))
    renderApp(<App />)
    await waitFor(() => expect(screen.getByText('Ustaw własne hasło')).toBeTruthy())
  })
})
