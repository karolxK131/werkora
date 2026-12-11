import { useQuery } from '@tanstack/react-query'
import { api, type Currency, type Position, type Schedule, type Team, type User } from './api'
import { can, useMe } from './useMe'

/** Słowniki organizacji do formularzy (zespoły, stanowiska, harmonogramy, kierownicy, waluty). */
export function useDicts() {
  const { data: me } = useMe()
  const teams = useQuery({ queryKey: ['teams'], queryFn: () => api<Team[]>('/org/teams') })
  const positions = useQuery({ queryKey: ['positions'], queryFn: () => api<Position[]>('/org/positions') })
  const schedules = useQuery({ queryKey: ['schedules'], queryFn: () => api<Schedule[]>('/org/schedules') })
  const users = useQuery({
    queryKey: ['users'],
    queryFn: () => api<User[]>('/users'),
    enabled: can(me, 'user.manage'),
  })
  const currencies = useQuery({
    queryKey: ['currencies'],
    queryFn: () => api<Currency[]>('/currency/currencies'),
    enabled: can(me, 'pay.view'),
  })
  const opt = (rows?: { id: number; name: string }[]) => (rows ?? []).map((r) => ({ value: String(r.id), label: r.name }))
  return {
    teams: teams.data ?? [],
    positions: positions.data ?? [],
    teamOptions: opt(teams.data),
    positionOptions: opt(positions.data),
    scheduleOptions: opt(schedules.data),
    schedules: schedules.data ?? [],
    managerOptions: (users.data ?? [])
      .filter((u) => u.active && ['OWNER', 'ADMIN', 'MANAGER'].includes(u.role))
      .map((u) => ({ value: String(u.id), label: u.name })),
    userName: (id: number | null) => users.data?.find((u) => u.id === id)?.name ?? (id ? `#${id}` : '–'),
    currencyOptions: (currencies.data ?? []).map((c) => ({ value: c.code, label: `${c.code} – ${c.name}` })),
  }
}
