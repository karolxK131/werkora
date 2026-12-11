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
