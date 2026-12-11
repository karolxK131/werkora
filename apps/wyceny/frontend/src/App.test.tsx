import { fireEvent, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App, { TenantSwitcher } from './App'
import { api, isLoggedIn, logout } from './api'
import ForcePasswordChange from './components/ForcePasswordChange'
import { renderApp } from './test/render'

afterEach(() => vi.unstubAllGlobals())

describe('routing (React Router 7)', () => {
  it('bez sesji przekierowuje na ekran logowania', async () => {
    renderApp(<App />, '/projekty')
    expect(await screen.findByRole('button', { name: /zaloguj/i })).toBeTruthy()
  })
})

describe('wymuszona zmiana hasła (E1-05)', () => {
  it('nie wysyła żądania, gdy hasła się różnią', async () => {
    const fetchMock = vi.fn()
    vi.stubGlobal('fetch', fetchMock)
    renderApp(<ForcePasswordChange email="a@b.pl" />)
    fireEvent.change(screen.getByLabelText(/obecne hasło/i), { target: { value: 'Stare-1234' } })
    fireEvent.change(screen.getByLabelText(/^nowe hasło/i), { target: { value: 'Nowe-Haslo-2026' } })
    fireEvent.change(screen.getByLabelText(/powtórz/i), { target: { value: 'Inne-Haslo-2026' } })
    fireEvent.click(screen.getByRole('button', { name: /zmień hasło/i }))
    expect(await screen.findByText(/nie są takie same/i)).toBeTruthy()
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('pokazuje komunikat serwera przy odrzuconym haśle', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ detail: 'To hasło jest publicznie znane – wybierz inne' }), { status: 400 }),
    )
    vi.stubGlobal('fetch', fetchMock)
    renderApp(<ForcePasswordChange email="a@b.pl" />)
    fireEvent.change(screen.getByLabelText(/obecne hasło/i), { target: { value: 'Admin12345' } })
    fireEvent.change(screen.getByLabelText(/^nowe hasło/i), { target: { value: 'Admin12345' } })
    fireEvent.change(screen.getByLabelText(/powtórz/i), { target: { value: 'Admin12345' } })
    fireEvent.click(screen.getByRole('button', { name: /zmień hasło/i }))
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1))
    expect(fetchMock.mock.calls[0][0]).toBe('/api/auth/change-password')
    expect(await screen.findByText(/publicznie znane/i)).toBeTruthy()
  })
})

describe('sesja w cookie i CSRF (etap 4a)', () => {
  afterEach(() => {
    document.cookie = 'wyceny_csrf=; Max-Age=0; path=/'
  })

  it('zapis wysyła token CSRF z cookie, odczyt nie; brak tokenu w localStorage', async () => {
    document.cookie = 'wyceny_csrf=abc123; path=/'
    const ok = () => new Response(JSON.stringify({ ok: true }), { status: 200, headers: { 'Content-Type': 'application/json' } })
    const fetchMock = vi.fn().mockImplementation(() => Promise.resolve(ok()))
    vi.stubGlobal('fetch', fetchMock)
    await api('/projects')
    await api('/clients', { body: { name: 'x' } })
    expect(fetchMock.mock.calls[0][1].headers['X-CSRF-Token']).toBeUndefined()
    expect(fetchMock.mock.calls[1][1].headers['X-CSRF-Token']).toBe('abc123')
    expect(fetchMock.mock.calls[1][1].headers.Authorization).toBeUndefined()
    expect(fetchMock.mock.calls[1][1].credentials).toBe('same-origin')
    expect(localStorage.length).toBe(0)
    expect(isLoggedIn()).toBe(true)
  })

  it('wylogowanie usuwa sesję na serwerze i znacznik w przeglądarce', async () => {
    document.cookie = 'wyceny_csrf=abc123; path=/'
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ ok: true }), { status: 200, headers: { 'Content-Type': 'application/json' } }))
    vi.stubGlobal('fetch', fetchMock)
    await logout()
    expect(fetchMock.mock.calls[0][0]).toBe('/api/auth/logout')
    expect(fetchMock.mock.calls[0][1].method).toBe('POST')
    expect(isLoggedIn()).toBe(false)
  })

  it('zmiana hasła nie zapisuje tokenu w przeglądarce', async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ ok: true }), { status: 200, headers: { 'Content-Type': 'application/json' } }))
    vi.stubGlobal('fetch', fetchMock)
    renderApp(<ForcePasswordChange email="a@b.pl" />)
    fireEvent.change(screen.getByLabelText(/obecne hasło/i), { target: { value: 'Stare-1234' } })
    fireEvent.change(screen.getByLabelText(/^nowe hasło/i), { target: { value: 'Nowe-Haslo-2026' } })
    fireEvent.change(screen.getByLabelText(/powtórz/i), { target: { value: 'Nowe-Haslo-2026' } })
    fireEvent.click(screen.getByRole('button', { name: /zmień hasło/i }))
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1))
    expect(localStorage.length).toBe(0)
  })
})

describe('wybór firmy (etap 3)', () => {
  const tenants = [
    { id: 'a', name: 'Firma A', role: 'owner' },
    { id: 'b', name: 'Firma B', role: 'estimator' },
  ]

  it('przy jednej firmie nie pokazuje wyboru', () => {
    renderApp(<TenantSwitcher me={{ tenant_id: 'a', tenants: tenants.slice(0, 1) }} />)
    expect(screen.queryByLabelText('Firma')).toBeNull()
  })

  it('zmiana firmy wysyła żądanie (firma zmieniana w sesji na serwerze)', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ user: {} }), { status: 200, headers: { 'Content-Type': 'application/json' } }),
    )
    vi.stubGlobal('fetch', fetchMock)
    renderApp(<TenantSwitcher me={{ tenant_id: 'a', tenants }} />)
    fireEvent.click(screen.getByRole('textbox', { name: 'Firma' }))
    fireEvent.click(await screen.findByText('Firma B'))
    await waitFor(() => expect(fetchMock).toHaveBeenCalled())
    expect(fetchMock.mock.calls[0][0]).toBe('/api/session/tenant')
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({ tenant_id: 'b' })
  })
})
