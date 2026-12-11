import { useQuery } from '@tanstack/react-query'
import { api, isLoggedIn, type Me } from './api'

export function useMe() {
  return useQuery({ queryKey: ['me'], queryFn: () => api<Me>('/me'), enabled: isLoggedIn(), staleTime: 60_000 })
}

export const can = (me: Me | undefined, perm: string) => !!me?.permissions.includes(perm)
