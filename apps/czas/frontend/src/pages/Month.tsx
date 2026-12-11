import {
  ActionIcon,
  Alert,
  Anchor,
  Badge,
  Button,
  Card,
  Group,
  Loader,
  Menu,
  Modal,
  ScrollArea,
  SimpleGrid,
  Stack,
  Table,
  Text,
  Textarea,
  Title,
} from '@mantine/core'
import {
  IconChevronLeft,
  IconChevronRight,
  IconDownload,
  IconFileTypePdf,
  IconLock,
  IconLockOpen,
  IconChecks,
} from '@tabler/icons-react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, notifyError, notifyOk } from '../api'
import {
  hm,
  monthLabel,
  type MonthStatus,
  previousMonth,
  RECORD_STATUS,
  type RecordDetail,
  shiftMonth,
} from '../records'
import { TS_STATUS, weekLabel } from '../timesheet'
import { can, useMe } from '../useMe'
import { TONE } from '../theme'

const CONTRACT: Record<string, string> = { UOP: 'umowa o pracę', UZ: 'zlecenie', UOD: 'dzieło', B2B: 'B2B' }
const SHORT: Record<string, string> = { UOP: 'o pracę', UZ: 'zlecenie', UOD: 'dzieło', B2B: 'B2B' }
const fmtDate = (s: string) => new Date(s).toLocaleString('pl-PL', { dateStyle: 'short', timeStyle: 'short' })

/** Miesiąc: co blokuje zamknięcie, blokada / odblokowanie, ewidencje pracowników. */
export default function Month() {
  const { month: param } = useParams()
  const nav = useNavigate()
  const qc = useQueryClient()
  const { data: me } = useMe()
  const [fallback] = useState(() => previousMonth(new Date()))
  const month = param && /^\d{4}-\d{2}$/.test(param) ? param : fallback
  const [lockOpen, setLockOpen] = useState(false)
  const [unlockOpen, setUnlockOpen] = useState(false)
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const st = useQuery({ queryKey: ['period', month], queryFn: () => api<MonthStatus>(`/periods/${month}`) })
  const canLock = can(me, 'period.lock')
  const canConfirm = can(me, 'records.confirm')

  const run = async (fn: () => Promise<unknown>, ok: string) => {
    setBusy(true)
    try {
      await fn()
      notifyOk(ok)
      setLockOpen(false)
      setUnlockOpen(false)
      setReason('')
      qc.invalidateQueries({ queryKey: ['period', month] })
      qc.invalidateQueries({ queryKey: ['reminders'] })
    } catch (e) {
      notifyError(e)
    } finally {
      setBusy(false)
    }
  }
  const s = st.data
  const toConfirm = s?.records.filter((r) => r.status === 'generated').length ?? 0

  return (
    <Stack maw={1100}>
      <Group justify="space-between">
        <Title order={2}>Miesiąc i ewidencja</Title>
        {s && (
          <Badge size="lg" color={s.locked ? TONE.locked : TONE.neutral} variant={s.locked ? 'filled' : 'light'}
                 leftSection={s.locked ? <IconLock size={14} /> : undefined}>
            {s.locked ? 'Zablokowany' : 'Otwarty'}
          </Badge>
        )}
      </Group>
      <Group justify="center" gap="xs">
        <ActionIcon variant="subtle" aria-label="Poprzedni miesiąc" onClick={() => nav(`/miesiac/${shiftMonth(month, -1)}`)}>
          <IconChevronLeft size={18} />
        </ActionIcon>
        <Text fw={600} miw={180} ta="center">
          {monthLabel(month)}
        </Text>
        <ActionIcon variant="subtle" aria-label="Następny miesiąc" onClick={() => nav(`/miesiac/${shiftMonth(month, 1)}`)}>
          <IconChevronRight size={18} />
        </ActionIcon>
      </Group>
      {st.isLoading && <Loader />}
      {s && (
        <>
          <Card withBorder>
            <Group gap="lg">
              {(['draft', 'rejected', 'submitted', 'approved', 'locked'] as const).map((k) => (
                <Text key={k} size="sm">
                  {TS_STATUS[k].label}: <b>{s.counts[k] ?? 0}</b>
                </Text>
              ))}
              {!s.locked && (
                <Text size="sm" c={s.counts.missing ? TONE.danger : undefined}>
                  Brak karty: <b>{s.counts.missing ?? 0}</b>
                </Text>
              )}
            </Group>
            {s.locked && s.lock && (
              <Text size="sm" c="dimmed" mt="xs">
                Zablokował(a) {s.lock.locked_by ?? '–'} · {fmtDate(s.lock.locked_at)}. Dni miesiąca są tylko do
                odczytu w kartach i wnioskach.
              </Text>
            )}
            {!s.locked && !s.past && (
              <Text size="sm" c="dimmed" mt="xs">
                Miesiąc jeszcze trwa – zablokować można go po ostatnim dniu.
              </Text>
            )}
            {canLock && (
              <Group mt="sm">
                {!s.locked && (
                  <Button leftSection={<IconLock size={16} />} disabled={!s.can_lock} onClick={() => setLockOpen(true)}>
                    Zablokuj miesiąc
                  </Button>
                )}
                {s.locked && (
                  <Button variant="light" color={TONE.warning} leftSection={<IconLockOpen size={16} />}
                          onClick={() => setUnlockOpen(true)}>
                    Odblokuj
                  </Button>
                )}
              </Group>
            )}
          </Card>

          {!s.locked && (s.missing_rates ?? []).length > 0 && (
            <Alert color={TONE.danger} variant="light">
              Brak kursu waluty: {s.missing_rates!.join(', ')}. Pobierz kursy NBP albo wpisz kurs ręczny (Koszty
              pracy), potem zablokuj miesiąc.
            </Alert>
          )}
          {!s.locked && s.blockers.length > 0 && (
            <Card withBorder>
              <Text fw={600} mb="xs">
                Do uzupełnienia lub zatwierdzenia przed blokadą ({s.blockers.length})
              </Text>
              <Stack gap={4}>
                {s.blockers.map((b) => (
                  <Group key={`${b.employee_id}-${b.week_start}`} gap="sm" wrap="nowrap">
                    <Text size="sm" miw={180}>
                      {b.employee_name}
                    </Text>
                    <Text size="sm" c="dimmed" miw={170}>
                      {weekLabel(b.week_start)}
                    </Text>
                    {b.timesheet_id ? (
                      <Anchor size="sm" component={Link} to={`/karty/${b.timesheet_id}`}>
                        {TS_STATUS[b.status ?? 'draft']?.label ?? b.status}
                      </Anchor>
                    ) : (
                      <Badge color={TONE.danger} variant="light" size="sm">
                        brak karty
                      </Badge>
                    )}
                  </Group>
                ))}
              </Stack>
            </Card>
          )}

          {s.records.length > 0 && (
            <Card withBorder>
              <Group justify="space-between" mb="xs">
                <Text fw={600}>Ewidencje czasu pracy</Text>
                <Group gap="xs">
                  <Button size="xs" variant="light" leftSection={<IconDownload size={14} />} component="a"
                          href={`/api/v1/periods/${month}/export`}>
                    Zestawienie XLSX
                  </Button>
                  <Menu position="bottom-end" withinPortal>
                    <Menu.Target>
                      <Button size="xs" variant="light" leftSection={<IconDownload size={14} />}>
                        Do płac
                      </Button>
                    </Menu.Target>
                    <Menu.Dropdown>
                      <Menu.Item component="a" href={`/api/v1/periods/${month}/payroll-export?format=xlsx`}>
                        Zestawienie do płac (XLSX)
                      </Menu.Item>
                      <Menu.Item component="a" href={`/api/v1/periods/${month}/payroll-export?format=csv`}>
                        Zestawienie do płac (CSV)
                      </Menu.Item>
                    </Menu.Dropdown>
                  </Menu>
                  {canConfirm && toConfirm > 0 && (
                    <Button size="xs" leftSection={<IconChecks size={14} />} loading={busy}
                            onClick={() => run(() => api(`/periods/${month}/confirm-records`, { method: 'POST' }),
                              'Ewidencje potwierdzone')}>
                      Potwierdź wszystkie ({toConfirm})
                    </Button>
                  )}
                </Group>
              </Group>
              <ScrollArea>
                <Table striped highlightOnHover miw={900} fz="sm">
                  <Table.Thead>
                    <Table.Tr>
                      <Table.Th>Pracownik</Table.Th>
                      <Table.Th>Forma</Table.Th>
                      <Table.Th ta="right">Wymiar</Table.Th>
                      <Table.Th ta="right">Przepracowane</Table.Th>
                      <Table.Th ta="right">Noc</Table.Th>
                      <Table.Th ta="right">Nadg. 50%</Table.Th>
                      <Table.Th ta="right">Nadg. 100%</Table.Th>
                      <Table.Th ta="right">Nieobecności</Table.Th>
                      <Table.Th>Status</Table.Th>
                    </Table.Tr>
                  </Table.Thead>
                  <Table.Tbody>
                    {s.records.map((r) => (
                      <Table.Tr key={r.id}>
                        <Table.Td>
                          <Anchor component={Link} to={`/ewidencja/${r.id}`} style={{ whiteSpace: 'nowrap' }}>
                            {r.employee_name}
                          </Anchor>
                          {r.warnings_count > 0 && (
                            <Badge ml={6} size="xs" color={TONE.warning} variant="light">
                              uwagi: {r.warnings_count}
                            </Badge>
                          )}
                        </Table.Td>
                        <Table.Td style={{ whiteSpace: 'nowrap' }}>{SHORT[r.contract_type] ?? r.contract_type}</Table.Td>
                        <Table.Td ta="right">{hm(r.norm_minutes)}</Table.Td>
                        <Table.Td ta="right">{hm(r.worked_minutes)}</Table.Td>
                        <Table.Td ta="right">{hm(r.night_minutes)}</Table.Td>
                        <Table.Td ta="right">{hm(r.overtime_50_minutes)}</Table.Td>
                        <Table.Td ta="right">{hm(r.overtime_100_minutes)}</Table.Td>
                        <Table.Td ta="right">{hm(r.absence_minutes)}</Table.Td>
                        <Table.Td style={{ whiteSpace: 'nowrap' }}>
                          <Badge size="sm" variant="light" color={RECORD_STATUS[r.status].color}
                                 style={{ overflow: 'visible' }}>
                            {RECORD_STATUS[r.status].label}
                          </Badge>
                        </Table.Td>
                      </Table.Tr>
                    ))}
                  </Table.Tbody>
                </Table>
              </ScrollArea>
            </Card>
          )}
          {s.locked && s.records.length === 0 && <Text c="dimmed">Brak pracowników z umową w tym miesiącu.</Text>}

          {s.history.some((h) => h.unlocked_at) && (
            <Card withBorder>
              <Text fw={600} mb="xs">
                Historia odblokowań
              </Text>
              {s.history.filter((h) => h.unlocked_at).map((h) => (
                <Text key={h.unlocked_at} size="sm">
                  {fmtDate(h.unlocked_at!)} · {h.unlocked_by ?? '–'}: {h.unlock_reason}
                </Text>
              ))}
            </Card>
          )}
        </>
      )}

      <Modal opened={lockOpen} onClose={() => setLockOpen(false)} title={`Zablokować ${monthLabel(month)}?`}>
        <Stack>
          <Text size="sm">
            Dni tego miesiąca staną się tylko do odczytu w kartach czasu i wnioskach urlopowych. Dla każdego
            pracownika powstanie miesięczna ewidencja do potwierdzenia przez kadry. Odblokować można później, podając
            powód.
          </Text>
          <Group justify="flex-end">
            <Button variant="default" onClick={() => setLockOpen(false)}>
              Anuluj
            </Button>
            <Button loading={busy} leftSection={<IconLock size={16} />}
                    onClick={() => run(() => api(`/periods/${month}/lock`, { method: 'POST' }), 'Miesiąc zablokowany')}>
              Zablokuj
            </Button>
          </Group>
        </Stack>
      </Modal>
      <Modal opened={unlockOpen} onClose={() => setUnlockOpen(false)} title={`Odblokować ${monthLabel(month)}?`}>
        <Stack>
          <Text size="sm">
            Ewidencje tego miesiąca staną się nieaktualne. Po poprawkach zablokuj miesiąc ponownie – powstanie nowa
            wersja ewidencji.
          </Text>
          <Textarea label="Powód" required value={reason} maxLength={1000} autosize minRows={2}
                    onChange={(e) => setReason(e.currentTarget.value)} />
          <Group justify="flex-end">
            <Button variant="default" onClick={() => setUnlockOpen(false)}>
              Anuluj
            </Button>
            <Button color={TONE.warning} loading={busy} disabled={reason.trim().length < 3}
                    onClick={() => run(() => api(`/periods/${month}/unlock`, { body: { reason: reason.trim() } }),
                      'Miesiąc odblokowany')}>
              Odblokuj
            </Button>
          </Group>
        </Stack>
      </Modal>
    </Stack>
  )
}

/** Ewidencja jednego pracownika: dni, podsumowanie, uwagi, PDF/XLSX, potwierdzenie. */
export function RecordView() {
  const { id } = useParams()
  const qc = useQueryClient()
  const { data: me } = useMe()
  const [busy, setBusy] = useState(false)
  const q = useQuery({ queryKey: ['time-record', id], queryFn: () => api<RecordDetail>(`/time-records/${id}`) })
  const r = q.data
  if (q.isLoading) return <Loader />
  if (!r) return <Alert color={TONE.danger}>Nie znaleziono ewidencji.</Alert>
  const month = r.period_month.slice(0, 7)
  const uop = r.contract_type === 'UOP'
  const confirm = async () => {
    setBusy(true)
    try {
      await api(`/time-records/${r.id}/confirm`, { method: 'POST' })
      notifyOk('Ewidencja potwierdzona')
      qc.invalidateQueries({ queryKey: ['time-record', id] })
      qc.invalidateQueries({ queryKey: ['period', month] })
    } catch (e) {
      notifyError(e)
    } finally {
      setBusy(false)
    }
  }
  const summary: [string, string][] = uop
    ? [
        ['Wymiar', hm(r.norm_minutes)],
        ['Wymiar po nieobecnościach', hm(r.totals.norm_after_absences_minutes)],
        ['Przepracowane', hm(r.worked_minutes)],
        ['Noc', hm(r.night_minutes)],
        ['Niedziele', hm(r.sunday_minutes)],
        ['Święta', hm(r.holiday_minutes)],
        ['Nadgodziny dobowe', hm(r.overtime_daily_minutes)],
        ['Nadgodziny z przeciętnej tyg.', r.totals.period_end ? hm(r.overtime_weekly_minutes) : 'koniec okresu'],
        ['Nadgodziny 50%', hm(r.overtime_50_minutes)],
        ['Nadgodziny 100%', hm(r.overtime_100_minutes)],
        ...(r.totals.over_fte_minutes ? [['Ponad wymiar etatu', hm(r.totals.over_fte_minutes)] as [string, string]] : []),
      ]
    : [
        ['Przepracowane', hm(r.worked_minutes)],
        ['Dni pracy', String(r.totals.work_days)],
      ]
  return (
    <Stack maw={1000}>
      <Anchor component={Link} to={`/miesiac/${month}`} size="sm">
        ← {monthLabel(month)}
      </Anchor>
      <Group justify="space-between" align="flex-start">
        <div>
          <Title order={2}>{r.employee_name}</Title>
          <Text c="dimmed">
            Ewidencja za {monthLabel(month)} · {CONTRACT[r.contract_type] ?? r.contract_type}
            {uop && r.fte !== null && ` · etat ${r.fte}`}
            {uop && ` · okres od ${r.totals.period_start}`}
          </Text>
        </div>
        <Badge size="lg" variant="light" color={RECORD_STATUS[r.status].color}>
          {RECORD_STATUS[r.status].label}
        </Badge>
      </Group>
      <Group gap="xs">
        <Button size="xs" variant="light" leftSection={<IconFileTypePdf size={14} />} component="a"
                href={`/api/v1/time-records/${r.id}/export?format=pdf`}>
          PDF
        </Button>
        <Button size="xs" variant="light" leftSection={<IconDownload size={14} />} component="a"
                href={`/api/v1/time-records/${r.id}/export?format=xlsx`}>
          XLSX
        </Button>
        {can(me, 'records.confirm') && r.status === 'generated' && (
          <Button size="xs" leftSection={<IconChecks size={14} />} loading={busy} onClick={confirm}>
            Potwierdź ewidencję
          </Button>
        )}
      </Group>
      {r.confirmed_at && (
        <Text size="sm" c="dimmed">
          Potwierdził(a) {r.confirmed_by ?? '–'} · {fmtDate(r.confirmed_at)}
        </Text>
      )}
      {r.warnings.length > 0 && (
        <Alert color={TONE.warning} variant="light" title="Uwagi">
          <Stack gap={2}>
            {r.warnings.map((w, i) => (
              <Text key={i} size="sm">
                {w.message}
              </Text>
            ))}
          </Stack>
        </Alert>
      )}
      <SimpleGrid cols={{ base: 2, sm: 4, md: 5 }} spacing="xs">
        {summary.map(([k, v]) => (
          <Card key={k} withBorder padding="xs">
            <Text size="xs" c="dimmed">
              {k}
            </Text>
            <Text fw={600}>{v}</Text>
          </Card>
        ))}
        {r.totals.absences.map((a) => (
          <Card key={a.label} withBorder padding="xs">
            <Text size="xs" c="dimmed">
              {a.label}
            </Text>
            <Text fw={600}>
              {a.days} dni · {hm(a.minutes)}
            </Text>
          </Card>
        ))}
      </SimpleGrid>
      <ScrollArea>
        <Table miw={760} fz="sm" withTableBorder>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>Dzień</Table.Th>
              <Table.Th>Rodzaj</Table.Th>
              <Table.Th>Od–do</Table.Th>
              <Table.Th ta="right">Godz.</Table.Th>
              {uop && <Table.Th ta="right">Noc</Table.Th>}
              {uop && <Table.Th ta="right">Nadg.</Table.Th>}
              <Table.Th>Nieobecność</Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {r.days.map((d) => (
              <Table.Tr key={d.date} bg={d.sunday || d.holiday ? 'var(--mantine-color-gray-light)' : undefined}>
                <Table.Td style={{ whiteSpace: 'nowrap' }}>
                  {d.weekday} {d.date.slice(8, 10)}.{d.date.slice(5, 7)}
                </Table.Td>
                <Table.Td c={d.kind === 'brak wpisu' ? TONE.danger : undefined}>
                  {d.kind}
                  {d.holiday && d.kind !== 'święto' && ` (${d.holiday})`}
                  {d.holiday && d.kind === 'święto' && ` – ${d.holiday}`}
                </Table.Td>
                <Table.Td>{d.start ? `${d.start}–${d.end}` : ''}</Table.Td>
                <Table.Td ta="right">{d.worked ? hm(d.worked) : ''}</Table.Td>
                {uop && <Table.Td ta="right">{d.night ? hm(d.night) : ''}</Table.Td>}
                {uop && <Table.Td ta="right">{d.overtime ? hm(d.overtime) : ''}</Table.Td>}
                <Table.Td>{d.absence ? `${d.absence} · ${hm(d.absence_minutes)}` : ''}</Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      </ScrollArea>
      <Text size="xs" c="dimmed">
        Wersja {r.revision} · wygenerowana {fmtDate(r.generated_at)} ({r.generated_by ?? '–'}) · reguły{' '}
        {r.rules_version}
      </Text>
    </Stack>
  )
}
