import {
  Alert,
  Badge,
  Button,
  Card,
  Group,
  Loader,
  NumberInput,
  Select,
  SegmentedControl,
  SimpleGrid,
  Stack,
  Text,
  Textarea,
  TextInput,
  Title,
} from '@mantine/core'
import { IconChevronLeft, IconChevronRight } from '@tabler/icons-react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api, notifyError, notifyOk } from '../api'
import {
  type Balance,
  type CalendarItem,
  fmtLeave,
  fmtRange,
  LEAVE_STATUS,
  type LeaveRequest,
  type LeaveType,
  type Preview,
} from '../leave'
import { fmtMin, iso } from '../timesheet'
import { useMe } from '../useMe'
import { TONE } from '../theme'

/** Urlopy pracownika: salda, wniosek z podglądem dni, własne wnioski; kalendarz nieobecności zespołu. */
export default function Leave() {
  const { data: me } = useMe()
  const [picked, setTab] = useState<string | null>(null)
  if (!me) return null
  const tab = picked ?? (me.employee_id ? 'mine' : 'calendar')
  return (
    <Stack maw={760}>
      <Title order={2}>Urlopy</Title>
      {me.employee_id && (
        <SegmentedControl value={tab} onChange={setTab} data={[
          { value: 'mine', label: 'Moje urlopy' },
          { value: 'calendar', label: 'Kalendarz' },
        ]} />
      )}
      {tab === 'mine' && me.employee_id ? <Mine /> : <LeaveCalendar />}
    </Stack>
  )
}

export function BalanceCards({ balances }: { balances: Balance[] }) {
  const main = balances.filter((b) => b.unit === 'minutes')
  const limits = balances.filter((b) => b.unit === 'days')
  return (
    <Stack gap="xs">
      <SimpleGrid cols={{ base: 1, xs: 2 }}>
        {main.map((b) => (
          <Card key={b.code} withBorder padding="sm">
            <Text size="sm" c="dimmed">
              {b.name} {b.year}
            </Text>
            <Text fw={700} size="lg">
              {fmtLeave(b.remaining_minutes!, b.day_minutes)}
            </Text>
            <Text size="xs" c="dimmed">
              pozostało · wykorzystane {fmtLeave(b.used_minutes!, b.day_minutes)}
              {b.planned_minutes ? ` · czeka ${fmtLeave(b.planned_minutes, b.day_minutes)}` : ''}
              {b.carried_over_minutes ? ` · zaległy ${fmtMin(b.carried_over_minutes)}` : ''}
            </Text>
          </Card>
        ))}
      </SimpleGrid>
      {limits.length > 0 && (
        <Text size="xs" c="dimmed">
          Pozostało w roku: {limits.map((b) => `${b.name.replace(/ \(art\..*\)/, '')} ${b.remaining_days}/${b.limit_days}`).join(' · ')}
        </Text>
      )}
    </Stack>
  )
}

function Mine() {
  const qc = useQueryClient()
  const [year] = useState(() => new Date().getFullYear())
  const balances = useQuery({ queryKey: ['leave-balances', year], queryFn: () => api<Balance[]>(`/me/leave/balances?year=${year}`) })
  const requests = useQuery({ queryKey: ['my-leave'], queryFn: () => api<LeaveRequest[]>('/me/leave/requests') })
  const refresh = () => {
    qc.invalidateQueries({ queryKey: ['leave-balances'] })
    qc.invalidateQueries({ queryKey: ['my-leave'] })
    qc.invalidateQueries({ queryKey: ['my-ts'] })
  }
  return (
    <Stack>
      {balances.data && <BalanceCards balances={balances.data} />}
      <RequestForm onDone={refresh} />
      <Title order={4}>Moje wnioski</Title>
      {requests.isLoading && <Loader />}
      {requests.data?.length === 0 && <Text c="dimmed">Brak wniosków.</Text>}
      {requests.data?.map((r) => <RequestCard key={r.id} r={r} onChange={refresh} />)}
    </Stack>
  )
}

export function RequestForm({ onDone, employeeId }: { onDone: () => void; employeeId?: number }) {
  const staff = employeeId !== undefined
  const types = useQuery({ queryKey: ['leave-types'], queryFn: () => api<LeaveType[]>('/leave/types') })
  const [typeId, setTypeId] = useState<string | null>(null)
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  const [hours, setHours] = useState<number | ''>('')
  const [reason, setReason] = useState('')
  const [preview, setPreview] = useState<Preview | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const options = (types.data ?? []).filter((t) => staff || !t.staff_only)
  const type = options.find((t) => String(t.id) === typeId)
  const single = from && (!to || to === from)
  const body = () => ({
    ...(staff ? { employee_id: employeeId } : {}),
    leave_type_id: Number(typeId),
    date_from: from,
    date_to: to || from,
    partial_minutes: single && hours ? Math.round(Number(hours) * 60) : null,
    reason: reason.trim() || null,
  })
  const base = staff ? '/leave/requests' : '/me/leave/requests'

  const check = async (next: { typeId?: string | null; from?: string; to?: string; hours?: number | '' }) => {
    const v = { typeId, from, to, hours, ...next }
    setPreview(null)
    setError(null)
    if (!v.typeId || !v.from) return
    try {
      const single1 = !v.to || v.to === v.from
      setPreview(await api<Preview>(`${base}/preview`, { body: {
        ...(staff ? { employee_id: employeeId } : {}), leave_type_id: Number(v.typeId), date_from: v.from,
        date_to: v.to || v.from, partial_minutes: single1 && v.hours ? Math.round(Number(v.hours) * 60) : null,
      } }))
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    }
  }

  const submit = async () => {
    setBusy(true)
    try {
      const r = await api<LeaveRequest>(base, { body: body() })
      notifyOk(r.status === 'approved' ? 'Nieobecność zapisana' : 'Wniosek złożony – czeka na decyzję przełożonego')
      setFrom('')
      setTo('')
      setHours('')
      setReason('')
      setPreview(null)
      onDone()
    } catch (e) {
      notifyError(e)
    } finally {
      setBusy(false)
    }
  }

  const b = preview?.consumes_balance ?? preview?.balance
  return (
    <Card withBorder>
      <Stack gap="xs">
        <Text fw={600}>{staff ? 'Wpisz nieobecność' : 'Nowy wniosek'}</Text>
        <Select label="Rodzaj" data={options.map((t) => ({ value: String(t.id), label: t.name }))} value={typeId}
                onChange={(v) => { setTypeId(v); check({ typeId: v }) }} />
        <Group grow>
          <TextInput type="date" label="Od" value={from}
                     onChange={(e) => { const v = e.currentTarget.value; setFrom(v); check({ from: v }) }} />
          <TextInput type="date" label="Do" value={to} min={from}
                     onChange={(e) => { const v = e.currentTarget.value; setTo(v); check({ to: v }) }} />
        </Group>
        {single && type && !type.has_entitlement && !type.consumes_type_code && (
          <NumberInput label="Część dnia (godziny, opcjonalnie)" min={0.5} max={12} step={0.5} decimalScale={2}
                       value={hours} onChange={(v) => { const h = v === '' ? '' : Number(v); setHours(h); check({ hours: h }) }} />
        )}
        <Textarea label={type?.requires_document ? 'Uwagi (dokument dostarcz do kadr)' : 'Uwagi (opcjonalnie)'}
                  autosize minRows={1} maxLength={1000} value={reason} onChange={(e) => setReason(e.currentTarget.value)} />
        {error && <Alert color={TONE.danger} variant="light">{error}</Alert>}
        {preview && (
          <Alert color={TONE.info} variant="light">
            Dni robocze: <b>{preview.working_days}</b> ({fmtMin(preview.total_minutes)})
            {b?.unit === 'minutes' && <> · po wniosku zostanie {fmtLeave(b.remaining_minutes! - preview.total_minutes, b.day_minutes)}</>}
            {b?.unit === 'days' && <> · w roku zostanie {b.remaining_days! - preview.working_days} z {b.limit_days} dni</>}
          </Alert>
        )}
        <Button onClick={submit} loading={busy} disabled={!preview}>
          {staff || (type && !type.requires_approval) ? 'Zapisz' : 'Złóż wniosek'}
        </Button>
      </Stack>
    </Card>
  )
}

export function RequestCard({ r, onChange, showEmployee }: { r: LeaveRequest; onChange: () => void; showEmployee?: boolean }) {
  const [comment, setComment] = useState('')
  const [mode, setMode] = useState<'reject' | 'cancel' | null>(null)
  const [busy, setBusy] = useState(false)
  const act = async (what: 'approve' | 'reject' | 'cancel') => {
    setBusy(true)
    try {
      await api(`/leave/requests/${r.id}/${what}`, {
        body: what === 'approve' ? undefined : { comment: comment.trim() || null },
        method: 'POST',
      })
      notifyOk({ approve: 'Wniosek zatwierdzony', reject: 'Wniosek odrzucony', cancel: 'Wniosek anulowany' }[what])
      setMode(null)
      onChange()
    } catch (e) {
      notifyError(e)
    } finally {
      setBusy(false)
    }
  }
  const b = r.balance
  return (
    <Card withBorder padding="sm">
      <Group justify="space-between" wrap="nowrap" align="flex-start">
        <div>
          {showEmployee && <Text fw={600}>{r.employee_name}</Text>}
          <Text fw={showEmployee ? 400 : 600}>{r.leave_type}</Text>
          <Text size="sm">
            {fmtRange(r.date_from, r.date_to)} · {r.working_days} {r.working_days === 1 ? 'dzień' : 'dni'} roboczych
            {r.partial_minutes ? ` · ${fmtMin(r.partial_minutes)}` : ''}
          </Text>
          {r.reason && <Text size="xs" c="dimmed">{r.reason}</Text>}
          {r.decision_comment && <Text size="xs" c={TONE.warning}>{r.decision_comment}</Text>}
          {b && r.can_decide && (
            <Text size="xs" c="dimmed">
              {b.unit === 'minutes'
                ? `Saldo „${b.name}” po wnioskach: ${fmtLeave(b.remaining_minutes!, b.day_minutes)}`
                : `„${b.name}”: pozostało ${b.remaining_days} z ${b.limit_days} dni`}
            </Text>
          )}
        </div>
        <Badge color={LEAVE_STATUS[r.status].color} variant="light">
          {LEAVE_STATUS[r.status].label}
        </Badge>
      </Group>
      {(r.can_decide || r.can_cancel) && !mode && (
        <Group mt="xs" gap="xs">
          {r.can_decide && (
            <>
              <Button size="xs" color={TONE.success} loading={busy} onClick={() => act('approve')}>Zatwierdź</Button>
              <Button size="xs" color={TONE.danger} variant="light" onClick={() => setMode('reject')}>Odrzuć</Button>
            </>
          )}
          {r.can_cancel && !r.can_decide && (
            <Button size="xs" variant="default" onClick={() => setMode('cancel')}>Anuluj wniosek</Button>
          )}
        </Group>
      )}
      {mode && (
        <Stack gap="xs" mt="xs">
          <Textarea size="sm" autosize minRows={1} maxLength={1000} value={comment}
                    label={mode === 'reject' ? 'Powód odrzucenia' : 'Powód anulowania (wymagany po rozpoczęciu urlopu)'}
                    onChange={(e) => setComment(e.currentTarget.value)} />
          <Group gap="xs">
            <Button size="xs" color={mode === 'reject' ? TONE.danger : TONE.neutral} loading={busy}
                    disabled={mode === 'reject' && comment.trim().length < 3} onClick={() => act(mode)}>
              {mode === 'reject' ? 'Odrzuć' : 'Anuluj wniosek'}
            </Button>
            <Button size="xs" variant="subtle" onClick={() => setMode(null)}>Wróć</Button>
          </Group>
        </Stack>
      )}
    </Card>
  )
}

function monthStart(d: Date) {
  return new Date(d.getFullYear(), d.getMonth(), 1)
}

export function LeaveCalendar() {
  const [month, setMonth] = useState(() => monthStart(new Date()))
  const from = iso(month)
  const to = iso(new Date(month.getFullYear(), month.getMonth() + 1, 0))
  const q = useQuery({
    queryKey: ['leave-calendar', from],
    queryFn: () => api<CalendarItem[]>(`/leave/calendar?from=${from}&to=${to}`),
  })
  const shift = (n: number) => setMonth(new Date(month.getFullYear(), month.getMonth() + n, 1))
  return (
    <Stack>
      <Group justify="space-between" wrap="nowrap">
        <Button variant="subtle" px="xs" aria-label="Poprzedni miesiąc" onClick={() => shift(-1)}>
          <IconChevronLeft size={18} />
        </Button>
        <Text fw={600} tt="capitalize">
          {month.toLocaleDateString('pl-PL', { month: 'long', year: 'numeric' })}
        </Text>
        <Button variant="subtle" px="xs" aria-label="Następny miesiąc" onClick={() => shift(1)}>
          <IconChevronRight size={18} />
        </Button>
      </Group>
      {q.isLoading && <Loader />}
      {q.data?.length === 0 && <Text c="dimmed">Brak nieobecności w tym miesiącu.</Text>}
      {q.data?.map((c, i) => (
        <Group key={`${c.employee_id}-${c.date_from}-${i}`} justify="space-between" wrap="nowrap">
          <div>
            <Text fw={600} size="sm">{c.employee_name}</Text>
            <Text size="xs" c="dimmed">{c.leave_type ?? 'nieobecność'}</Text>
          </div>
          <Group gap="xs" wrap="nowrap">
            <Text size="sm">{fmtRange(c.date_from, c.date_to)}</Text>
            {c.status === 'submitted' && <Badge size="xs" variant="light">wniosek</Badge>}
          </Group>
        </Group>
      ))}
    </Stack>
  )
}
