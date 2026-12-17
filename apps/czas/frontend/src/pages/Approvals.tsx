import { Alert, Anchor, Badge, Button, Card, Checkbox, Group, Loader, SegmentedControl, Stack, Text, TextInput, Title } from '@mantine/core'
import { IconChevronLeft, IconChevronRight, IconChecks } from '@tabler/icons-react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api, notifyError, notifyOk } from '../api'
import { addDays, fmtMin, iso, mondayOf, type TimesheetListItem, TS_STATUS, weekLabel } from '../timesheet'
import { TONE } from '../theme'

const PAGE = 200

type Missing = { employee_id: number; employee_name: string; status: string | null }

/** Panel przełożonego: karty do zatwierdzenia (wszystkie tygodnie) i brakujące karty w wybranym tygodniu. */
export default function Approvals() {
  const qc = useQueryClient()
  const [tab, setTab] = useState('pending')
  const [week, setWeek] = useState(() => addDays(mondayOf(iso(new Date())), -7))
  const [picked, setPicked] = useState<number[]>([])
  const [busy, setBusy] = useState(false)
  const [limit, setLimit] = useState(PAGE)
  const pending = useQuery({
    queryKey: ['timesheets', 'submitted', limit],
    queryFn: async () => {
      let total = 0
      const items = await api<TimesheetListItem[]>(`/timesheets?status=submitted&limit=${limit}`, {
        onHeaders: (h) => (total = Number(h.get('X-Total-Count') ?? 0)),
      })
      return { items, total: total || items.length }
    },
  })
  const missing = useQuery({
    queryKey: ['timesheets', 'missing', week],
    queryFn: () => api<Missing[]>(`/timesheets/missing?week_start=${week}`),
    enabled: tab === 'missing',
  })

  const items = pending.data?.items ?? []
  const total = pending.data?.total ?? 0
  const [zero, setZero] = useState<Missing | null>(null)
  const [reason, setReason] = useState('')
  const saveZero = async () => {
    if (!zero) return
    setBusy(true)
    try {
      await api('/timesheets/zero', { body: { employee_id: zero.employee_id, week_start: week, reason: reason.trim() } })
      notifyOk('Zapisano kartę bez pracy')
      setZero(null)
      setReason('')
      qc.invalidateQueries({ queryKey: ['timesheets'] })
    } catch (e) {
      notifyError(e)
    } finally {
      setBusy(false)
    }
  }
  const clean = items.filter((t) => t.warnings_count === 0)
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
        { value: 'pending', label: `Do zatwierdzenia${pending.data ? ` (${total})` : ''}` },
        { value: 'missing', label: 'Brakujące karty' },
      ]} />

      {tab === 'pending' && (
        <>
          {pending.isLoading && <Loader />}
          {pending.data && total === 0 && <Text c="dimmed">Brak kart czekających na zatwierdzenie.</Text>}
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
          {items.map((t) => (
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
          {items.length < total && (
            <Group justify="center">
              <Text size="sm" c="dimmed">
                Pokazano {items.length} z {total} kart (najstarsze tygodnie najpierw).
              </Text>
              <Button size="compact-sm" variant="light" loading={pending.isFetching}
                      onClick={() => setLimit(limit + PAGE)}>
                Pokaż więcej
              </Button>
            </Group>
          )}
          {pending.data && items.length > clean.length && (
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
              <Group gap="xs">
                <Badge variant="light" color={m.status ? TS_STATUS[m.status].color : TONE.neutral}>
                  {m.status ? TS_STATUS[m.status].label : 'brak karty'}
                </Badge>
                {!m.status && week < mondayOf(iso(new Date())) && (
                  <Button size="compact-xs" variant="default" onClick={() => setZero(m)}>
                    Bez pracy
                  </Button>
                )}
              </Group>
            </Group>
          ))}
          {zero && (
            <Card withBorder padding="sm">
              <Text size="sm" mb="xs">
                Wpisujesz kartę „bez pracy” dla: <b>{zero.employee_name}</b> ({weekLabel(week)}). Karta trafi do zatwierdzonych
                (z adnotacją w historii) i przestanie blokować zamknięcie miesiąca.
              </Text>
              <TextInput label="Powód" placeholder="np. urlop bezpłatny, brak zleceń" value={reason}
                         onChange={(e) => setReason(e.currentTarget.value)} maxLength={300} />
              <Group mt="xs" gap="xs">
                <Button size="compact-sm" disabled={reason.trim().length < 3} loading={busy} onClick={saveZero}>
                  Zapisz kartę bez pracy
                </Button>
                <Button size="compact-sm" variant="default" onClick={() => setZero(null)}>
                  Anuluj
                </Button>
              </Group>
            </Card>
          )}
        </>
      )}
    </Stack>
  )
}
