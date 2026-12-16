import { fireEvent, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import { EmployeeProjectView } from './pages/project/EmployeeView'
import { Account, Users } from './pages/Settings'
import { renderApp } from './test/render'

// Odpowiedzi API w kształcie, jaki serwer wysyła po filtrze allowlisty employee (bez kosztów, marż, narzutów).
const json = (data: unknown, status = 200) => new Response(JSON.stringify(data), { status, headers: { 'Content-Type': 'application/json' } })

type Routes = Record<string, unknown>
function mockApi(routes: Routes) {
  const fetchMock = vi.fn().mockImplementation((url: string, init?: RequestInit) => {
    const method = init?.method || 'GET'
    const path = String(url).replace(/^\/api/, '').split('?')[0]
    const key = `${method} ${path}`
    if (key in routes) return Promise.resolve(json(routes[key]))
    if (path in routes && method === 'GET') return Promise.resolve(json(routes[path]))
    return Promise.resolve(json({ detail: 'Brak uprawnień' }, 403))
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}
const called = (fetchMock: ReturnType<typeof vi.fn>, path: string, method = 'GET') =>
  fetchMock.mock.calls.some(([u, init]) => String(u).startsWith(`/api${path}`) && (init?.method || 'GET') === method)

const employeeMe = { id: 5, name: 'Monter', email: 'monter@example.com', role: 'viewer', tenant_role: 'employee', tenant_id: 't1', tenants: [], must_change_password: false }
const ownerMe = { ...employeeMe, id: 1, name: 'Szef', email: 'szef@example.com', role: 'admin', tenant_role: 'owner' }

const employeeProject = {
  id: 1, number: 'W/2026/001', name: 'Dom testowy', status: 'in_progress', currency: 'PLN', is_demo: false,
  client: { name: 'Klient A' }, investment_address: 'ul. Próbna 1', updated_at: 'x',
  sections: [{ id: 1, name: 'Gniazda', items: [{ id: 7, name: 'Gniazdo 230 V', components: [{ kind: 'material', name: 'Puszka fi60', qty_per_unit: '1.0000', unit: 'szt' }] }] }],
  calculation: {
    net: '1000.00', vat_rate: '8.0000', vat: '80.00', gross: '1080.00', labor_hours: '12.5', duration_days: '1.6',
    sections: [{ id: '1', name: 'Gniazda', labor_hours: '12.5', value: '1000.00', items: [{ id: '7', name: 'Gniazdo 230 V', unit: 'szt', quantity: '10.0000', labor_hours: '12.5', unit_price: '100.00', value: '1000.00' }] }],
  },
}

beforeEach(() => {
  document.cookie = 'wyceny_csrf=tok; path=/'
})
afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  document.cookie = 'wyceny_csrf=; Max-Age=0; path=/'
})

describe('widok Pracownika (employee) – E4-07a', () => {
  it('projekt bez pól kosztowych renderuje się: ilości, roboczogodziny, cena sprzedaży, netto/VAT/brutto', async () => {
    mockApi({ '/offers': [{ id: 3, number: 'OF/1', gross: '1080.00', currency: 'PLN' }], '/projects/1/variants': [] })
    renderApp(<EmployeeProjectView p={employeeProject} />)
    expect(screen.getByText('Gniazdo 230 V')).toBeTruthy()
    expect(screen.getByText(/Puszka fi60/)).toBeTruthy()
    expect(screen.getByText(/Podgląd bez kosztów/)).toBeTruthy()
    expect(screen.getByText('Cena brutto')).toBeTruthy()
    expect(screen.queryByText(/marża/i)).toBeNull()
    expect(screen.queryByText(/koszt (całkowity|bezpośredni|materiałów|robocizny)/i)).toBeNull()
    expect(await screen.findByText('OF/1')).toBeTruthy()
  })

  it('edytor projektu pokazuje Pracownikowi podgląd i nie pyta o trasy kosztowe', async () => {
    const fetchMock = mockApi({ '/auth/me': employeeMe, '/projects/1': employeeProject, '/offers': [], '/projects/1/variants': [], '/app-config': { enabled_markets: ['PL'], currencies: ['PLN'], offer_languages: ['pl'], report_currency: 'PLN' } })
    renderApp(<App />, '/projekty/1')
    expect(await screen.findByText(/Podgląd bez kosztów/)).toBeTruthy()
    expect(screen.queryByText('Narzuty i kalkulacja')).toBeNull()
    expect(called(fetchMock, '/suppliers')).toBe(false)
    expect(called(fetchMock, '/surcharge-presets')).toBe(false)
    expect(called(fetchMock, '/auth/users')).toBe(false)
  })

  it('menu Pracownika nie ma Dostawców, a Ustawienia nie mają zakładki Użytkownicy', async () => {
    const fetchMock = mockApi({ '/auth/me': employeeMe, '/platform/me': { modules: [{ code: 'ESTIMATE', name: 'Wyceny', path: '/', color: '#B45309', role: 'employee' }] }, '/settings/company': { name: 'Firma', offer_validity_days: 30 }, '/app-config': { enabled_markets: ['PL'], currencies: ['PLN'], offer_languages: ['pl'], report_currency: 'PLN' } })
    renderApp(<App />, '/ustawienia/wyceny')
    expect((await screen.findAllByText('Moje konto')).length).toBeGreaterThan(0)
    expect(screen.queryByText('Dostawcy')).toBeNull()
    expect(screen.queryByText('Użytkownicy')).toBeNull()
    expect(screen.queryByText(/Domyślne narzuty/)).toBeNull()
    expect(called(fetchMock, '/auth/users')).toBe(false)
  })
})

describe('widok Montera (D-W6)', () => {
  const monterMe = { ...employeeMe, id: 9, name: 'Marek', role: 'viewer', tenant_role: 'monter' }
  const modules = { modules: [{ code: 'ESTIMATE', name: 'Wyceny', path: '/', color: '#B45309', role: 'monter' }] }

  it('po wejściu na panel trafia na /raport, menu ma tylko „Raport z budowy”, bez pytań o oferty i panel', async () => {
    const fetchMock = mockApi({
      '/auth/me': monterMe, '/platform/me': modules,
      '/site-reports/form': { sites: [{ id: 1, number: 'W/1', name: 'Dom', address: 'ul. A 1', status: 'in_execution' }], trades: [], workers: [], me: { id: 9, name: 'Marek' } },
      '/site-reports/mine': [], '/materials': { total: 0, items: [] },
    })
    renderApp(<App />, '/')
    expect(await screen.findByText(/Raport z budowy/)).toBeTruthy()
    await waitFor(() => expect(screen.queryByText('Panel główny')).toBeNull())
    expect(screen.queryByText('Oferty')).toBeNull()
    expect(screen.queryByText('Klienci')).toBeNull()
    expect(screen.queryByText('Materiały')).toBeNull()
    expect(called(fetchMock, '/dashboard')).toBe(false)
    expect(called(fetchMock, '/offers')).toBe(false)
    await waitFor(() => expect(called(fetchMock, '/site-reports/form')).toBe(true))
    expect(called(fetchMock, '/dashboard')).toBe(false)
  })

  it('panel pracownika bez kwot ofert i przychodu', async () => {
    mockApi({
      '/auth/me': employeeMe, '/platform/me': { modules: [{ code: 'ESTIMATE', name: 'Wyceny', path: '/', color: '#B45309', role: 'employee' }] },
      '/dashboard': { projects_total: 3, current_estimates: 1, sent_offers: 1, accepted: 1, rejected: 0, win_rate_pct: '50', by_status: {}, monthly: [], recent_projects: [], recent_offers: [], currency: 'PLN', excluded_other_currency: 0 },
    })
    renderApp(<App />, '/')
    expect(await screen.findByText('Panel główny')).toBeTruthy()
    expect(screen.queryByText(/Wartość przygotowanych ofert/)).toBeNull()
    expect(screen.queryByText(/Wartość zaakceptowanych zleceń/)).toBeNull()
  })
})

describe('członkowie firmy – E4-06/E4-07a', () => {
  const users = [
    { id: 1, name: 'Szef', email: 'szef@example.com', role: 'admin', tenant_role: 'owner', active: true },
    { id: 2, name: 'Ala', email: 'ala@example.com', role: 'estimator', tenant_role: 'estimator', active: true },
  ]

  it('pokazuje role w firmie, a właściciel może odebrać dostęp', async () => {
    const fetchMock = mockApi({ '/auth/me': ownerMe, '/auth/users': users, 'DELETE /auth/users/2': { ok: true } })
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    renderApp(<Users />)
    expect(await screen.findByText('Właściciel')).toBeTruthy()
    expect(screen.getByText('Kosztorysant (edycja)')).toBeTruthy()
    await waitFor(() => expect(called(fetchMock, '/auth/me')).toBe(true))
    await screen.findByText('Ty')
    fireEvent.click(screen.getByText('Ala'))
    expect(await screen.findByRole('button', { name: /przekaż firmę/i })).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: /odbierz dostęp/i }))
    await waitFor(() => expect(called(fetchMock, '/auth/users/2', 'DELETE')).toBe(true))
  })

  it('przekazanie firmy wysyła user_id na /api/tenant/transfer-owner', async () => {
    const fetchMock = mockApi({ '/auth/me': ownerMe, '/auth/users': users, 'POST /tenant/transfer-owner': { ok: true, owner_id: 2 } })
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    renderApp(<Users />)
    await screen.findByText('Ty')
    fireEvent.click(screen.getByText('Ala'))
    fireEvent.click(await screen.findByRole('button', { name: /przekaż firmę/i }))
    await waitFor(() => expect(called(fetchMock, '/tenant/transfer-owner', 'POST')).toBe(true))
    const call = fetchMock.mock.calls.find(([u]) => String(u) === '/api/tenant/transfer-owner')!
    expect(JSON.parse(call[1].body)).toEqual({ user_id: 2 })
  })

  it('właściciela nie da się usunąć ani zmienić mu roli z formularza', async () => {
    mockApi({ '/auth/me': ownerMe, '/auth/users': users })
    renderApp(<Users />)
    await screen.findByText('Ty')
    fireEvent.click(screen.getByText('szef@example.com'))
    expect(await screen.findByDisplayValue(/zmiana tylko przez przekazanie firmy/)).toBeTruthy()
    expect(screen.queryByRole('button', { name: /odbierz dostęp/i })).toBeNull()
  })
})

describe('wyloguj wszędzie – E4-07a', () => {
  it('kończy sesje na serwerze i czyści sesję w przeglądarce', async () => {
    const fetchMock = mockApi({ 'POST /auth/logout-all': { ok: true, ended: 3 } })
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    renderApp(<Account />)
    fireEvent.click(screen.getByRole('button', { name: /wyloguj wszędzie/i }))
    await waitFor(() => expect(called(fetchMock, '/auth/logout-all', 'POST')).toBe(true))
    await waitFor(() => expect(document.cookie).not.toContain('wyceny_csrf=tok'))
  })
})

describe('archiwum ofert – E5-02', () => {
  it('lista ofert pokazuje SHA-256 i oznaczenie oferty odtworzonej po aktualizacji', async () => {
    const { OfferTab } = await import('./pages/project/OfferTab')
    mockApi({
      '/auth/me': ownerMe,
      '/settings/company': { name: 'Firma' },
      '/app-config': { enabled_markets: ['PL'], currencies: ['PLN'], offer_languages: ['pl'], report_currency: 'PLN' },
      '/offers': [
        { id: 1, number: 'W/1/O1', kind: 'detailed', language: 'pl', issued_at: '2026-12-05T10:00:00Z', net: '100', currency: 'PLN', sha256: 'abcdef0123456789abcdef', reconstructed: false },
        { id: 2, number: 'W/1/O2', kind: 'simple', language: 'pl', issued_at: '2026-12-05T11:00:00Z', net: '90', currency: 'PLN', sha256: '99990123456789abcdef', reconstructed: true },
      ],
    })
    renderApp(<OfferTab p={{ id: 1, offer_language: 'pl', variant_group: null }} mut={vi.fn() as any} canEdit />)
    expect(await screen.findByText('W/1/O1')).toBeTruthy()
    expect(screen.getByText(/SHA-256 abcdef012345/)).toBeTruthy()
    expect(screen.getAllByText('odtworzona')).toHaveLength(1)
  })
})

describe('blokada i historia – E5-08', () => {
  it('baner blokady: „Wróć do wyceny” wysyła powód dopiero po jego wpisaniu', async () => {
    const { LockBanner } = await import('./pages/project/LockBanner')
    const fetchMock = mockApi({ '/auth/me': ownerMe, 'POST /projects/3/reopen': { id: 3, status: 'in_progress' } })
    renderApp(<LockBanner p={{ id: 3 }} canReopen />)
    expect(screen.getByText(/tylko do odczytu/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Wróć do wyceny' }))
    await screen.findByLabelText('Powód')
    const buttons = screen.getAllByRole('button', { name: 'Wróć do wyceny' })
    expect(buttons.length).toBe(2)
    const confirm = buttons[buttons.length - 1] as HTMLButtonElement
    expect(confirm.disabled).toBe(true)
    fireEvent.change(screen.getByLabelText('Powód'), { target: { value: 'klient zmienia zakres' } })
    expect(confirm.disabled).toBe(false)
    fireEvent.click(confirm)
    await waitFor(() => expect(called(fetchMock, '/projects/3/reopen', 'POST')).toBe(true))
    const body = JSON.parse(fetchMock.mock.calls.find(([u]) => String(u).includes('/reopen'))![1].body)
    expect(body).toEqual({ reason: 'klient zmienia zakres' })
  })

  it('baner bez uprawnień do edycji nie oferuje powrotu do wyceny', async () => {
    const { LockBanner } = await import('./pages/project/LockBanner')
    mockApi({ '/auth/me': ownerMe })
    renderApp(<LockBanner p={{ id: 3 }} canReopen={false} />)
    expect(screen.getByText(/tylko do odczytu/)).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Wróć do wyceny' })).toBeNull()
  })

  it('wersje: zatwierdzona ma znacznik i nie ma „Zatwierdź”; zablokowany projekt nie ma „Przywróć”', async () => {
    const { VersionsTab } = await import('./pages/project/VersionsTab')
    mockApi({ '/auth/me': ownerMe })
    const p = {
      id: 1, updated_at: 'x', variant_group: null,
      versions: [
        { id: 11, number: 2, label: 'robocza', created_at: '2026-12-05T10:00:00Z', status: 'draft', net: '10', gross: '12' },
        { id: 10, number: 1, label: 'oferta', created_at: '2026-12-05T09:00:00Z', status: 'approved', approved_at: '2026-12-05T09:00:00Z', net: '10', gross: '12' },
      ],
    }
    renderApp(<VersionsTab p={p} mut={vi.fn() as any} canEdit locked />)
    expect(screen.getByText('zatwierdzona')).toBeTruthy()
    expect(screen.getAllByRole('button', { name: 'Zatwierdź' })).toHaveLength(1)
    expect(screen.queryByRole('button', { name: 'Przywróć' })).toBeNull()
  })

  it('historia zmian ustawień pokazuje autora, starą i nową wartość', async () => {
    const { SettingsHistory } = await import('./pages/Settings')
    mockApi({
      '/auth/me': ownerMe,
      '/settings/history': [
        { id: 1, changed_at: '2026-12-05T10:00:00Z', user: 'Szef', entity: 'labor_trade', entity_key: '4', label: 'Elektromonter (PL)', action: 'update', field: 'hourly_rate', old_value: '80.00', new_value: '95.50' },
      ],
    })
    renderApp(<SettingsHistory />)
    expect(await screen.findByText('80')).toBeTruthy()
    expect(screen.getByText('95,5')).toBeTruthy()
    expect(screen.getByText('stawka godzinowa')).toBeTruthy()
    expect(screen.getByText('Szef')).toBeTruthy()
    expect(screen.getByText(/Elektromonter \(PL\)/)).toBeTruthy()
  })
})

describe('nowy układ: pasek boczny i archiwum ofert', () => {
  const offers = [{ id: 9, number: 'W/2026/001/O1', project_id: 1, project_name: 'Dom testowy', project_number: 'W/2026/001', project_status: 'sent', kind: 'detailed', language: 'pl', currency: 'PLN', issued_at: '2026-12-06T10:00:00Z', net: '1000.00', gross: '1080.00' }]

  it('strona Oferty pokazuje oferty wszystkich projektów; menu ma Bibliotekę z danymi do wycen', async () => {
    const fetchMock = mockApi({ '/auth/me': ownerMe, '/offers': offers })
    renderApp(<App />, '/oferty')
    expect(await screen.findByText('W/2026/001/O1')).toBeTruthy()
    expect(screen.getByText('Dom testowy')).toBeTruthy()
    expect(called(fetchMock, '/offers')).toBe(true)
    expect(screen.getAllByText('Biblioteka').length).toBeGreaterThan(0)
    expect(screen.getAllByText('Dostawcy').length).toBeGreaterThan(0)
  })

  it('employee nie widzi Dostawców w Bibliotece', async () => {
    mockApi({ '/auth/me': employeeMe, '/offers': offers })
    renderApp(<App />, '/oferty')
    expect(await screen.findByText('W/2026/001/O1')).toBeTruthy()
    expect(screen.queryByText('Dostawcy')).toBeNull()
    expect(screen.getAllByText('Robocizna (normy czasu)').length).toBeGreaterThan(0)
  })

  it('wspólny nagłówek Werkora: nazwa modułu, użytkownik z rolą i tryb nocny', async () => {
    mockApi({ '/auth/me': ownerMe, '/offers': [] })
    renderApp(<App />, '/oferty')
    expect(await screen.findByText('Werkora')).toBeTruthy()
    expect(screen.getByTestId('werkora-module-name').textContent).toBe('Wyceny')
    expect((await screen.findByTestId('werkora-user')).textContent).toContain('Właściciel')
    expect(screen.getByRole('button', { name: 'Tryb nocny' })).toBeTruthy()
  })
})
