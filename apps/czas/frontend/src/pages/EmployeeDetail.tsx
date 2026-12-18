import {
  Anchor,
  Badge,
  Button,
  Card,
  Code,
  Group,
  Menu,
  Modal,
  NumberInput,
  Select,
  SimpleGrid,
  Stack,
  Table,
  Text,
  TextInput,
  Textarea,
  Title,
} from '@mantine/core'
import { IconChevronDown } from '@tabler/icons-react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import {
  api,
  COMPONENT_LABELS,
  CONTRACT_LABELS,
  type Employee,
  fmtAmount,
  fmtDate,
  fmtDateTime,
  fmtFte,
  isoToday,
  notifyError,
  notifyOk,
  ROLE_LABELS,
  STATUS_LABELS,
  type Terms,
  WTS_LABELS,
} from '../api'
import EmailDuplicateWarning from '../components/EmailDuplicateWarning'
import PaySection from '../components/PaySection'
import { EmployeeDocuments } from '../components/Documents'
import TermsFields from '../components/TermsFields'
import { emptyTerms, termsBody, type TermsForm } from '../terms'
import { useDicts } from '../useDicts'
import { WERKORA, addPersonUrl } from '../werkora/mode'
import { usePlatformAdmin } from '../werkora/usePlatform'
import { can, useMe } from '../useMe'
import { TONE } from '../theme'

const ACTIONS: Record<string, string> = {
  create: 'utworzenie kartoteki',
  update: 'zmiana danych',
  add_terms: 'nowe warunki zatrudnienia',
  cancel_terms: 'anulowanie zaplanowanych warunków',
  end_cooperation: 'zakończenie współpracy',
  link_account: 'powiązanie konta',
  zero_timesheet: 'karta bez pracy wpisana przez przełożonego',
  add_pay: 'nowa stawka',
  cancel_pay: 'anulowanie stawki',
  view_pay: 'wgląd w wynagrodzenie',
}

const fromTerms = (t: Terms | null): TermsForm => ({
  ...emptyTerms(isoToday()),
  ...(t && {
    contract_type: t.contract_type,
    fte: String(Number(t.fte)),
    working_time_system: t.working_time_system === 'brak' ? 'podstawowy' : t.working_time_system,
    settlement_months: t.settlement_months,
    schedule_id: t.schedule_id ? String(t.schedule_id) : null,
    position_id: t.position_id ? String(t.position_id) : null,
    team_id: t.team_id ? String(t.team_id) : null,
    manager_user_id: t.manager_user_id ? String(t.manager_user_id) : null,
    contractual_leave_days: t.contractual_leave_days,
  }),
})

/** Szczegóły wpisu dziennika (kwota, data, powód) – wcześniej była tylko nazwa działania (D6). */
function historyDetail(action: string, d: Record<string, unknown>): string {
  const bits: string[] = []
  if (['add_pay', 'cancel_pay'].includes(action)) {
    if (d.amount != null) bits.push(`${fmtAmount(String(d.amount), String(d.currency ?? ''))}${d.pay_kind === 'hourly' ? '/h' : ''}`)
    if (d.valid_from) bits.push(`od ${fmtDate(String(d.valid_from))}`)
    if (d.component && d.component !== 'base') bits.push(COMPONENT_LABELS[String(d.component)] ?? String(d.component))
  }
  if (['add_terms', 'cancel_terms'].includes(action) && d.valid_from) bits.push(`od ${fmtDate(String(d.valid_from))}`)
  if (action === 'end_cooperation' && d.end_date) bits.push(`do ${fmtDate(String(d.end_date))}`)
  if (d.reason) bits.push(`powód: ${String(d.reason)}`)
  return bits.length ? ` – ${bits.join(', ')}` : ''
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <Text size="xs" c="dimmed">
        {label}
      </Text>
      <Text size="sm">{children || '–'}</Text>
    </div>
  )
}

function EditProfile({ e, onClose }: { e: Employee; onClose: () => void }) {
  const qc = useQueryClient()
  const [f, setF] = useState({
    first_name: e.first_name,
    last_name: e.last_name,
    employee_no: e.employee_no ?? '',
    email: e.email ?? '',
    phone: e.phone ?? '',
    address_street: e.address_street ?? '',
    address_postal_code: e.address_postal_code ?? '',
    address_city: e.address_city ?? '',
    prior_seniority_months: e.prior_seniority_months,
    education_seniority_months: e.education_seniority_months,
    notes: e.notes ?? '',
  })
  const save = useMutation({
    mutationFn: () =>
      api(`/employees/${e.id}`, {
        method: 'PATCH',
        body: Object.fromEntries(Object.entries(f).map(([k, v]) => [k, v === '' ? null : v])),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['employee', e.id] })
      onClose()
    },
    onError: notifyError,
  })
  const text = (k: keyof typeof f, label: string, type = 'text') => (
    <TextInput label={label} type={type} value={String(f[k])} onChange={(ev) => setF({ ...f, [k]: ev.currentTarget.value })} />
  )
  return (
    <Modal opened onClose={onClose} title="Dane pracownika" size="lg">
      <form
        onSubmit={(ev) => {
          ev.preventDefault()
          save.mutate()
        }}
      >
        <Stack>
          <SimpleGrid cols={{ base: 1, sm: 2 }}>
            {text('first_name', 'Imię')}
            {text('last_name', 'Nazwisko')}
            {text('email', 'E-mail służbowy', 'email')}
            {text('phone', 'Telefon', 'tel')}
            {text('employee_no', 'Numer ewidencyjny')}
            {text('address_street', 'Ulica i numer')}
            {text('address_postal_code', 'Kod pocztowy')}
            {text('address_city', 'Miejscowość')}
            <NumberInput
              label="Staż z poprzednich okresów (mies.)"
              description="Do wymiaru urlopu"
              min={0}
              value={f.prior_seniority_months}
              onChange={(v) => setF({ ...f, prior_seniority_months: Number(v) || 0 })}
            />
            <NumberInput
              label="Okres nauki wliczany do stażu (mies.)"
              min={0}
              max={96}
              value={f.education_seniority_months}
              onChange={(v) => setF({ ...f, education_seniority_months: Number(v) || 0 })}
            />
          </SimpleGrid>
          <EmailDuplicateWarning email={f.email} excludeId={e.id} />
          <Textarea label="Notatki" value={f.notes} onChange={(ev) => setF({ ...f, notes: ev.currentTarget.value })} />
          <Button type="submit" loading={save.isPending}>
            Zapisz
          </Button>
        </Stack>
      </form>
    </Modal>
  )
}

function NewTerms({ e, onClose }: { e: Employee; onClose: () => void }) {
  const qc = useQueryClient()
  const [t, setT] = useState(fromTerms(e.current_terms))
  const save = useMutation({
    mutationFn: () => api(`/employees/${e.id}/terms`, { body: termsBody(t) }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['employee', e.id] })
      onClose()
    },
    onError: notifyError,
  })
  return (
    <Modal opened onClose={onClose} title="Nowe warunki od dnia" size="lg">
      <form
        onSubmit={(ev) => {
          ev.preventDefault()
          save.mutate()
        }}
      >
        <Stack>
          <Text size="sm" c="dimmed">
            Obecne warunki zostaną zamknięte dzień przed nową datą i zostaną w historii.
          </Text>
          <TermsFields value={t} onChange={setT} showReason />
          <Button type="submit" loading={save.isPending}>
            Zapisz zmianę
          </Button>
        </Stack>
      </form>
    </Modal>
  )
}

function EndCooperation({ e, onClose }: { e: Employee; onClose: () => void }) {
  const qc = useQueryClient()
  const [f, setF] = useState({ end_date: isoToday(), reason: '' })
  const save = useMutation({
    mutationFn: () => api(`/employees/${e.id}/end-cooperation`, { body: f }),
    onSuccess: () => {
      qc.invalidateQueries()
      onClose()
    },
    onError: notifyError,
  })
  return (
    <Modal opened onClose={onClose} title="Zakończenie współpracy">
      <Stack>
        <Text size="sm">
          Warunki i stawki zostaną zamknięte tą datą. Konto zostanie dezaktywowane po tym dniu. Jeśli pracownik ma
          wysłane lub zatwierdzone godziny po tej dacie, program odmówi – najpierw zwróć te karty do poprawy.
        </Text>
        <TextInput label="Ostatni dzień współpracy" type="date" value={f.end_date} onChange={(ev) => setF({ ...f, end_date: ev.currentTarget.value })} />
        <TextInput label="Powód" required value={f.reason} onChange={(ev) => setF({ ...f, reason: ev.currentTarget.value })} />
        <Button color={TONE.danger} loading={save.isPending} disabled={!f.reason} onClick={() => save.mutate()}>
          Zakończ współpracę
        </Button>
      </Stack>
    </Modal>
  )
}

function CreateAccount({ e, onClose }: { e: Employee; onClose: () => void }) {
  const qc = useQueryClient()
  const [f, setF] = useState({ email: e.email ?? '', role: 'EMPLOYEE' })
  const [password, setPassword] = useState('')
  const save = useMutation({
    mutationFn: () => api<{ initial_password: string }>(`/employees/${e.id}/account`, { body: f }),
    onSuccess: (r) => {
      setPassword(r.initial_password)
      qc.invalidateQueries({ queryKey: ['employee', e.id] })
    },
    onError: notifyError,
  })
  return (
    <Modal opened onClose={onClose} title="Konto w systemie">
      {password ? (
        <Stack>
          <Text size="sm">
            Przekaż hasło startowe osobie <b>{f.email}</b>. Jest pokazywane tylko raz.
          </Text>
          <Code block fz="lg">
            {password}
          </Code>
          <Button onClick={onClose}>Zamknij</Button>
        </Stack>
      ) : (
        <Stack>
          <TextInput label="E-mail logowania" type="email" value={f.email} onChange={(ev) => setF({ ...f, email: ev.currentTarget.value })} />
          <Select
            label="Rola"
            allowDeselect={false}
            data={(['EMPLOYEE', 'MANAGER', 'ACCOUNTANT', 'ADMIN'] as const).map((r) => ({ value: r, label: ROLE_LABELS[r] }))}
            value={f.role}
            onChange={(v) => v && setF({ ...f, role: v })}
          />
          <Button loading={save.isPending} onClick={() => save.mutate()}>
            Utwórz konto
          </Button>
        </Stack>
      )}
    </Modal>
  )
}

/** Powiązanie istniejącego konta (np. założonego w Wycenach) z kartoteką – po adresie e-mail. */
function LinkAccount({ e, onClose }: { e: Employee; onClose: () => void }) {
  const qc = useQueryClient()
  const [email, setEmail] = useState(e.email ?? '')
  const save = useMutation({
    mutationFn: () => api(`/employees/${e.id}/link-account`, { body: { email } }),
    onSuccess: () => {
      notifyOk('Konto powiązano z kartoteką')
      qc.invalidateQueries({ queryKey: ['employee', e.id] })
      qc.invalidateQueries({ queryKey: ['employees'] })
      onClose()
    },
    onError: notifyError,
  })
  return (
    <Modal opened onClose={onClose} title="Powiąż z istniejącym kontem">
      <Stack>
        <Text size="sm">
          {WERKORA
            ? 'Konto Werkora zakłada się w Ustawieniach → Użytkownicy i dostęp; osoba musi raz wejść do modułu Czas pracy. '
            : ''}
          Podaj adres e-mail istniejącego konta, które ma korzystać z tej kartoteki (karta czasu, urlopy).
        </Text>
        <TextInput label="E-mail konta" type="email" value={email} onChange={(ev) => setEmail(ev.currentTarget.value)} />
        <Button loading={save.isPending} disabled={!email} onClick={() => save.mutate()}>
          Powiąż
        </Button>
      </Stack>
    </Modal>
  )
}

export default function EmployeeDetail() {
  const id = Number(useParams().id)
  const { data: me } = useMe()
  const d = useDicts()
  const qc = useQueryClient()
  const [modal, setModal] = useState<'' | 'edit' | 'terms' | 'end' | 'account' | 'link'>('')
  const emp = useQuery({ queryKey: ['employee', id], queryFn: () => api<Employee>(`/employees/${id}`) })
  const terms = useQuery({ queryKey: ['employee', id, 'terms'], queryFn: () => api<Terms[]>(`/employees/${id}/terms`) })
  const manage = can(me, 'employee.manage')
  const platformAdmin = usePlatformAdmin()
  const history = useQuery({
    queryKey: ['employee', id, 'history'],
    queryFn: () => api<{ ts: string; action: string; user: string | null; detail: Record<string, unknown> }[]>(`/employees/${id}/history`),
    enabled: manage,
  })
  const e = emp.data
  if (!e) return null
  const t = e.current_terms
  const name = (rows: { id: number; name: string }[], v: number | null) => rows.find((r) => r.id === v)?.name
  const schedule = d.schedules.find((s) => s.id === t?.schedule_id)?.name
  const today = isoToday()

  async function cancelTerms(termsId: number) {
    try {
      await api(`/employees/${id}/terms/${termsId}`, { method: 'DELETE' })
      notifyOk('Anulowano zaplanowaną zmianę')
      qc.invalidateQueries({ queryKey: ['employee', id] })
    } catch (err) {
      notifyError(err)
    }
  }

  return (
    <Stack>
      <Anchor component={Link} to="/pracownicy" size="sm">
        ← Pracownicy
      </Anchor>
      <Group justify="space-between">
        <Group>
          <Title order={2}>
            {e.first_name} {e.last_name}
          </Title>
          <Badge color={STATUS_LABELS[e.status].color} variant="light">
            {STATUS_LABELS[e.status].label}
          </Badge>
        </Group>
        {manage && (
          <Menu position="bottom-end">
            <Menu.Target>
              <Button variant="light" rightSection={<IconChevronDown size={14} />}>
                Działania
              </Button>
            </Menu.Target>
            <Menu.Dropdown>
              <Menu.Item onClick={() => setModal('edit')}>Edytuj dane</Menu.Item>
              {e.status !== 'ended' && <Menu.Item onClick={() => setModal('terms')}>Nowe warunki od dnia</Menu.Item>}
              {!e.user_id && can(me, 'user.manage') && !WERKORA && <Menu.Item onClick={() => setModal('account')}>Utwórz konto</Menu.Item>}
              {!e.user_id && WERKORA && platformAdmin && (
                // konto Werkora zakłada się we wspólnych ustawieniach; formularz dostaje imię i e-mail z kartoteki,
                // a przy pierwszym wejściu do Czasu pracy konto samo łączy się z tą kartoteką (ten sam e-mail)
                <Menu.Item component="a" href={addPersonUrl(`${e.first_name} ${e.last_name}`.trim(), e.email ?? '')}>
                  Utwórz konto Werkora
                </Menu.Item>
              )}
              {!e.user_id && can(me, 'user.manage') && <Menu.Item onClick={() => setModal('link')}>Powiąż z kontem</Menu.Item>}
              {!e.cooperation_end && (
                <Menu.Item color={TONE.danger} onClick={() => setModal('end')}>
                  Zakończ współpracę
                </Menu.Item>
              )}
            </Menu.Dropdown>
          </Menu>
        )}
      </Group>

      <SimpleGrid cols={{ base: 1, md: 2 }}>
        <Card withBorder>
          <Title order={4} mb="sm">
            Dane
          </Title>
          <SimpleGrid cols={2}>
            <Field label="E-mail">{e.email}</Field>
            <Field label="Telefon">{e.phone}</Field>
            <Field label="Numer ewidencyjny">{e.employee_no}</Field>
            <Field label="Adres">
              {[e.address_street, [e.address_postal_code, e.address_city].filter(Boolean).join(' ')].filter(Boolean).join(', ')}
            </Field>
            <Field label="Współpraca">
              {fmtDate(e.cooperation_start)} – {e.cooperation_end ? fmtDate(e.cooperation_end) : 'obecnie'}
            </Field>
            <Field label="Konto w systemie">{e.user_id ? 'tak' : 'brak'}</Field>
          </SimpleGrid>
        </Card>
        <Card withBorder>
          <Title order={4} mb="sm">
            Obecne warunki
          </Title>
          {t ? (
            <SimpleGrid cols={2}>
              <Field label="Umowa">{CONTRACT_LABELS[t.contract_type]}</Field>
              {t.contract_type === 'UOP' && <Field label="Wymiar">{fmtFte(t.fte)}</Field>}
              {t.contract_type === 'UOP' && <Field label="System czasu pracy">{WTS_LABELS[t.working_time_system]}</Field>}
              {t.contract_type === 'UOP' && <Field label="Okres rozliczeniowy">{`${t.settlement_months} mies.`}</Field>}
              <Field label="Stanowisko">{e.position}</Field>
              <Field label="Zespół">{e.team}</Field>
              <Field label="Przełożony">{t.manager_user_id ? d.userName(t.manager_user_id) : null}</Field>
              <Field label="Harmonogram">{schedule}</Field>
              <Field label="Obowiązują od">{fmtDate(t.valid_from)}</Field>
            </SimpleGrid>
          ) : (
            <Text c="dimmed">Brak warunków</Text>
          )}
        </Card>
      </SimpleGrid>

      {can(me, 'pay.view') && <PaySection employeeId={id} />}

      {can(me, 'documents.manage') && <EmployeeDocuments employeeId={id} />}

      <Card withBorder>
        <Title order={4} mb="sm">
          Historia warunków
        </Title>
        <Table.ScrollContainer minWidth={640}>
          <Table>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Okres</Table.Th>
                <Table.Th>Umowa</Table.Th>
                <Table.Th>Stanowisko / zespół</Table.Th>
                <Table.Th>Powód zmiany</Table.Th>
                <Table.Th />
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {[...(terms.data ?? [])].reverse().map((x) => (
                <Table.Tr key={x.id}>
                  <Table.Td>
                    {fmtDate(x.valid_from)} – {x.valid_to ? fmtDate(x.valid_to) : 'obecnie'}
                  </Table.Td>
                  <Table.Td>
                    {CONTRACT_LABELS[x.contract_type]}
                    {x.contract_type === 'UOP' && `, ${fmtFte(x.fte)}`}
                  </Table.Td>
                  <Table.Td>{[name(d.positions, x.position_id), name(d.teams, x.team_id)].filter(Boolean).join(' / ') || '–'}</Table.Td>
                  <Table.Td>{x.change_reason ?? '–'}</Table.Td>
                  <Table.Td>
                    {manage && x.valid_from > today && (
                      <Button size="compact-xs" variant="subtle" color={TONE.danger} onClick={() => cancelTerms(x.id)}>
                        Anuluj
                      </Button>
                    )}
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      </Card>

      {manage && !!history.data?.length && (
        <Card withBorder>
          <Title order={4} mb="sm">
            Dziennik zmian
          </Title>
          {history.data.slice(0, 20).map((h, i) => (
            <Text key={i} size="sm">
              {fmtDateTime(h.ts)} · {h.user ?? 'system'} · {ACTIONS[h.action] ?? h.action}
              {historyDetail(h.action, h.detail)}
            </Text>
          ))}
        </Card>
      )}

      {modal === 'edit' && <EditProfile e={e} onClose={() => setModal('')} />}
      {modal === 'terms' && <NewTerms e={e} onClose={() => setModal('')} />}
      {modal === 'end' && <EndCooperation e={e} onClose={() => setModal('')} />}
      {modal === 'account' && <CreateAccount e={e} onClose={() => setModal('')} />}
      {modal === 'link' && <LinkAccount e={e} onClose={() => setModal('')} />}
    </Stack>
  )
}
