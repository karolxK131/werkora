// Werkora – tryb wspólnego programu (build z VITE_WERKORA=1, aplikacja pod /czas/ na domenie platformy).
// Logowanie, wylogowanie i lista modułów należą do platformy (backend Wycen); Czas pracy tylko z nich korzysta.
import type { WerkoraModule } from './ModuleSwitcher'

export const WERKORA = import.meta.env.VITE_WERKORA === '1'

/** Cookie CSRF platformy (w produkcji z przedrostkiem __Host-). */
export const PLATFORM_CSRF_COOKIES = ['__Host-wyceny_csrf', 'wyceny_csrf']

export function readCookie(names: string[], cookies = document.cookie): string | null {
  const all = cookies.split('; ')
  for (const n of names) {
    const m = all.find((c) => c.startsWith(`${n}=`))
    if (m) return decodeURIComponent(m.slice(n.length + 1))
  }
  return null
}

/** Adres logowania platformy z powrotem do bieżącego miejsca w Czasie pracy. */
export function platformLoginUrl(loc: Pick<Location, 'pathname' | 'search'> = window.location): string {
  const back = loc.pathname.startsWith('/czas/') ? loc.pathname + loc.search : '/czas/'
  return `/login?next=${encodeURIComponent(back)}`
}

export type PlatformMe = {
  user: { id: number; name: string; email: string }
  tenant: { id: string; name: string; role: string } | null
  modules: WerkoraModule[]
}

export async function fetchPlatformMe(): Promise<PlatformMe> {
  const r = await fetch('/api/platform/me', { credentials: 'same-origin' })
  if (!r.ok) throw new Error(`platform ${r.status}`)
  return r.json()
}

export async function platformLogout(): Promise<void> {
  const t = readCookie(PLATFORM_CSRF_COOKIES)
  try {
    await fetch('/api/auth/logout', {
      method: 'POST',
      credentials: 'same-origin',
      headers: t ? { 'X-CSRF-Token': t } : {},
    })
  } catch {
    /* sesja mogła już wygasnąć */
  }
}

/** Adres formularza „Nowa osoba” we wspólnych ustawieniach Werkora (z imieniem i e-mailem z kartoteki). */
export function addPersonUrl(name = '', email = ''): string {
  const q = new URLSearchParams({ dodaj: '1' })
  if (name) q.set('imie', name)
  if (email) q.set('email', email)
  return `/ustawienia/uzytkownicy?${q.toString()}`
}

/** Osoba z listy platformy (tylko dla właściciela i administratora firmy). */
export type PlatformMember = {
  user_id: number
  name: string
  email: string
  tenant_role: string
  active: boolean
  pending?: boolean
  modules: Record<string, string>
}

export async function fetchPlatformMembers(): Promise<PlatformMember[]> {
  const r = await fetch('/api/platform/members', { credentials: 'same-origin' })
  if (!r.ok) throw new Error(`platform ${r.status}`)
  return (await r.json()).members
}
