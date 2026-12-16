import { Alert, Anchor, Badge, Button, Card, Group, Loader, Stack, Text, Textarea, Title } from '@mantine/core'
import { IconChevronLeft, IconChevronRight, IconCopy, IconSend, IconWand } from '@tabler/icons-react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, ApiError, notifyError, notifyOk, OFFLINE_MSG, SESSION_MSG } from '../api'
import { clearDraft, loadDraft, saveDraft } from '../draft'
import { platformLoginUrl, WERKORA } from '../werkora/mode'
import RevisionList from '../components/RevisionList'
import WeekEditor from '../components/WeekEditor'
import {
  addDays,
  type BookableProject,
  type DayRow,
  fmtMin,
  iso,
  mondayOf,
  previewMinutes,
  rowsBody,
  rowsFrom,
  type Rows,
  scheduleRow,
  type Timesheet,
  type TimesheetListItem,
  TS_STATUS,
  weekLabel,
} from '../timesheet'
import { TONE } from '../theme'

type SaveState = { kind: 'idle' | 'saving' | 'saved' | 'error' | 'offline' | 'expired'; msg?: string }

export default function MyTimesheet() {
  const { week } = useParams()
  const nav = useNavigate()
  const [thisMonday] = useState(() => mondayOf(iso(new Date())))
  const monday = week ? mondayOf(week) : thisMonday
  const [reset, setReset] = useState(0)
  const q = useQuery({
    queryKey: ['my-ts', monday],
    queryFn: () => api<Timesheet>(`/me/timesheets/${monday}`),
    retry: false,
  })
  const history = useQuery({
    queryKey: ['my-ts-history'],
    queryFn: () => api<TimesheetListItem[]>('/me/timesheets'),
    retry: false,
  })
  const go = (m: string) => nav(m === thisMonday ? '/karta' : `/karta/${m}`)

  return (
    <Stack maw={720}>
      <Group justify="space-between" wrap="nowrap">
        <Title order={2}>Moja karta</Title>
        {q.data && <Badge color={TS_STATUS[q.data.status].color}>{TS_STATUS[q.data.status].label}</Badge>}
      </Group>
      <Group justify="space-between" wrap="nowrap" gap="xs">
        <Button variant="subtle" px="xs" aria-label="Poprzedni tydzień" onClick={() => go(addDays(monday, -7))}>
          <IconChevronLeft size={18} />
        </Button>
        <Stack gap={0} align="center">
          <Text fw={600}>{weekLabel(monday)}</Text>
          {monday !== thisMonday && (
            <Anchor size="xs" onClick={() => go(thisMonday)}>
              bieżący tydzień
            </Anchor>
          )}
        </Stack>
        <Button variant="subtle" px="xs" aria-label="Następny tydzień" onClick={() => go(addDays(monday, 7))}>
          <IconChevronRight size={18} />
        </Button>
      </Group>

      {q.isLoading && <Loader />}
      {q.error && <Alert color={TONE.danger}>{(q.error as Error).message}</Alert>}
      {q.data && (
        <WeekForm
          key={`${monday}:${reset}`}
          ts={q.data}
          onConflict={async () => {
            await q.refetch()
            setReset((x) => x + 1)
          }}
        />
      )}

      {history.data && history.data.length > 0 && (
        <Card withBorder>
          <Text fw={600} mb="xs">
            Ostatnie karty
          </Text>
          <Stack gap={4}>
            {history.data.slice(0, 8).map((h) => (
              <Group key={h.id} justify="space-between" wrap="nowrap">
                <Anchor component={Link} to={`/karta/${h.week_start}`} size="sm">
                  {weekLabel(h.week_start)}
                </Anchor>
                <Group gap="xs" wrap="nowrap">
                  <Text size="sm">{fmtMin(h.total_minutes)}</Text>
                  <Badge size="sm" variant="light" color={TS_STATUS[h.status].color}>
                    {TS_STATUS[h.status].label}
                  </Badge>
                </Group>
              </Group>
            ))}
          </Stack>
        </Card>
      )}
    </Stack>
  )
}

function WeekForm({ ts, onConflict }: { ts: Timesheet; onConflict: () => void }) {
  const qc = useQueryClient()
  const projects = useQuery({
    queryKey: ['my-projects'],
    queryFn: () => api<BookableProject[]>('/me/projects'),
    retry: false,
    staleTime: 300_000,
  })
  const monday = ts.week_start
  // szkic z poprzedniej sesji (brak sieci / wygasła sesja): ta sama wersja karty → wraca sam, inaczej pytamy
  const [draft] = useState(() => (ts.can_edit ? loadDraft(monday) : null))
  const restored = !!draft && draft.version === ts.version
  const [stale, setStale] = useState(draft && !restored ? draft : null)
  const [rows, setRows] = useState<Rows>(() => (restored ? draft!.rows : rowsFrom(ts.days)))
  const [comment, setComment] = useState(restored ? draft!.comment : (ts.employee_comment ?? ''))
  const [save, setSave] = useState<SaveState>({ kind: 'idle' })
  const [busy, setBusy] = useState(false)
  const [online, setOnline] = useState(() => navigator.onLine)
  const version = useRef(ts.version)
  const latest = useRef({ rows, comment })
  const dirty = useRef(false)
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null)
  const inFlight = useRef<Promise<void> | null>(null)

  const apply = (t: Timesheet) => {
    version.current = t.version
    qc.setQueryData(['my-ts', monday], t)
    qc.invalidateQueries({ queryKey: ['my-ts-history'] })
  }

  const remember = (r: Rows, c: string) =>
    saveDraft(monday, { rows: r, comment: c, version: version.current, at: new Date().toISOString() })

  const flush = async (): Promise<boolean> => {
    if (timer.current) clearTimeout(timer.current)
    timer.current = null
    if (inFlight.current) await inFlight.current
    if (!dirty.current) return true
    const { rows: r, comment: c } = latest.current
    if (Object.values(r).some((d) => previewMinutes(d) === null)) {
      setSave({ kind: 'error', msg: 'Uzupełnij poprawne godziny, aby zapisać' })
      return false
    }
    dirty.current = false
    setSave({ kind: 'saving' })
    let ok = true
    inFlight.current = api<Timesheet>(`/me/timesheets/${monday}`, {
      method: 'PUT',
      body: { version: version.current, days: rowsBody(r), employee_comment: c || null },
      keepOn401: true,
    })
      .then((t) => {
        apply(t)
        if (!dirty.current) clearDraft(monday)
        setSave({ kind: 'saved' })
      })
      .catch((e) => {
        ok = false
        if (e instanceof ApiError && e.status === 409) {
          clearDraft(monday)
          notifyError(e)
          onConflict()
        } else if (e instanceof ApiError && e.status === 0) {
          // brak sieci: szkic zostaje w pamięci urządzenia, ponowimy po powrocie połączenia
          dirty.current = true
          setSave({ kind: 'offline', msg: OFFLINE_MSG })
          schedule(8000)
        } else if (e instanceof ApiError && e.status === 401) {
          dirty.current = true
          setSave({ kind: 'expired', msg: SESSION_MSG })
        } else {
          dirty.current = true
          setSave({ kind: 'error', msg: e instanceof Error ? e.message : String(e) })
        }
      })
      .finally(() => {
        inFlight.current = null
      })
    await inFlight.current
    return ok
  }

  // Autozapis ~1 s po ostatniej zmianie; przy opuszczeniu tygodnia – zapis od razu.
  const schedule = (delay = 1000) => {
    dirty.current = true
    if (timer.current) clearTimeout(timer.current)
    timer.current = setTimeout(() => void flush(), delay)
  }
  const flushRef = useRef(flush)
  useEffect(() => {
    flushRef.current = flush
  })
  useEffect(() => () => void (dirty.current && flushRef.current()), [])
  // przywrócony szkic trzeba jeszcze zapisać na serwerze
  useEffect(() => {
    if (restored) schedule(300)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])
  // powrót sieci → natychmiastowe ponowienie zapisu
  useEffect(() => {
    const on = () => {
      setOnline(true)
      if (dirty.current) void flushRef.current()
    }
    const off = () => setOnline(false)
    window.addEventListener('online', on)
    window.addEventListener('offline', off)
    return () => {
      window.removeEventListener('online', on)
      window.removeEventListener('offline', off)
    }
  }, [])

  const change = (next: Rows, nextComment = latest.current.comment) => {
    latest.current = { rows: next, comment: nextComment }
    setRows(next)
    setComment(nextComment)
    remember(next, nextComment)
    schedule()
  }

  const fillSchedule = () => {
    const next = { ...rows }
    for (const c of ts.calendar) if (c.scheduled && !next[c.work_date]) next[c.work_date] = scheduleRow(c)
    change(next)
  }

  const copyPrevious = async () => {
    try {
      const days = await api<DayRow[]>(`/me/timesheets/${monday}/prefill`, { body: { source: 'previous_week' } })
      if (!days.length) return notifyError(new Error('Brak godzin pracy w poprzednim tygodniu'))
      const next = { ...rows, ...rowsFrom(days.filter((d) => !rows[d.work_date])) }
      change(next)
    } catch (e) {
      notifyError(e)
    }
  }

  const action = async (what: 'submit' | 'withdraw') => {
    if (!navigator.onLine) return notifyError(new Error(OFFLINE_MSG))
    setBusy(true)
    try {
      if (what === 'submit' && !(await flush())) return
      const t = await api<Timesheet>(`/me/timesheets/${monday}/${what}`, { body: { version: version.current } })
      apply(t)
      notifyOk(what === 'submit' ? 'Karta wysłana do zatwierdzenia' : 'Karta wycofana – możesz ją poprawić')
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) onConflict()
      notifyError(e)
    } finally {
      setBusy(false)
    }
  }

  const total = Object.values(rows).reduce((s, r) => s + (previewMinutes(r) ?? 0), 0)

  if (!ts.can_edit) {
    return (
      <Stack>
        {ts.status === 'approved' && (
          <Alert color={TONE.success}>
            Zatwierdzona{ts.approved_by ? ` przez: ${ts.approved_by}` : ''}. Zmiany wprowadza przełożony.
          </Alert>
        )}
        {ts.status === 'submitted' && <Alert color={TONE.info}>Karta czeka na zatwierdzenie.</Alert>}
        <Summary total={ts.total_minutes} night={ts.night_minutes} />
        <WeekEditor calendar={ts.calendar} rows={rowsFrom(ts.days)} serverDays={ts.days} warnings={ts.warnings} lockedDates={ts.locked_dates} />
        {ts.employee_comment && <Text size="sm">Komentarz: {ts.employee_comment}</Text>}
        {ts.status === 'submitted' && (
          <Button variant="default" loading={busy} onClick={() => action('withdraw')}>
            Wycofaj, aby poprawić
          </Button>
        )}
        <RevisionList revisions={ts.revisions} />
      </Stack>
    )
  }

  const empty = Object.keys(rows).length === 0
  return (
    <Stack>
      {ts.status === 'rejected' && (
        <Alert color={TONE.warning} title={ts.rejection_type === 'correction_requested' ? 'Prośba o korektę' : 'Karta zwrócona'}>
          {ts.rejection_reason}
        </Alert>
      )}
      <Group gap="xs">
        <Button size="sm" variant={empty ? 'filled' : 'light'} leftSection={<IconWand size={16} />}
                onClick={fillSchedule}>
          Wypełnij wg harmonogramu
        </Button>
        <Button size="sm" variant="light" leftSection={<IconCopy size={16} />} onClick={copyPrevious}>
          Kopiuj poprzedni tydzień
        </Button>
      </Group>
      {(!online || save.kind === 'offline') && (
        <Alert color={TONE.warning} title="Brak połączenia">
          {OFFLINE_MSG} Wysłanie karty do zatwierdzenia będzie możliwe po powrocie sieci.
        </Alert>
      )}
      {save.kind === 'expired' && (
        <Alert color={TONE.danger} title="Sesja wygasła">
          {SESSION_MSG}{' '}
          <Anchor href={WERKORA ? platformLoginUrl() : '/login'} target="_blank" rel="noreferrer">
            Zaloguj się w nowej karcie
          </Anchor>
          , a potem{' '}
          <Anchor component="button" type="button" onClick={() => void flush()}>
            zapisz ponownie
          </Anchor>
          .
        </Alert>
      )}
      {stale && (
        <Alert color={TONE.info} title="Niezapisane zmiany z wcześniejszej sesji">
          Na tym urządzeniu są zmiany tej karty z {new Date(stale.at).toLocaleString('pl-PL')}, a karta na serwerze
          została w międzyczasie zmieniona.
          <Group gap="xs" mt="xs">
            <Button size="compact-sm" onClick={() => { change(stale.rows, stale.comment); setStale(null) }}>
              Przywróć moje zmiany
            </Button>
            <Button size="compact-sm" variant="default" onClick={() => { clearDraft(monday); setStale(null) }}>
              Odrzuć
            </Button>
          </Group>
        </Alert>
      )}
      <Summary total={total} night={ts.night_minutes} state={save} />
      <WeekEditor calendar={ts.calendar} rows={rows} onChange={(r) => change(r)} serverDays={ts.days}
                  warnings={ts.warnings} projects={projects.data ?? []} lockedDates={ts.locked_dates} />
      {ts.warnings.filter((w) => !w.work_date).map((w) => (
        <Alert key={w.code} color={TONE.warning} variant="light">
          {w.message}
        </Alert>
      ))}
      <Textarea label="Komentarz do tygodnia" autosize minRows={1} maxLength={1000} value={comment}
                onChange={(e) => change(rows, e.currentTarget.value)} />
      <Button size="md" leftSection={<IconSend size={18} />} loading={busy} disabled={empty || !online}
              onClick={() => action('submit')}>
        Wyślij do zatwierdzenia
      </Button>
      <RevisionList revisions={ts.revisions} />
    </Stack>
  )
}

function Summary({ total, night, state }: { total: number; night: number; state?: SaveState }) {
  return (
    <Group justify="space-between">
      <Text>
        Razem: <b>{fmtMin(total)}</b>
        {night > 0 && <Text span c="dimmed"> · w nocy {fmtMin(night)}</Text>}
      </Text>
      {state && state.kind !== 'idle' && (
        <Text size="sm" c={state.kind === 'error' ? TONE.danger : 'dimmed'} data-testid="save-state">
          {state.kind === 'saving' ? 'Zapisywanie…' : state.kind === 'saved' ? 'Zapisano' : state.kind === 'offline' ? 'Brak sieci – zapiszemy po powrocie' : state.kind === 'expired' ? 'Sesja wygasła – niezapisane' : state.msg}
        </Text>
      )}
    </Group>
  )
}
