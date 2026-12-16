import { Alert, Anchor, Badge, Button, Group, Loader, Modal, MultiSelect, Radio, Stack, Text, Textarea, Title } from '@mantine/core'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, ApiError, fmtDateTime, notifyError, notifyOk } from '../api'
import RevisionList from '../components/RevisionList'
import WeekEditor from '../components/WeekEditor'
import { dayLabel, fmtMin, previewMinutes, rowsBody, rowsFrom, type Rows, type Timesheet, TS_STATUS, weekLabel } from '../timesheet'
import { TONE } from '../theme'

/** Projekty z karty – do korekty podziału (przełożony nie zmienia projektu na taki, którego pracownik nie ma). */
function projectsOf(ts: Timesheet) {
  const m = new Map<number, string>()
  for (const d of ts.days) for (const a of d.allocations ?? []) if (a.project_id) m.set(a.project_id, a.project_name ?? '')
  return [...m].map(([id, name]) => ({ id, name, number: null }))
}

/** Karta pracownika oczami przełożonego: zatwierdzenie, zwrot z powodem, korekta z powodem. */
export default function TimesheetReview() {
  const { id } = useParams()
  const nav = useNavigate()
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ['timesheet', id], queryFn: () => api<Timesheet>(`/timesheets/${id}`), retry: false })
  const [rejectOpen, setRejectOpen] = useState(false)
  const [edit, setEdit] = useState<Rows | null>(null)
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)

  if (q.isLoading) return <Loader />
  if (q.error || !q.data) return <Alert color={TONE.danger}>{(q.error as Error)?.message ?? 'Nie znaleziono karty'}</Alert>
  const ts = q.data

  const run = async (fn: () => Promise<Timesheet>, ok: string, back = false) => {
    setBusy(true)
    try {
      const t = await fn()
      qc.setQueryData(['timesheet', id], t)
      qc.invalidateQueries({ queryKey: ['timesheets'] })
      notifyOk(ok)
      setEdit(null)
      setRejectOpen(false)
      setReason('')
      if (back) nav('/zatwierdzanie')
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) q.refetch()
      notifyError(e)
    } finally {
      setBusy(false)
    }
  }

  const canCorrect = ts.can_approve && ['submitted', 'approved'].includes(ts.status)
  const editInvalid = edit !== null && Object.values(edit).some((r) => previewMinutes(r) === null)
  const reasonRequired = ts.status === 'approved'

  return (
    <Stack maw={720}>
      <Anchor component={Link} to="/zatwierdzanie" size="sm">
        ← Zatwierdzanie kart
      </Anchor>
      <Group justify="space-between" wrap="nowrap">
        <div>
          <Title order={2}>{ts.employee_name}</Title>
          <Text c="dimmed">{weekLabel(ts.week_start)}</Text>
        </div>
        <Badge color={TS_STATUS[ts.status].color}>{TS_STATUS[ts.status].label}</Badge>
      </Group>
      <Text>
        Razem: <b>{fmtMin(edit ? Object.values(edit).reduce((sum, r) => sum + (previewMinutes(r) ?? 0), 0) : ts.total_minutes)}</b>
        {ts.night_minutes > 0 && ` · w nocy ${fmtMin(ts.night_minutes)}`}
        {ts.submitted_at && <Text span c="dimmed" size="sm"> · wysłana {fmtDateTime(ts.submitted_at)}</Text>}
      </Text>
      {ts.status === 'rejected' && <Alert color={TONE.warning}>Zwrócona: {ts.rejection_reason}</Alert>}
      {ts.warnings.filter((w) => !w.work_date).map((w) => (
        <Alert key={w.code} color={TONE.warning} variant="light">
          {w.message}
        </Alert>
      ))}

      {edit ? (
        <>
          <Alert color={TONE.info} variant="light">
            Korekta karty. {reasonRequired ? 'Karta jest zatwierdzona – podaj powód zmiany.' : ''} Pracownik zobaczy
            zmianę w historii karty.
          </Alert>
          <WeekEditor calendar={ts.calendar} rows={edit} onChange={setEdit} serverDays={ts.days} warnings={ts.warnings} lockedDates={ts.locked_dates}
                      projects={projectsOf(ts)} />
          <Textarea label="Powód korekty" required={reasonRequired} value={reason} maxLength={1000}
                    onChange={(e) => setReason(e.currentTarget.value)} />
          <Group>
            <Button loading={busy} disabled={editInvalid || (reasonRequired && reason.trim().length < 3)}
                    onClick={() => run(() => api(`/timesheets/${ts.id}`, {
                      method: 'PUT', body: { version: ts.version, days: rowsBody(edit), reason: reason.trim() || null },
                    }), 'Korekta zapisana')}>
              Zapisz korektę
            </Button>
            <Button variant="default" onClick={() => setEdit(null)}>
              Anuluj
            </Button>
          </Group>
        </>
      ) : (
        <>
          <WeekEditor calendar={ts.calendar} rows={rowsFrom(ts.days)} serverDays={ts.days} warnings={ts.warnings} lockedDates={ts.locked_dates} />
          {ts.employee_comment && <Text size="sm">Komentarz pracownika: {ts.employee_comment}</Text>}
          <Group>
            {ts.can_approve && ts.status === 'submitted' && (
              <>
                <Button color={TONE.success} loading={busy}
                        onClick={() => run(() => api(`/timesheets/${ts.id}/approve`, { body: { version: ts.version } }),
                          'Karta zatwierdzona', true)}>
                  Zatwierdź
                </Button>
                <Button color={TONE.warning} variant="light" onClick={() => setRejectOpen(true)}>
                  Zwróć do poprawy
                </Button>
              </>
            )}
            {canCorrect && (
              <Button variant="default" onClick={() => setEdit(rowsFrom(ts.days))}>
                Korekta
              </Button>
            )}
          </Group>
        </>
      )}
      <RevisionList revisions={ts.revisions} />
      <RejectModal opened={rejectOpen} onClose={() => setRejectOpen(false)} ts={ts} busy={busy}
                   onSubmit={(body) => run(() => api(`/timesheets/${ts.id}/reject`, { body: { version: ts.version, ...body } }),
                     'Karta zwrócona pracownikowi', true)} />
    </Stack>
  )
}

function RejectModal({ opened, onClose, ts, busy, onSubmit }: {
  opened: boolean
  onClose: () => void
  ts: Timesheet
  busy: boolean
  onSubmit: (b: { reason: string; type: string; days: string[] }) => void
}) {
  const [type, setType] = useState('correction_requested')
  const [reason, setReason] = useState('')
  const [days, setDays] = useState<string[]>([])
  return (
    <Modal opened={opened} onClose={onClose} title="Zwróć kartę do poprawy">
      <Stack>
        <Radio.Group value={type} onChange={setType}>
          <Stack gap="xs">
            <Radio value="correction_requested" label="Poproś o korektę wskazanych dni" />
            <Radio value="rejected" label="Odrzuć kartę" />
          </Stack>
        </Radio.Group>
        {type === 'correction_requested' && (
          <MultiSelect label="Dni do poprawy" value={days} onChange={setDays}
                       data={ts.calendar.map((c) => ({ value: c.work_date, label: dayLabel(c.work_date) }))} />
        )}
        <Textarea label="Powód (pracownik go zobaczy)" required value={reason} maxLength={1000}
                  onChange={(e) => setReason(e.currentTarget.value)} />
        <Button color={TONE.warning} loading={busy} disabled={reason.trim().length < 3}
                onClick={() => onSubmit({ reason: reason.trim(), type, days })}>
          Zwróć
        </Button>
      </Stack>
    </Modal>
  )
}
