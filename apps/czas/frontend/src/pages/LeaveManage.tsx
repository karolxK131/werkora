import {
  Alert,
  Button,
  Card,
  Code,
  Group,
  Loader,
  Modal,
  NumberInput,
  SegmentedControl,
  Select,
  Stack,
  Table,
  Text,
  Textarea,
  Title,
} from '@mantine/core'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api, type EmployeeListItem, notifyError, notifyOk } from '../api'
import { type Entitlement, entitlementDays, fmtLeave, type LeaveRequest } from '../leave'
import { fmtMin } from '../timesheet'
import { can, useMe } from '../useMe'
import { RequestCard, RequestForm } from './Leave'
import { TONE } from '../theme'

/** Przełożony i kadry: wnioski do decyzji, wpis nieobecności (L4) i wymiar urlopu z opisem obliczenia. */
export default function LeaveManage() {
  const { data: me } = useMe()
  const approver = can(me, 'leave.approve')
  const staff = can(me, 'leave.record')
  const [picked, setTab] = useState<string | null>(null)
  const tab = picked ?? (approver ? 'pending' : 'record')
  const tabs = [
    ...(approver ? [{ value: 'pending', label: 'Do decyzji' }] : []),
    ...(staff ? [{ value: 'record', label: 'Wpisz nieobecność' }, { value: 'entitlements', label: 'Wymiar urlopu' }] : []),
  ]
  return (
    <Stack maw={980}>
      <Title order={2}>Urlopy – decyzje i kadry</Title>
      {tabs.length > 1 && <SegmentedControl value={tab} onChange={setTab} data={tabs} />}
      {tab === 'pending' && <Pending />}
      {tab === 'record' && <Record />}
      {tab === 'entitlements' && <Entitlements />}
    </Stack>
  )
}

function Pending() {
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ['leave-requests', 'submitted'], queryFn: () => api<LeaveRequest[]>('/leave/requests?status=submitted') })
  const refresh = () => qc.invalidateQueries({ queryKey: ['leave-requests'] })
  if (q.isLoading) return <Loader />
  if (!q.data?.length) return <Text c="dimmed">Brak wniosków czekających na decyzję.</Text>
  return (
    <Stack>
      {q.data.map((r) => <RequestCard key={r.id} r={r} onChange={refresh} showEmployee />)}
    </Stack>
  )
}

function Record() {
  const qc = useQueryClient()
  const employees = useQuery({ queryKey: ['employees', 'active'], queryFn: () => api<EmployeeListItem[]>('/employees?status=active') })
  const [emp, setEmp] = useState<string | null>(null)
  const recent = useQuery({
    queryKey: ['leave-requests', 'employee', emp],
    queryFn: () => api<LeaveRequest[]>(`/leave/requests?employee_id=${emp}`),
    enabled: !!emp,
  })
  const refresh = () => qc.invalidateQueries({ queryKey: ['leave-requests'] })
  return (
    <Stack>
      <Select label="Pracownik" searchable value={emp} onChange={setEmp}
              data={(employees.data ?? []).map((e) => ({ value: String(e.id), label: `${e.last_name} ${e.first_name}` }))} />
      {emp && <RequestForm key={emp} employeeId={Number(emp)} onDone={refresh} />}
      {recent.data?.slice(0, 10).map((r) => <RequestCard key={r.id} r={r} onChange={refresh} />)}
    </Stack>
  )
}

function Entitlements() {
  const qc = useQueryClient()
  const [y] = useState(() => new Date().getFullYear())
  const [year, setYear] = useState(String(y))
  const q = useQuery({ queryKey: ['entitlements', year], queryFn: () => api<Entitlement[]>(`/leave/entitlements?year=${year}`) })
  const [edit, setEdit] = useState<Entitlement | null>(null)
  const [busy, setBusy] = useState(false)
  const refresh = () => qc.invalidateQueries({ queryKey: ['entitlements'] })
  const recalc = async () => {
    setBusy(true)
    try {
      const r = await api<{ updated: number; skipped_confirmed: number }>('/leave/entitlements/calculate', { body: { year: Number(year) } })
      notifyOk(`Przeliczono: ${r.updated}` + (r.skipped_confirmed ? `, potwierdzone bez zmian: ${r.skipped_confirmed}` : ''))
      refresh()
    } catch (e) {
      notifyError(e)
    } finally {
      setBusy(false)
    }
  }
  const confirm = async (e: Entitlement, value: boolean) => {
    try {
      await api(`/leave/entitlements/${e.id}`, { method: 'PATCH', body: { confirm: value } })
      refresh()
    } catch (err) {
      notifyError(err)
    }
  }
  return (
    <Stack>
      <Group justify="space-between">
        <Select w={120} value={year} onChange={(v) => setYear(v || String(y))} allowDeselect={false}
                data={[y - 1, y, y + 1].map(String)} aria-label="Rok" />
        <Button variant="light" loading={busy} onClick={recalc}>Przelicz wymiar</Button>
      </Group>
      <Alert color={TONE.info} variant="light">
        Wymiar liczy system według stażu, etatu i okresu zatrudnienia. Sprawdź go i potwierdź. Przy starcie systemu wpisz
        urlop zaległy z poprzedniego roku, a staż z poprzednich zatrudnień uzupełnij w kartotece.
      </Alert>
      {q.isLoading && <Loader />}
      <Table.ScrollContainer minWidth={760}>
        <Table striped verticalSpacing="xs">
          <Table.Thead>
            <Table.Tr>
              <Table.Th>Pracownik</Table.Th>
              <Table.Th>Wymiar</Table.Th>
              <Table.Th>Zaległy</Table.Th>
              <Table.Th>Korekta</Table.Th>
              <Table.Th>Wykorzystane</Table.Th>
              <Table.Th>Pozostało</Table.Th>
              <Table.Th>Status</Table.Th>
              <Table.Th />
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {q.data?.map((e) => (
              <Table.Tr key={e.id}>
                <Table.Td>
                  <Text size="sm" fw={600}>{e.employee_name}</Text>
                  <Text size="xs" c="dimmed">{e.leave_type}</Text>
                </Table.Td>
                <Table.Td>{entitlementDays(e.entitled_minutes)} dni ({fmtMin(e.entitled_minutes)})</Table.Td>
                <Table.Td>{fmtMin(e.carried_over_minutes)}</Table.Td>
                <Table.Td>{e.adjustment_minutes ? fmtMin(e.adjustment_minutes) : '–'}</Table.Td>
                <Table.Td>{fmtMin(e.used_minutes)}</Table.Td>
                <Table.Td>{fmtLeave(e.remaining_minutes, e.day_minutes)}</Table.Td>
                <Table.Td>
                  <Text size="xs" fw={600} c={e.status === 'confirmed' ? TONE.success : TONE.warning} style={{ whiteSpace: 'nowrap' }}>
                    {e.status === 'confirmed' ? 'potwierdzony' : 'do sprawdzenia'}
                  </Text>
                </Table.Td>
                <Table.Td>
                  <Group gap={4} wrap="nowrap">
                    <Button size="compact-xs" variant="subtle" onClick={() => setEdit(e)}>Szczegóły</Button>
                    <Button size="compact-xs" variant="light" color={e.status === 'confirmed' ? TONE.neutral : TONE.success}
                            onClick={() => confirm(e, e.status !== 'confirmed')}>
                      {e.status === 'confirmed' ? 'Cofnij' : 'Potwierdź'}
                    </Button>
                  </Group>
                </Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      </Table.ScrollContainer>
      {edit && <EntitlementModal e={edit} onClose={() => setEdit(null)} onSaved={refresh} />}
    </Stack>
  )
}

function EntitlementModal({ e, onClose, onSaved }: { e: Entitlement; onClose: () => void; onSaved: () => void }) {
  const [adjH, setAdjH] = useState<number | ''>(e.adjustment_minutes / 60)
  const [carryH, setCarryH] = useState<number | ''>(e.carried_over_minutes / 60)
  const [reason, setReason] = useState(e.adjustment_reason ?? '')
  const [busy, setBusy] = useState(false)
  const save = async () => {
    setBusy(true)
    try {
      await api(`/leave/entitlements/${e.id}`, { method: 'PATCH', body: {
        adjustment_minutes: Math.round(Number(adjH || 0) * 60),
        ...(e.carry_manual ? { carried_over_minutes: Math.round(Number(carryH || 0) * 60) } : {}),
        reason: reason.trim(),
      } })
      notifyOk('Zapisano korektę wymiaru')
      onSaved()
      onClose()
    } catch (err) {
      notifyError(err)
    } finally {
      setBusy(false)
    }
  }
  return (
    <Modal opened onClose={onClose} title={`${e.employee_name} – ${e.leave_type} ${e.year}`} size="lg">
      <Stack>
        <Text size="sm" fw={600}>Jak policzono</Text>
        <Code block>{JSON.stringify(e.calculation, null, 2)}</Code>
        {e.carry_manual ? (
          <NumberInput label="Urlop zaległy z poprzedniego roku (godziny)" min={0} step={8} value={carryH} onChange={(v) => setCarryH(v === '' ? '' : Number(v))} />
        ) : (
          <Text size="sm">Urlop zaległy: {fmtMin(e.carried_over_minutes)} (z salda poprzedniego roku w systemie)</Text>
        )}
        <NumberInput label="Korekta wymiaru (godziny, może być ujemna)" step={8} value={adjH} onChange={(v) => setAdjH(v === '' ? '' : Number(v))} />
        <Textarea label="Powód korekty" required value={reason} maxLength={500} onChange={(ev) => setReason(ev.currentTarget.value)} />
        <Card withBorder padding="xs">
          <Text size="xs" c="dimmed">Korekta zmienia status na „do sprawdzenia” – potwierdź wymiar ponownie.</Text>
        </Card>
        <Button loading={busy} disabled={reason.trim().length < 3} onClick={save}>Zapisz</Button>
      </Stack>
    </Modal>
  )
}
