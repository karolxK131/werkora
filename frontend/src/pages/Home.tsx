import { Button, Card, Group, Stack, Text, Title } from '@mantine/core'
import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api, ROLE_LABELS } from '../api'
import type { LeaveRequest } from '../leave'
import { iso, mondayOf, type Timesheet, type TimesheetListItem, TS_STATUS, fmtMin, weekLabel } from '../timesheet'
import { can, useMe } from '../useMe'

// Panel startowy: bieżąca karta pracownika i liczba kart do zatwierdzenia. Dashboard administratora – etap 8.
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
  if (!me) return null
  return (
    <Stack maw={720}>
      <Title order={2}>Dzień dobry, {me.name}</Title>
      <Text c="dimmed">
        {me.company_name} · {ROLE_LABELS[me.role]}
      </Text>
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
      {approver && (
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
