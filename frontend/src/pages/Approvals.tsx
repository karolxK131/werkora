import { Alert, Anchor, Badge, Button, Card, Checkbox, Group, Loader, SegmentedControl, Stack, Text, Title } from '@mantine/core'
import { IconChevronLeft, IconChevronRight, IconChecks } from '@tabler/icons-react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api, notifyError, notifyOk } from '../api'
import { addDays, fmtMin, iso, mondayOf, type TimesheetListItem, TS_STATUS, weekLabel } from '../timesheet'
import { TONE } from '../theme'

type Missing = { employee_id: number; employee_name: string; status: string | null }

/** Panel przełożonego: karty do zatwierdzenia (wszystkie tygodnie) i brakujące karty w wybranym tygodniu. */
export default function Approvals() {
  const qc = useQueryClient()
  const [tab, setTab] = useState('pending')
  const [week, setWeek] = useState(() => addDays(mondayOf(iso(new Date())), -7))
  const [picked, setPicked] = useState<number[]>([])
  const [busy, setBusy] = useState(false)
  const pending = useQuery({
    queryKey: ['timesheets', 'submitted'],
    queryFn: () => api<TimesheetListItem[]>('/timesheets?status=submitted'),
  })
  const missing = useQuery({
    queryKey: ['timesheets', 'missing', week],
    queryFn: () => api<Missing[]>(`/timesheets/missing?week_start=${week}`),
    enabled: tab === 'missing',
  })

  const clean = (pending.data ?? []).filter((t) => t.warnings_count === 0)
  const bulk = async () => {
    setBusy(true)
    try {
      const r = await api<{ approved: number[]; skipped: { id: number; reason: string }[] }>(
        '/timesheets/bulk-approve',
        { body: { ids: picked } },
      )
      notifyOk(`Zatwierdzono: ${r.approved.length}` + (r.skipped.length ? `, pominięto: ${r.skipped.length}` : ''))
      setPicked([])
      qc.invalidateQueries({ queryKey: ['timesheets'] })
    } catch (e) {
      notifyError(e)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Stack maw={820}>
      <Title order={2}>Zatwierdzanie kart</Title>
      <SegmentedControl value={tab} onChange={setTab} data={[
        { value: 'pending', label: `Do zatwierdzenia${pending.data ? ` (${pending.data.length})` : ''}` },
        { value: 'missing', label: 'Brakujące karty' },
      ]} />

      {tab === 'pending' && (
        <>
          {pending.isLoading && <Loader />}
          {pending.data?.length === 0 && <Text c="dimmed">Brak kart czekających na zatwierdzenie.</Text>}
          {clean.length > 0 && (
            <Group justify="space-between">
              <Checkbox label="Zaznacz karty bez ostrzeżeń"
                        checked={picked.length > 0 && picked.length === clean.length}
                        indeterminate={picked.length > 0 && picked.length < clean.length}
                        onChange={(e) => setPicked(e.currentTarget.checked ? clean.map((t) => t.id) : [])} />
              <Button leftSection={<IconChecks size={16} />} disabled={!picked.length} loading={busy} onClick={bulk}>
                Zatwierdź zaznaczone ({picked.length})
              </Button>
            </Group>
          )}
          {pending.data?.map((t) => (
            <Card key={t.id} withBorder padding="sm">
              <Group justify="space-between" wrap="nowrap">
                <Group gap="sm" wrap="nowrap">
                  <Checkbox aria-label={`Zaznacz ${t.employee_name}`} disabled={t.warnings_count > 0}
                            checked={picked.includes(t.id)}
                            onChange={(e) => setPicked(e.currentTarget.checked
                              ? [...picked, t.id] : picked.filter((x) => x !== t.id))} />
                  <div>
                    <Anchor component={Link} to={`/karty/${t.id}`} fw={600}>
                      {t.employee_name}
                    </Anchor>
                    <Text size="sm" c="dimmed">
                      {weekLabel(t.week_start)}
                    </Text>
                  </div>
                </Group>
                <Stack gap={2} align="flex-end">
                  <Text fw={600}>{fmtMin(t.total_minutes)}</Text>
                  {t.warnings_count > 0 && (
                    <Badge color={TONE.warning} variant="light" size="sm">
                      ostrzeżenia: {t.warnings_count}
                    </Badge>
                  )}
                </Stack>
              </Group>
            </Card>
          ))}
          {pending.data && pending.data.length > clean.length && (
            <Text size="xs" c="dimmed">
              Karty z ostrzeżeniami (nadgodziny, odpoczynek, praca w niedzielę/święto) zatwierdza się pojedynczo, po
              obejrzeniu.
            </Text>
          )}
        </>
      )}

      {tab === 'missing' && (
        <>
          <Group justify="space-between" wrap="nowrap">
            <Button variant="subtle" px="xs" aria-label="Poprzedni tydzień" onClick={() => setWeek(addDays(week, -7))}>
              <IconChevronLeft size={18} />
            </Button>
            <Text fw={600}>{weekLabel(week)}</Text>
            <Button variant="subtle" px="xs" aria-label="Następny tydzień" onClick={() => setWeek(addDays(week, 7))}>
              <IconChevronRight size={18} />
            </Button>
          </Group>
          {missing.isLoading && <Loader />}
          {missing.data?.length === 0 && <Alert color={TONE.success}>Wszystkie karty z tego tygodnia zostały wysłane.</Alert>}
          {missing.data?.map((m) => (
            <Group key={m.employee_id} justify="space-between">
              <Anchor component={Link} to={`/pracownicy/${m.employee_id}`}>
                {m.employee_name}
              </Anchor>
              <Badge variant="light" color={m.status ? TS_STATUS[m.status].color : TONE.neutral}>
                {m.status ? TS_STATUS[m.status].label : 'brak karty'}
              </Badge>
            </Group>
          ))}
        </>
      )}
    </Stack>
  )
}
