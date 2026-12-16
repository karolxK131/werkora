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
    expect(await screen.findByText('Nie masz dostępu do modułu Wyceny')).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Czas pracy' }).getAttribute('href')).toBe('/czas/')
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

  it('jednym kliknięciem daje rolę Monter w Wycenach (D-W6)', async () => {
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
    fireEvent.click(await screen.findByRole('button', { name: /Nadaj rolę Monter w Wycenach/ }))
    await vi.waitFor(() => expect(calls.some((c) => c.init?.method === 'PUT')).toBe(true))
    const put = calls.find((c) => c.init?.method === 'PUT')!
    expect(put.url).toContain('/auth/users/7')
    expect(JSON.parse(String(put.init!.body))).toMatchObject({ role: 'monter', email: 'jan@example.com', active: true })
    document.cookie = 'wyceny_csrf=; Max-Age=0; path=/'
  })
})
