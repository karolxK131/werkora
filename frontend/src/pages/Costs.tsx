import {
  ActionIcon,
  Alert,
  Badge,
  Button,
  Card,
  Group,
  Loader,
  ScrollArea,
  SegmentedControl,
  Select,
  Stack,
  Table,
  Text,
  TextInput,
  Title,
} from '@mantine/core'
import { IconChevronLeft, IconChevronRight, IconDownload, IconRefresh } from '@tabler/icons-react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { api, notifyError, notifyOk } from '../api'
import { hm, monthLabel, previousMonth, shiftMonth } from '../records'
import { TONE } from '../theme'

type Group = {
  key: string | number
  name: string
  minutes: number
  by_currency: Record<string, string>
  amount_pln: string
  employer_cost_pln: string | null
  employer_cost_complete: boolean
  default_rate: boolean
  missing_rate: boolean
}
type Fx = { currency: string; rate: string; effective_date: string | null; table_no: string | null; source: string | null }
type Row = {
  employee_name: string
  project_name: string | null
  category_label: string
  minutes: number
  currency: string
  amount: string
  unit_rate: string | null
  default_rate: boolean
  rate: string | null
  amount_pln: string | null
}
type Report = {
  month: string
  status: 'frozen' | 'provisional'
  estimated: boolean
  pending_timesheets: number
  missing_rates: string[]
  fx: Fx[]
  by_employee: Group[]
  by_project: Group[]
  totals: Group | null
  rows: Row[]
}
type Rate = { id: number; currency: string; source: string; table_no: string | null; effective_date: string; rate: string; note: string | null }
type Currency = { code: string; name: string }

const nf = new Intl.NumberFormat('pl-PL', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const money = (v: string | null | undefined, cur = '') => (v === null || v === undefined ? '–' : `${nf.format(Number(v))}${cur ? ` ${cur}` : ''}`)
const fmtDay = (s: string | null) => (s ? `${s.slice(8, 10)}.${s.slice(5, 7)}.${s.slice(0, 4)}` : '–')

/** Koszty pracy w miesiącu – tylko szef (D-06). */
export default function Costs() {
  const { month: param } = useParams()
  const nav = useNavigate()
  const [fallback] = useState(() => previousMonth(new Date()))
  const month = param && /^\d{4}-\d{2}$/.test(param) ? param : fallback
  const [view, setView] = useState('employee')
  const q = useQuery({ queryKey: ['costs', month], queryFn: () => api<Report>(`/costs/${month}`) })
  const r = q.data
  const currencies = r ? [...new Set((r.totals ? Object.keys(r.totals.by_currency) : []))].sort() : []
  const groups = r ? (view === 'employee' ? r.by_employee : r.by_project) : []

  return (
    <Stack maw={1150}>
      <Group justify="space-between">
        <Title order={2}>Koszty pracy</Title>
        {r && (
          <Badge size="lg" variant={r.status === 'frozen' ? 'filled' : 'light'}
                 color={r.status === 'frozen' ? TONE.locked : r.estimated ? TONE.warning : TONE.neutral}>
            {r.status === 'frozen' ? 'Zamrożone' : r.estimated ? 'Szacunek – miesiąc trwa' : 'Niezamrożone'}
          </Badge>
        )}
      </Group>
      <Group justify="center" gap="xs">
        <ActionIcon variant="subtle" aria-label="Poprzedni miesiąc" onClick={() => nav(`/koszty/${shiftMonth(month, -1)}`)}>
          <IconChevronLeft size={18} />
        </ActionIcon>
        <Text fw={600} miw={180} ta="center">
          {monthLabel(month)}
        </Text>
        <ActionIcon variant="subtle" aria-label="Następny miesiąc" onClick={() => nav(`/koszty/${shiftMonth(month, 1)}`)}>
          <IconChevronRight size={18} />
        </ActionIcon>
      </Group>
      {q.isLoading && <Loader />}
      {r && (
        <>
          {r.missing_rates.length > 0 && (
            <Alert color={TONE.danger} variant="light" title="Brak kursu">
              Brak kursu dla: {r.missing_rates.join(', ')}. Pobierz kursy z NBP albo wpisz kurs ręczny poniżej.
              Bez kursu miesiąca nie da się zablokować.
            </Alert>
          )}
          {r.status === 'provisional' && r.pending_timesheets > 0 && (
            <Alert color={TONE.warning} variant="light">
              Karty niezatwierdzone w tym miesiącu: {r.pending_timesheets}. Ich godziny nie są jeszcze w kosztach.
            </Alert>
          )}
          {r.totals ? (
            <Card withBorder>
              <Group gap="xl">
                <div>
                  <Text size="xs" c="dimmed">Razem PLN</Text>
                  <Text fw={700} size="xl">{money(r.totals.amount_pln, 'PLN')}</Text>
                </div>
                {currencies.map((c) => (
                  <div key={c}>
                    <Text size="xs" c="dimmed">W walucie {c}</Text>
                    <Text fw={600}>{money(r.totals!.by_currency[c], c)}</Text>
                  </div>
                ))}
                <div>
                  <Text size="xs" c="dimmed">Godziny</Text>
                  <Text fw={600}>{hm(r.totals.minutes)}</Text>
                </div>
                {r.totals.employer_cost_pln && (
                  <div>
                    <Text size="xs" c="dimmed">
                      Szac. koszt pracodawcy{r.totals.employer_cost_complete ? '' : ' (część osób)'}
                    </Text>
                    <Text fw={600}>{money(r.totals.employer_cost_pln, 'PLN')}</Text>
                  </div>
                )}
              </Group>
              {r.fx.length > 0 && (
                <Text size="xs" c="dimmed" mt="sm">
                  Kursy:{' '}
                  {r.fx.map((f) => `${f.currency} ${Number(f.rate).toFixed(4)} z ${fmtDay(f.effective_date)}`
                    + (f.source === 'NBP' ? `, tabela ${f.table_no}` : ' (kurs ręczny)')).join(' · ')}
                  . Koszt operacyjny, bez podatków i składek.
                </Text>
              )}
            </Card>
          ) : (
            <Text c="dimmed">Brak kosztów – nikt nie ma w tym miesiącu warunków wynagrodzenia.</Text>
          )}

          {r.totals && (
            <Card withBorder>
              <Group justify="space-between" mb="xs">
                <SegmentedControl value={view} onChange={setView} data={[
                  { value: 'employee', label: 'Pracownicy' },
                  { value: 'project', label: 'Projekty' },
                  { value: 'rows', label: 'Szczegóły' },
                ]} />
                <Button size="xs" variant="light" leftSection={<IconDownload size={14} />} component="a"
                        href={`/api/v1/costs/${month}/export`}>
                  XLSX
                </Button>
              </Group>
              <ScrollArea>
                {view !== 'rows' ? (
                  <Table striped miw={700} fz="sm">
                    <Table.Thead>
                      <Table.Tr>
                        <Table.Th>{view === 'employee' ? 'Pracownik' : 'Projekt / pozycja'}</Table.Th>
                        <Table.Th ta="right">Godziny</Table.Th>
                        {currencies.map((c) => <Table.Th key={c} ta="right">Kwota {c}</Table.Th>)}
                        <Table.Th ta="right">Razem PLN</Table.Th>
                        <Table.Th ta="right">Szac. koszt pracodawcy</Table.Th>
                      </Table.Tr>
                    </Table.Thead>
                    <Table.Tbody>
                      {groups.map((g) => (
                        <Table.Tr key={String(g.key)}>
                          <Table.Td>
                            {g.name}
                            {g.default_rate && <Badge ml={6} size="xs" variant="light" color={TONE.neutral}>stawka domyślna</Badge>}
                            {g.missing_rate && <Badge ml={6} size="xs" variant="light" color={TONE.danger}>brak kursu</Badge>}
                          </Table.Td>
                          <Table.Td ta="right">{hm(g.minutes)}</Table.Td>
                          {currencies.map((c) => <Table.Td key={c} ta="right">{g.by_currency[c] ? money(g.by_currency[c]) : ''}</Table.Td>)}
                          <Table.Td ta="right" fw={600}>{money(g.amount_pln)}</Table.Td>
                          <Table.Td ta="right">{money(g.employer_cost_pln)}</Table.Td>
                        </Table.Tr>
                      ))}
                    </Table.Tbody>
                  </Table>
                ) : (
                  <Table striped miw={820} fz="sm">
                    <Table.Thead>
                      <Table.Tr>
                        <Table.Th>Pracownik</Table.Th>
                        <Table.Th>Projekt / pozycja</Table.Th>
                        <Table.Th ta="right">Godziny</Table.Th>
                        <Table.Th ta="right">Stawka</Table.Th>
                        <Table.Th ta="right">Kwota</Table.Th>
                        <Table.Th ta="right">Kurs</Table.Th>
                        <Table.Th ta="right">PLN</Table.Th>
                      </Table.Tr>
                    </Table.Thead>
                    <Table.Tbody>
                      {r.rows.map((x, i) => (
                        <Table.Tr key={i}>
                          <Table.Td>{x.employee_name}</Table.Td>
                          <Table.Td>{x.project_name ?? x.category_label}</Table.Td>
                          <Table.Td ta="right">{x.minutes ? hm(x.minutes) : ''}</Table.Td>
                          <Table.Td ta="right">
                            {x.unit_rate ? money(x.unit_rate) : ''}
                            {x.default_rate && ' *'}
                          </Table.Td>
                          <Table.Td ta="right">{money(x.amount, x.currency)}</Table.Td>
                          <Table.Td ta="right">{x.currency === 'PLN' ? '' : x.rate ? Number(x.rate).toFixed(4) : '–'}</Table.Td>
                          <Table.Td ta="right">{money(x.amount_pln)}</Table.Td>
                        </Table.Tr>
                      ))}
                    </Table.Tbody>
                  </Table>
                )}
              </ScrollArea>
              {view === 'rows' && r.rows.some((x) => x.default_rate) && (
                <Text size="xs" c="dimmed" mt="xs">
                  * stawka domyślna: pensja / wymiar godzin miesiąca – ustaw stawkę kosztu w warunkach wynagrodzenia.
                </Text>
              )}
            </Card>
          )}
          <Rates month={month} />
        </>
      )}
    </Stack>
  )
}

function Rates({ month }: { month: string }) {
  const qc = useQueryClient()
  const end = `${month}-${new Date(Number(month.slice(0, 4)), Number(month.slice(5, 7)), 0).getDate()}`
  const rates = useQuery({
    queryKey: ['rates', month],
    queryFn: () => api<Rate[]>(`/currency/rates?date_from=${month}-01&date_to=${end}`),
  })
  const curr = useQuery({ queryKey: ['currencies'], queryFn: () => api<Currency[]>('/currency/currencies') })
  const [form, setForm] = useState({ currency: 'EUR', effective_date: end, rate: '', note: '' })
  const [busy, setBusy] = useState(false)
  const refresh = () => {
    qc.invalidateQueries({ queryKey: ['rates', month] })
    qc.invalidateQueries({ queryKey: ['costs', month] })
  }
  const run = async (fn: () => Promise<unknown>, ok: string) => {
    setBusy(true)
    try {
      await fn()
      notifyOk(ok)
      refresh()
    } catch (e) {
      notifyError(e)
    } finally {
      setBusy(false)
    }
  }
  const last = Object.values(
    (rates.data ?? []).reduce<Record<string, Rate>>((acc, x) => {
      if (!acc[x.currency]) acc[x.currency] = x
      return acc
    }, {}),
  )
  return (
    <Card withBorder>
      <Group justify="space-between" mb="xs">
        <Text fw={600}>Kursy walut – {monthLabel(month)}</Text>
        <Button size="xs" variant="light" leftSection={<IconRefresh size={14} />} loading={busy}
                onClick={() => run(() => api('/currency/rates/fetch', { body: { date_from: `${month}-01`, date_to: end } }),
                  'Kursy NBP pobrane')}>
          Pobierz z NBP
        </Button>
      </Group>
      {last.length === 0 && <Text size="sm" c="dimmed">Brak kursów w tym miesiącu.</Text>}
      {last.map((x) => (
        <Text key={x.currency} size="sm">
          {x.currency}: <b>{Number(x.rate).toFixed(4)}</b> z {fmtDay(x.effective_date)} ·{' '}
          {x.source === 'NBP' ? `tabela ${x.table_no}` : `kurs ręczny${x.note ? ` (${x.note})` : ''}`}
        </Text>
      ))}
      <Text size="sm" fw={600} mt="md">Kurs ręczny (waluta spoza tabel NBP albo awaria API)</Text>
      <Group gap="xs" align="flex-end" mt={4}>
        <Select label="Waluta" w={110} data={(curr.data ?? []).filter((c) => c.code !== 'PLN').map((c) => c.code)}
                value={form.currency} onChange={(v) => setForm({ ...form, currency: v || 'EUR' })} allowDeselect={false} />
        <TextInput label="Data" type="date" w={160} value={form.effective_date}
                   onChange={(e) => setForm({ ...form, effective_date: e.currentTarget.value })} />
        <TextInput label="Kurs (PLN)" w={120} value={form.rate} placeholder="4,2500"
                   onChange={(e) => setForm({ ...form, rate: e.currentTarget.value })} />
        <TextInput label="Uwaga" w={200} value={form.note} onChange={(e) => setForm({ ...form, note: e.currentTarget.value })} />
        <Button loading={busy} disabled={!Number(form.rate.replace(',', '.'))}
                onClick={() => run(() => api('/currency/rates/manual', {
                  body: { ...form, rate: form.rate.replace(',', '.'), note: form.note || null },
                }).then(() => setForm({ ...form, rate: '', note: '' })), 'Kurs zapisany')}>
          Zapisz kurs
        </Button>
      </Group>
    </Card>
  )
}
