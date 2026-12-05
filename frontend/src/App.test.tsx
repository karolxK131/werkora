import { fireEvent, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App, { TenantSwitcher } from './App'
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

describe('zmiana hasła zapisuje nowy token (sesje unieważniane)', () => {
  it('po udanej zmianie zapisuje access_token z odpowiedzi', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({ ok: true, access_token: 'nowy-token' }), { status: 200, headers: { 'Content-Type': 'application/json' } })))
    renderApp(<ForcePasswordChange email="a@b.pl" />)
    fireEvent.change(screen.getByLabelText(/obecne hasło/i), { target: { value: 'Stare-1234' } })
    fireEvent.change(screen.getByLabelText(/^nowe hasło/i), { target: { value: 'Nowe-Haslo-2026' } })
    fireEvent.change(screen.getByLabelText(/powtórz/i), { target: { value: 'Nowe-Haslo-2026' } })
    fireEvent.click(screen.getByRole('button', { name: /zmień hasło/i }))
    await waitFor(() => expect(localStorage.getItem('wyceny_token')).toBe('nowy-token'))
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

  it('zmiana firmy wysyła żądanie i zapisuje nowy token', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ access_token: 'token-firmy-b' }), { status: 200, headers: { 'Content-Type': 'application/json' } }),
    )
    vi.stubGlobal('fetch', fetchMock)
    renderApp(<TenantSwitcher me={{ tenant_id: 'a', tenants }} />)
    fireEvent.click(screen.getByRole('textbox', { name: 'Firma' }))
    fireEvent.click(await screen.findByText('Firma B'))
    await waitFor(() => expect(localStorage.getItem('wyceny_token')).toBe('token-firmy-b'))
    expect(fetchMock.mock.calls[0][0]).toBe('/api/session/tenant')
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({ tenant_id: 'b' })
  })
})
