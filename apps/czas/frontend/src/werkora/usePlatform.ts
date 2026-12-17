import { useQuery } from '@tanstack/react-query'
import { WERKORA, fetchPlatformMe, fetchPlatformMembers } from './mode'

/** Werkora: konto platformy (ta sama odpowiedź co przełącznik modułów w App.tsx). */
export function usePlatformMe() {
  return useQuery({ queryKey: ['platform-me'], queryFn: fetchPlatformMe, enabled: WERKORA, staleTime: 60_000 })
}

/** Czy osoba może dodawać konta i nadawać role w Werkorze (właściciel / administrator firmy). */
export function usePlatformAdmin(): boolean {
  const role = usePlatformMe().data?.tenant?.role
  return role === 'owner' || role === 'admin'
}

/** Osoby firmy z rolami w modułach – tylko dla administratora (inni dostaliby 403). */
export function usePlatformMembers(enabled: boolean) {
  return useQuery({ queryKey: ['platform-members'], queryFn: fetchPlatformMembers, enabled: WERKORA && enabled, staleTime: 30_000, retry: false })
}
