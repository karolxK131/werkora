import { render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import { renderApp } from './test/render'
import { ModuleSwitcher, type WerkoraModule } from './werkora/ModuleSwitcher'

const MODULES: WerkoraModule[] = [
  { code: 'TIME', name: 'Czas pracy', path: '/czas/', color: '#1D4ED8', role: 'owner' },
  { code: 'ESTIMATE', name: 'Wyceny', path: '/', color: '#B45309', role: 'owner' },
  { code: 'PROJECTS', name: 'Projektowanie', path: '/plan/', color: '#166534', role: 'owner' },
]

describe('Werkora: przełącznik modułów', () => {
  it('pokazuje moduły z nazwami i zaznacza bieżący', () => {
    render(<ModuleSwitcher modules={MODULES} current="ESTIMATE" />)
    const nav = screen.getByRole('navigation', { name: 'Moduły Werkora' })
    expect(nav).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Czas pracy' }).getAttribute('href')).toBe('/czas/')
    expect(screen.getByRole('link', { name: 'Wyceny' }).getAttribute('aria-current')).toBe('page')
    expect(screen.getByRole('link', { name: 'Projektowanie' }).getAttribute('aria-current')).toBeNull()
  })

  it('przy jednym module nic nie rysuje (np. monter z samym Czasem pracy)', () => {
    const { container } = render(<ModuleSwitcher modules={[MODULES[0]]} current="TIME" />)
    expect(container.innerHTML).toBe('')
  })

  it('tryb kompaktowy: same ikony z nazwą dla czytników ekranu', () => {
    render(<ModuleSwitcher modules={MODULES} current="TIME" compact />)
    expect(screen.getByRole('link', { name: 'Projektowanie' })).toBeTruthy()
    expect(screen.queryByText('Projektowanie')).toBeNull()
  })
})

describe('Werkora: konto bez dostępu do Wycen', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('odsyła do modułów, które użytkownik ma', async () => {
    document.cookie = 'wyceny_csrf=x; path=/'
    const me = { id: 7, name: 'Monter', email: 'm@example.com', role: 'none', tenant_role: 'member', tenant_id: 't1', tenants: [], must_change_password: false }
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation((url: string) => {
        const path = String(url).replace(/^\/api/, '').split('?')[0]
        const body = path === '/auth/me' ? me : path === '/platform/me' ? { modules: [MODULES[0]] } : { detail: 'Brak' }
        return Promise.resolve(new Response(JSON.stringify(body), { status: body === me || path === '/platform/me' ? 200 : 403, headers: { 'Content-Type': 'application/json' } }))
      }),
    )
    renderApp(<App />, '/')
    expect(await screen.findByText('Wybierz moduł, z którego korzystasz:')).toBeTruthy()
    expect(screen.getByText('Witaj, Monter')).toBeTruthy()
    expect(screen.getByRole('link', { name: /Czas pracy/ }).getAttribute('href')).toBe('/czas/')
    expect(screen.getByText('Moje konto (imię, hasło, sesje)')).toBeTruthy()
    document.cookie = 'wyceny_csrf=; Max-Age=0; path=/'
  })
})

describe('Werkora: powrót do modułu po zalogowaniu', () => {
  it('przyjmuje tylko ścieżki modułów na tej samej domenie', async () => {
    const { nextModulePath } = await import('./pages/Login')
    expect(nextModulePath('?next=%2Fplan%2F')).toBe('/plan/')
    expect(nextModulePath('?next=/czas/karty')).toBe('/czas/karty')
    expect(nextModulePath('?next=https://zly.example')).toBeNull()
    expect(nextModulePath('?next=//zly.example/plan/')).toBeNull()
    expect(nextModulePath('?next=/plan/../admin')).toBeNull()
    expect(nextModulePath('?next=/api/auth/logout')).toBeNull()
    expect(nextModulePath('')).toBeNull()
    expect(nextModulePath('?next=%2Fprojekty%2F2')).toBe('/projekty/2') // ekran Wycen
    expect(nextModulePath('?next=/login')).toBeNull()
  })
})

describe('Werkora: dostęp do modułów (ustawienia)', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('pokazuje role w modułach i zmienia rolę monterowi', async () => {
    document.cookie = 'wyceny_csrf=x; path=/'
    const { default: ModuleAccess } = await import('./pages/ModuleAccess')
    const calls: { url: string; init?: RequestInit }[] = []
    const data = {
      modules: ['TIME', 'ESTIMATE', 'PROJECTS'],
      module_roles: { TIME: ['admin', 'manager', 'employee', 'accountant'], PROJECTS: ['designer', 'viewer'] },
      members: [
        { user_id: 1, name: 'Szef', email: 's@example.com', tenant_role: 'owner', active: true, modules: { TIME: 'admin', ESTIMATE: 'owner', PROJECTS: 'designer' } },
        { user_id: 7, name: 'Monter', email: 'm@example.com', tenant_role: 'member', active: true, modules: {} },
      ],
    }
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation((url: string, init?: RequestInit) => {
        calls.push({ url: String(url), init })
        const body = init?.method === 'PUT' ? { ok: true } : data
        return Promise.resolve(new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } }))
      }),
    )
    renderApp(<ModuleAccess />)
    expect(await screen.findByText('Monter')).toBeTruthy()
    expect(screen.getAllByText('Właściciel').length).toBe(1) // szef: Wyceny tylko do odczytu
    const select = screen.getByRole('textbox', { name: 'Czas pracy – Monter' })
    expect((select as HTMLInputElement).value).toBe('Brak dostępu')
    const { fireEvent } = await import('@testing-library/react')
    fireEvent.click(select)
    fireEvent.click(await screen.findByRole('option', { name: 'Pracownik' }))
    await vi.waitFor(() => expect(calls.some((c) => c.init?.method === 'PUT')).toBe(true))
    const put = calls.find((c) => c.init?.method === 'PUT')!
    expect(put.url).toContain('/platform/members/7/modules')
    expect(JSON.parse(String(put.init!.body))).toEqual({ module: 'TIME', role: 'employee' })
    document.cookie = 'wyceny_csrf=; Max-Age=0; path=/'
  })

  it('w kolumnie Wyceny nadaje rolę Monter (D-W6)', async () => {
    document.cookie = 'wyceny_csrf=x; path=/'
    const { default: ModuleAccess } = await import('./pages/ModuleAccess')
    const calls: { url: string; init?: RequestInit }[] = []
    const data = {
      modules: ['TIME', 'ESTIMATE'],
      module_roles: { TIME: ['admin', 'manager', 'employee', 'accountant'] },
      members: [{ user_id: 7, name: 'Jan Kowalski', email: 'jan@example.com', tenant_role: 'member', active: true, modules: { TIME: 'employee' } }],
    }
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation((url: string, init?: RequestInit) => {
        calls.push({ url: String(url), init })
        return Promise.resolve(new Response(JSON.stringify(init?.method === 'PUT' ? { ok: true } : data), { status: 200, headers: { 'Content-Type': 'application/json' } }))
      }),
    )
    renderApp(<ModuleAccess />)
    const { fireEvent } = await import('@testing-library/react')
    const select = await screen.findByRole('textbox', { name: 'Wyceny – Jan Kowalski' })
    expect((select as HTMLInputElement).value).toBe('Brak dostępu')
    fireEvent.click(select)
    fireEvent.click(await screen.findByRole('option', { name: 'Monter (tylko raport z budowy)' }))
    await vi.waitFor(() => expect(calls.some((c) => c.init?.method === 'PUT')).toBe(true))
    const put = calls.find((c) => c.init?.method === 'PUT')!
    expect(put.url).toContain('/auth/users/7')
    expect(JSON.parse(String(put.init!.body))).toMatchObject({ role: 'monter', email: 'jan@example.com', active: true, password: null })
    document.cookie = 'wyceny_csrf=; Max-Age=0; path=/'
  })

  it('dodaje osobę z rolami we wszystkich modułach i pokazuje hasło startowe', async () => {
    document.cookie = 'wyceny_csrf=x; path=/'
    const { default: ModuleAccess } = await import('./pages/ModuleAccess')
    const calls: { url: string; init?: RequestInit }[] = []
    const data = {
      modules: ['TIME', 'ESTIMATE', 'PROJECTS'],
      module_roles: { TIME: ['admin', 'manager', 'employee', 'accountant'], PROJECTS: ['designer', 'viewer'] },
      members: [],
    }
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation((url: string, init?: RequestInit) => {
        calls.push({ url: String(url), init })
        const body = init?.method === 'POST' ? { user_id: 9, name: 'Adam Nowak', email: 'adam@example.com', initial_password: 'abcd-EFGH-2345-jkmn' } : data
        return Promise.resolve(new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } }))
      }),
    )
    renderApp(<ModuleAccess />)
    const { fireEvent } = await import('@testing-library/react')
    fireEvent.click(await screen.findByRole('button', { name: 'Dodaj osobę' }))
    fireEvent.change(await screen.findByLabelText(/Imię i nazwisko/), { target: { value: 'Adam Nowak' } })
    fireEvent.change(screen.getByLabelText(/E-mail \(login\)/), { target: { value: 'adam@example.com' } })
    const buttons = screen.getAllByRole('button', { name: 'Dodaj osobę' })
    fireEvent.click(buttons[buttons.length - 1]!)
    await vi.waitFor(() => expect(calls.some((c) => c.init?.method === 'POST')).toBe(true))
    const post = calls.find((c) => c.init?.method === 'POST')!
    expect(post.url).toContain('/platform/members')
    // domyślnie „Monter na budowie”: Wyceny – Monter, Czas pracy – Pracownik, bez Projektowania, hasło z serwera
    expect(JSON.parse(String(post.init!.body))).toEqual({
      name: 'Adam Nowak', email: 'adam@example.com', role: 'monter', modules: { TIME: 'employee', PROJECTS: null }, password: null,
    })
    expect(await screen.findByText(/abcd-EFGH-2345-jkmn/)).toBeTruthy()
    document.cookie = 'wyceny_csrf=; Max-Age=0; path=/'
  })
})

describe('Realizacja: godziny z kart Czasu pracy (D-W7)', () => {
  afterEach(() => vi.unstubAllGlobals())
  const base = {
    project_id: 1, status: 'in_execution', currency: 'PLN', reports: 2, materials: [], workers: [], reported_workers: [],
    estimate: { net: '1000.00', material_cost: '300.00', labor_cost: '200.00', other_cost: '0', cost_total: '500', labor_hours: '10' },
  }
  const mount = async (actual: Record<string, unknown>, workers: unknown[] = []) => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({ ...base, workers, actual }), { status: 200, headers: { 'Content-Type': 'application/json' } })))
    const { ExecutionTab } = await import('./pages/project/ExecutionTab')
    renderApp(<ExecutionTab p={{ id: 1, status: 'in_execution' }} canEdit />)
  }

  it('bez zatwierdzonych kart pokazuje komunikat zamiast zera', async () => {
    await mount({ material_cost: '50.00', labor_cost: '0.00', cost_total: '50.00', labor_hours: '0.00', pending_hours: '5.00', reported_hours: '14.00', labor_message: 'Brak zatwierdzonych kart czasu pracy dla tego zlecenia' })
    expect((await screen.findAllByText('Brak zatwierdzonych kart czasu pracy dla tego zlecenia')).length).toBeGreaterThan(0)
    expect(screen.getByText(/Karty wysłane, jeszcze niezatwierdzone: 5/)).toBeTruthy()
    expect(screen.getByText(/Zgłoszone w raportach z budowy: 14/)).toBeTruthy()
  })

  it('z kartami pokazuje godziny i koszt z Czasu pracy oraz godziny pracowników', async () => {
    await mount({ material_cost: '50.00', labor_cost: '2111.00', cost_total: '2161.00', labor_hours: '54.00', pending_hours: '0.00', reported_hours: '14.00', labor_message: null },
      [{ name: 'Adam', approved_hours: '40.00', pending_hours: '5.00' }])
    expect(await screen.findByText('Godziny pracy (karty czasu)')).toBeTruthy()
    expect(screen.queryByText('Brak zatwierdzonych kart czasu pracy dla tego zlecenia')).toBeNull()
    expect(screen.getByText('Adam')).toBeTruthy()
    expect(screen.getByText(/5[,.]00 h do zatwierdzenia|5 h do zatwierdzenia/)).toBeTruthy()
  })
})
