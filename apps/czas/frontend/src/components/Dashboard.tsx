import { ActionIcon, Anchor, Badge, Card, Group, Loader, Progress, SimpleGrid, Stack, Text } from '@mantine/core'
import { IconChevronLeft, IconChevronRight } from '@tabler/icons-react'
import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api, fmtDate } from '../api'
import { monthLabel, shiftMonth } from '../records'
import { fmtMin } from '../timesheet'
import { TONE } from '../theme'

export type DashboardData = {
  month: string
  locked: boolean
  pending_timesheets: number
  today: {
    employees_active: number
    absent_today: { employee_name: string; leave_type: string; date_to: string }[]
    timesheets_submitted: number
    tasks_overdue: number
    projects_budget: { id: number; name: string; total_minutes: number; budget_minutes: number; percent: number }[]
  }
  hours: { worked_minutes: number; approved_minutes: number }
  overtime: {
    overtime_minutes: number
    overtime_50_minutes: number
    overtime_100_minutes: number
    by_employee: { employee_name: string; minutes: number }[]
    source: 'records' | 'estimate'
  }
  costs: {
    status: 'frozen' | 'provisional'
    estimated: boolean
    amount_pln: string
    employer_cost_pln: string | null
    missing_rates: string[]
  } | null
}

const nf = new Intl.NumberFormat('pl-PL', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const pln = (v: string) => `${nf.format(Number(v))} zł`

function Stat({ label, value, sub, link, color }: { label: string; value: string | number; sub?: string; link?: string; color?: string }) {
  const body = (
    <Card withBorder padding="sm" h="100%">
      <Text size="xs" c="dimmed" tt="uppercase" fw={600}>{label}</Text>
      <Text fz={24} fw={700} c={color}>{value}</Text>
      {sub && <Text size="xs" c="dimmed">{sub}</Text>}
    </Card>
  )
  return link ? <Anchor component={Link} to={link} underline="never" c="inherit">{body}</Anchor> : body
}

function thisMonth(): string {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`
}

/** Pulpit szefa i kadr: dziś oraz wybrany miesiąc. Kwoty kosztów przychodzą tylko dla szefa (D-06). */
export default function Dashboard() {
  const [month, setMonth] = useState(thisMonth)
  const q = useQuery({ queryKey: ['dashboard', month], queryFn: () => api<DashboardData>(`/dashboard?month=${month}`) })
  const d = q.data
  return (
    <Stack gap="sm" data-testid="dashboard">
      {d && (
        <>
          <SimpleGrid cols={{ base: 2, sm: 4 }} spacing="sm">
            <Stat label="Pracownicy" value={d.today.employees_active} sub="aktywni dziś" link="/pracownicy" />
            <Stat label="Nieobecni dziś" value={d.today.absent_today.length} link="/urlopy-kadry"
                  sub={d.today.absent_today.slice(0, 2).map((a) => a.employee_name).join(', ') || 'wszyscy w pracy'} />
            <Stat label="Karty do zatwierdzenia" value={d.today.timesheets_submitted} link="/zatwierdzanie"
                  color={d.today.timesheets_submitted ? TONE.warning : undefined} />
            <Stat label="Zadania po terminie" value={d.today.tasks_overdue} link="/projekty"
                  color={d.today.tasks_overdue ? TONE.danger : undefined} />
          </SimpleGrid>
          {d.today.absent_today.length > 0 && (
            <Card withBorder padding="sm">
              <Text fw={600} size="sm" mb={4}>Nieobecni dziś</Text>
              {d.today.absent_today.map((a, i) => (
                <Text key={i} size="sm">{a.employee_name} · {a.leave_type} · do {fmtDate(a.date_to)}</Text>
              ))}
            </Card>
          )}
          {d.today.projects_budget.length > 0 && (
            <Card withBorder padding="sm">
              <Text fw={600} size="sm" mb={6}>Projekty blisko lub ponad budżetem godzin</Text>
              <Stack gap={6}>
                {d.today.projects_budget.map((p) => (
                  <div key={p.id}>
                    <Group justify="space-between" gap="xs">
                      <Anchor component={Link} to={`/projekty/${p.id}`} size="sm">{p.name}</Anchor>
                      <Text size="sm" c={p.percent >= 100 ? TONE.danger : TONE.warning}>
                        {fmtMin(p.total_minutes)} z {fmtMin(p.budget_minutes)} ({p.percent}%)
                      </Text>
                    </Group>
                    <Progress size="xs" value={Math.min(p.percent, 100)} color={p.percent >= 100 ? TONE.danger : TONE.warning} />
                  </div>
                ))}
              </Stack>
            </Card>
          )}
        </>
      )}
      <Group justify="space-between" mt="xs">
        <Group gap={4}>
          <ActionIcon variant="subtle" aria-label="Poprzedni miesiąc" onClick={() => setMonth(shiftMonth(month, -1))}>
            <IconChevronLeft size={18} />
          </ActionIcon>
          <Text fw={600}>{monthLabel(month)}</Text>
          <ActionIcon variant="subtle" aria-label="Następny miesiąc" onClick={() => setMonth(shiftMonth(month, 1))}>
            <IconChevronRight size={18} />
          </ActionIcon>
        </Group>
        {d && (
          <Badge variant="light" color={d.locked ? TONE.success : TONE.neutral} component={Link} to={`/miesiac/${month}`} style={{ cursor: 'pointer' }}>
            {d.locked ? 'Miesiąc zablokowany' : 'Miesiąc otwarty'}
          </Badge>
        )}
      </Group>
      {q.isLoading && <Loader size="sm" />}
      {d && (
        <SimpleGrid cols={{ base: 1, sm: d.costs ? 3 : 2 }} spacing="sm">
          <Stat label="Godziny w miesiącu" value={fmtMin(d.hours.worked_minutes)}
                sub={`zatwierdzone ${fmtMin(d.hours.approved_minutes)}${d.pending_timesheets ? ` · karty do uzupełnienia: ${d.pending_timesheets}` : ''}`}
                link={`/miesiac/${month}`} />
          <Card withBorder padding="sm">
            <Text size="xs" c="dimmed" tt="uppercase" fw={600}>
              Nadgodziny{d.overtime.source === 'estimate' ? ' (szacunek)' : ''}
            </Text>
            <Text fz={24} fw={700}>{fmtMin(d.overtime.overtime_minutes)}</Text>
            <Text size="xs" c="dimmed">
              50%: {fmtMin(d.overtime.overtime_50_minutes)} · 100%: {fmtMin(d.overtime.overtime_100_minutes)}
            </Text>
            {d.overtime.by_employee.map((e) => (
              <Group key={e.employee_name} justify="space-between" gap="xs">
                <Text size="xs">{e.employee_name}</Text>
                <Text size="xs">{fmtMin(e.minutes)}</Text>
              </Group>
            ))}
          </Card>
          {d.costs && (
            <Stat label={`Koszty pracy${d.costs.status === 'frozen' ? '' : ' (szacunek)'}`} value={pln(d.costs.amount_pln)}
                  link={`/koszty/${month}`} color={d.costs.missing_rates.length ? TONE.warning : undefined}
                  sub={d.costs.missing_rates.length ? `brak kursu: ${d.costs.missing_rates.join(', ')} – pobierz w raporcie kosztów`
                    : d.costs.employer_cost_pln ? `z narzutem pracodawcy ${pln(d.costs.employer_cost_pln)}` : undefined} />
          )}
        </SimpleGrid>
      )}
    </Stack>
  )
}
