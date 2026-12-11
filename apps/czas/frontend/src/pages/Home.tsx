import { Alert, Anchor, Button, Card, Group, Stack, Text, Title } from '@mantine/core'
import { IconAlertOctagon, IconAlertTriangle, IconInfoCircle } from '@tabler/icons-react'
import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api, ROLE_LABELS } from '../api'
import Dashboard from '../components/Dashboard'
import type { LeaveRequest } from '../leave'
import { monthLabel, type RecordItem, type Reminder } from '../records'
import { iso, mondayOf, type Timesheet, type TimesheetListItem, TS_STATUS, fmtMin, weekLabel } from '../timesheet'
import { can, useMe } from '../useMe'
import { TONE } from '../theme'

// Panel startowy: przypomnienia, bieżąca karta pracownika, liczba kart do zatwierdzenia, własne ewidencje.
// Szef, administrator i księgowość widzą dodatkowo pulpit (components/Dashboard).
export default function Home() {
  const { data: me } = useMe()
  const [monday] = useState(() => mondayOf(iso(new Date())))
  const mine = useQuery({
    queryKey: ['my-ts', monday],
    queryFn: () => api<Timesheet>(`/me/timesheets/${monday}`),
    enabled: !!me?.employee_id,
    retry: false,
  })
  const approver = can(me, 'timesheet.approve')
  const pending = useQuery({
    queryKey: ['timesheets', 'submitted'],
    queryFn: () => api<TimesheetListItem[]>('/timesheets?status=submitted'),
    enabled: approver,
  })
  const leaveApprover = can(me, 'leave.approve')
  const leavePending = useQuery({
    queryKey: ['leave-requests', 'submitted'],
    queryFn: () => api<LeaveRequest[]>('/leave/requests?status=submitted'),
    enabled: leaveApprover,
  })
  const reminders = useQuery({ queryKey: ['reminders'], queryFn: () => api<Reminder[]>('/me/reminders') })
  const myRecords = useQuery({
    queryKey: ['my-records'],
    queryFn: () => api<RecordItem[]>('/me/time-records'),
    enabled: !!me?.employee_id,
    retry: false,
  })
  if (!me) return null
  const board = can(me, 'records.confirm')
  const COLOR = { error: TONE.danger, warning: TONE.warning, info: TONE.info } as const
  const ICON = { error: IconAlertOctagon, warning: IconAlertTriangle, info: IconInfoCircle } as const
  const LEVEL = { error: 'pilne', warning: 'uwaga', info: 'informacja' } as const
  return (
    <Stack maw={board ? 960 : 720}>
      <Title order={2}>Dzień dobry, {me.name}</Title>
      <Text c="dimmed">
        {me.company_name} · {ROLE_LABELS[me.role]}
      </Text>
      {(reminders.data ?? []).length > 0 && (
        <Alert variant="light" color={reminders.data!.some((r) => r.level !== 'info') ? TONE.warning : TONE.info}
               title="Do zrobienia">
          <Stack gap={4}>
            {reminders.data!.map((r) => (
              <Group key={r.kind + r.message} gap={6} wrap="nowrap">
                {(() => {
                  // Ikona zamiast samej kropki w kolorze – poziom ważności czytelny bez rozróżniania barw.
                  const Icon = ICON[r.level]
                  return <Icon size={16} color={`var(--mantine-color-${COLOR[r.level]}-text)`} aria-label={LEVEL[r.level]} style={{ flexShrink: 0 }} />
                })()}
                {r.link ? (
                  <Anchor size="sm" component={Link} to={r.link}>
                    {r.message}
                  </Anchor>
                ) : (
                  <Text size="sm">{r.message}</Text>
                )}
              </Group>
            ))}
          </Stack>
        </Alert>
      )}
      {board && <Dashboard />}
      {me.employee_id && (
        <Card withBorder>
          <Text fw={600}>Karta czasu – {weekLabel(monday)}</Text>
          {mine.data && (
            <Text size="sm" c="dimmed" mt={4}>
              {TS_STATUS[mine.data.status].label} · {fmtMin(mine.data.total_minutes)}
            </Text>
          )}
          <Group mt="sm">
            <Button component={Link} to="/karta">
              {mine.data?.can_edit ? 'Uzupełnij tydzień' : 'Otwórz kartę'}
            </Button>
          </Group>
        </Card>
      )}
      {(myRecords.data ?? []).length > 0 && (
        <Card withBorder>
          <Text fw={600}>Moja ewidencja czasu pracy</Text>
          <Stack gap={2} mt={4}>
            {myRecords.data!.slice(0, 6).map((r) => (
              <Anchor key={r.id} size="sm" href={`/api/v1/me/time-records/${r.id}/export?format=pdf`}>
                {monthLabel(r.period_month)} (PDF)
              </Anchor>
            ))}
          </Stack>
        </Card>
      )}
      {approver && !board && (
        <Card withBorder>
          <Text fw={600}>Karty do zatwierdzenia: {pending.data?.length ?? '…'}</Text>
          <Group mt="sm">
            <Button variant="light" component={Link} to="/zatwierdzanie">
              Przejdź do zatwierdzania
            </Button>
          </Group>
        </Card>
      )}
      {leaveApprover && (leavePending.data?.length ?? 0) > 0 && (
        <Card withBorder>
          <Text fw={600}>Wnioski urlopowe do decyzji: {leavePending.data!.length}</Text>
          <Group mt="sm">
            <Button variant="light" component={Link} to="/urlopy-kadry">
              Rozpatrz wnioski
            </Button>
          </Group>
        </Card>
      )}
    </Stack>
  )
}
