import { describe, expect, it } from 'vitest'
import { PLATFORM_CSRF_COOKIES, platformLoginUrl, readCookie } from './mode'

describe('Werkora – tryb wspólnego programu', () => {
  it('czyta cookie CSRF platformy (najpierw __Host-)', () => {
    expect(readCookie(PLATFORM_CSRF_COOKIES, 'a=1; wyceny_csrf=x%20y')).toBe('x y')
    expect(readCookie(PLATFORM_CSRF_COOKIES, '__Host-wyceny_csrf=h; wyceny_csrf=x')).toBe('h')
    expect(readCookie(PLATFORM_CSRF_COOKIES, 'kadry_csrf=k')).toBeNull()
  })

  it('logowanie platformy wraca do bieżącej strony Czasu pracy', () => {
    expect(platformLoginUrl({ pathname: '/czas/grafik', search: '?t=1' })).toBe('/login?next=%2Fczas%2Fgrafik%3Ft%3D1')
    expect(platformLoginUrl({ pathname: '/', search: '' })).toBe('/login?next=%2Fczas%2F')
  })
})
