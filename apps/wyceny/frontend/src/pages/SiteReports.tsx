import {
  Accordion,
  Alert,
  Badge,
  Button,
  Card,
  Divider,
  Grid,
  Group,
  Modal,
  NumberInput,
  Select,
  Stack,
  Switch,
  Table,
  Text,
  TextInput,
  Textarea,
  UnstyledButton,
} from '@mantine/core'
import { IconFileText, IconTrash } from '@tabler/icons-react'
import { useInfiniteQuery, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useCanEdit } from '../App'
import { download, api, fmtDate, fmtMoney, fmtNum, notifyError, notifyOk } from '../api'

/** Szef: raporty z budowy wysłane przez pracowników, po prawej koszt zlecenia i protokół dla klienta. */

function ProtocolModal({ project, onClose }: { project: any; onClose: () => void }) {
  const [f, setF] = useState<any>({
    title: 'Protokół wykonanych prac',
    date_from: '', // puste = wszystkie raporty zlecenia (lista może być wczytana tylko częściowo)
    date_to: '',
    amount_net: '',
    show_workers: true,
    notes: '',
  })
  const [busy, setBusy] = useState(false)
  const set = (k: string, v: any) => setF((x: any) => ({ ...x, [k]: v }))
  async function make() {
    setBusy(true)
    try {
      await download(`/projects/${project.project_id}/site-protocol`, {
        method: 'POST',
        body: {
          title: f.title,
          date_from: f.date_from || null,
          date_to: f.date_to || null,
          amount_net: f.amount_net === '' ? null : String(f.amount_net),
          show_workers: f.show_workers,
          notes: f.notes,
        },
      })
      notifyOk('Protokół pobrany – wydrukuj i daj klientowi do podpisu')
      onClose()
    } catch (e) {
      notifyError(e)
    } finally {
      setBusy(false)
    }
  }
  return (
    <Modal opened onClose={onClose} title={`Dokument dla klienta – ${project.project_name}`} size="lg">
      <Stack>
        <Text size="sm" c="dimmed">
          PDF z wbudowanym materiałem (ilości) i godzinami pracy z raportów, z miejscem na podpis klienta. Ceny zakupu i stawki nie trafiają do dokumentu.
        </Text>
        <TextInput label="Tytuł" value={f.title} onChange={(e) => set('title', e.currentTarget.value)} />
        <Group grow>
          <TextInput label="Od dnia" type="date" value={f.date_from} onChange={(e) => set('date_from', e.currentTarget.value)} />
          <TextInput label="Do dnia" type="date" value={f.date_to} onChange={(e) => set('date_to', e.currentTarget.value)} />
        </Group>
        <NumberInput
          label="Kwota do zapłaty netto (opcjonalnie)"
          description={`Pojawi się w protokole z VAT. Dla porównania: wycena netto ${fmtMoney(project.estimate_net, project.currency)}`}
          min={0}
          decimalScale={2}
          decimalSeparator=","
          thousandSeparator=" "
          value={f.amount_net}
          onChange={(v) => set('amount_net', v)}
        />
        <Switch label="Pokaż nazwiska pracowników" checked={f.show_workers} onChange={(e) => set('show_workers', e.currentTarget.checked)} />
        <Textarea label="Uwagi w protokole" autosize minRows={2} value={f.notes} onChange={(e) => set('notes', e.currentTarget.value)} />
        <Group justify="flex-end">
          <Button variant="default" onClick={onClose}>
            Anuluj
          </Button>
          <Button leftSection={<IconFileText size={16} />} loading={busy} onClick={make} disabled={!f.title.trim()}>
            Pobierz PDF do podpisu
          </Button>
        </Group>
      </Stack>
    </Modal>
  )
}

function CostPanel({ cost, onProtocol }: { cost: any; onProtocol: () => void }) {
  const nav = useNavigate()
  const total = Number(cost.total_cost)
  const est = Number(cost.estimate_net)
  const pct = est > 0 ? Math.round((total / est) * 100) : null
  const row = (label: string, v: string, bold = false) => (
    <Group justify="space-between">
      <Text size="sm" fw={bold ? 700 : 400}>
        {label}
      </Text>
      <Text size="sm" fw={bold ? 700 : 500} className="num">
        {v}
      </Text>
    </Group>
  )
  return (
    <Card withBorder className="site-cost">
      <Text size="xs" c="dimmed" tt="uppercase" fw={600}>
        Koszt zlecenia
      </Text>
      <UnstyledButton onClick={() => nav(`/projekty/${cost.project_id}`)}>
        <Text fw={600} mt={4}>
          {cost.project_name}
        </Text>
        <Text size="xs" c="dimmed">
          {cost.project_number}
          {cost.client_name ? ` · ${cost.client_name}` : ''}
        </Text>
      </UnstyledButton>
      <Stack gap={6} mt="md">
        {row('Materiał', fmtMoney(cost.material_cost, cost.currency))}
        {cost.labor_message && Number(cost.labor_hours) === 0
          ? row('Robocizna (karty czasu)', 'brak danych')
          : row(`Robocizna (${fmtNum(cost.labor_hours)} h z kart czasu)`, fmtMoney(cost.labor_cost, cost.currency))}
        {cost.labor_message && (
          <Text size="xs" c="orange">
            {cost.labor_message}
          </Text>
        )}
        {Number(cost.pending_hours) > 0 && (
          <Text size="xs" c="dimmed">
            Karty wysłane, jeszcze niezatwierdzone: {fmtNum(cost.pending_hours)} h (nie wchodzą do kosztu)
          </Text>
        )}
        {Number(cost.reported_hours) > 0 && (
          <Text size="xs" c="dimmed">
            Zgłoszone w raportach: {fmtNum(cost.reported_hours)} h (informacyjnie)
          </Text>
        )}
        <Divider />
        {row('Razem koszt', fmtMoney(cost.total_cost, cost.currency), true)}
        {est > 0 && row('Wycena netto', fmtMoney(cost.estimate_net, cost.currency))}
        {pct !== null && (
          <Text size="xs" c={pct > 100 ? 'red' : 'dimmed'}>
            Koszt to {pct}% wartości wyceny
          </Text>
        )}
        <Text size="xs" c="dimmed">
          z {cost.reports} raportów
        </Text>
      </Stack>
      <Button mt="md" fullWidth leftSection={<IconFileText size={16} />} onClick={onProtocol}>
        Dokument dla klienta
      </Button>
    </Card>
  )
}

export default function SiteReports() {
  const qc = useQueryClient()
  const canEdit = useCanEdit()
  const [pid, setPid] = useState<string | null>(null)
  const [protocol, setProtocol] = useState(false)
  const summary = useQuery<any[]>({ queryKey: ['site-reports', 'summary'], queryFn: () => api('/site-reports/summary') })
  // stronicowanie (B5): po 50 raportów, „Pokaż więcej” dociąga kolejne
  const PAGE = 50
  const pages = useInfiniteQuery<{ items: any[]; total: number }>({
    queryKey: ['site-reports', pid],
    initialPageParam: 0,
    queryFn: ({ pageParam }) => api(`/site-reports?limit=${PAGE}&offset=${pageParam}${pid ? `&project_id=${pid}` : ''}`),
    getNextPageParam: (last, all) => {
      const loaded = all.reduce((n, p) => n + p.items.length, 0)
      return loaded < last.total ? loaded : undefined
    },
  })
  const reports = { data: pages.data?.pages.flatMap((p) => p.items) ?? [] }
  const total = pages.data?.pages[0]?.total ?? 0
  const cost = summary.data?.find((s) => String(s.project_id) === pid)

  async function remove(r: any) {
    if (!window.confirm(`Usunąć raport z ${fmtDate(r.report_date)} (${r.author_name})?`)) return
    try {
      await api(`/site-reports/${r.id}`, { method: 'DELETE' })
      qc.invalidateQueries({ queryKey: ['site-reports'] })
    } catch (e) {
      notifyError(e)
    }
  }

  return (
    <Grid gutter="md">
      <Grid.Col span={{ base: 12, md: 8 }}>
        <Card withBorder>
          <Group mb="sm" justify="space-between">
            <Select
              placeholder="Wszystkie budowy"
              clearable
              searchable
              w={320}
              data={(summary.data ?? []).map((s) => ({ value: String(s.project_id), label: `${s.project_number} – ${s.project_name}` }))}
              value={pid}
              onChange={setPid}
            />
            <Text size="sm" c="dimmed">
              Pracownicy wysyłają raporty z telefonu: menu „Raport z budowy”.
            </Text>
          </Group>
          {reports.data.length === 0 ? (
            <Text c="dimmed" ta="center" py="lg">
              Brak raportów z budowy
            </Text>
          ) : (
            <Accordion variant="separated" chevronPosition="left">
              {reports.data.map((r) => (
                <Accordion.Item key={r.id} value={String(r.id)}>
                  <Accordion.Control>
                    <Group justify="space-between" wrap="nowrap" gap="xs">
                      <div style={{ minWidth: 0 }}>
                        <Text fw={500} truncate>
                          {r.project_name}
                        </Text>
                        <Text size="xs" c="dimmed">
                          {fmtDate(r.report_date)} · {r.author_name} · {fmtNum(r.labor_hours)} h · {r.materials.length} mat.
                        </Text>
                      </div>
                      <Group gap={6} wrap="nowrap">
                        {r.price_missing && (
                          <Badge size="xs" color="orange" variant="light">
                            brak ceny
                          </Badge>
                        )}
                        <Text fw={600} className="num">
                          {fmtMoney(r.total_cost, r.currency)}
                        </Text>
                      </Group>
                    </Group>
                  </Accordion.Control>
                  <Accordion.Panel>
                    <Stack gap="xs">
                      {r.materials.length > 0 && (
                        <div className="table-scroll">
                          <Table>
                            <Table.Thead>
                              <Table.Tr>
                                <Table.Th>Materiał</Table.Th>
                                <Table.Th className="num">Ilość</Table.Th>
                                <Table.Th className="num">Cena zakupu</Table.Th>
                                <Table.Th className="num">Wartość</Table.Th>
                              </Table.Tr>
                            </Table.Thead>
                            <Table.Tbody>
                              {r.materials.map((m: any) => (
                                <Table.Tr key={m.id}>
                                  <Table.Td>{m.name}</Table.Td>
                                  <Table.Td className="num">
                                    {fmtNum(m.quantity, 3)} {m.unit}
                                  </Table.Td>
                                  <Table.Td className="num">{m.price_missing ? <Text c="orange" size="sm">brak</Text> : fmtMoney(m.unit_cost)}</Table.Td>
                                  <Table.Td className="num">{fmtMoney(m.value)}</Table.Td>
                                </Table.Tr>
                              ))}
                            </Table.Tbody>
                          </Table>
                        </div>
                      )}
                      {r.labor.length > 0 && (
                        <div className="table-scroll">
                          <Table>
                            <Table.Thead>
                              <Table.Tr>
                                <Table.Th>Pracownik</Table.Th>
                                <Table.Th>Rodzaj pracy</Table.Th>
                                <Table.Th className="num">Godziny</Table.Th>
                                <Table.Th className="num">Stawka</Table.Th>
                                <Table.Th className="num">Wartość</Table.Th>
                              </Table.Tr>
                            </Table.Thead>
                            <Table.Tbody>
                              {r.labor.map((x: any) => (
                                <Table.Tr key={x.id}>
                                  <Table.Td>{x.worker_name}</Table.Td>
                                  <Table.Td>{x.trade_name || '—'}</Table.Td>
                                  <Table.Td className="num">{fmtNum(x.hours)}</Table.Td>
                                  <Table.Td className="num">{Number(x.hourly_rate) ? fmtMoney(x.hourly_rate) : <Text c="orange" size="sm">brak</Text>}</Table.Td>
                                  <Table.Td className="num">{fmtMoney(x.value)}</Table.Td>
                                </Table.Tr>
                              ))}
                            </Table.Tbody>
                          </Table>
                        </div>
                      )}
                      {r.note && (
                        <Text size="sm">
                          <b>Uwagi:</b> {r.note}
                        </Text>
                      )}
                      <Group justify="space-between">
                        <Text size="xs" c="dimmed">
                          Materiał {fmtMoney(r.material_cost)} · zgłoszone godziny {fmtNum(r.labor_hours)} h (koszt pracy liczony z kart czasu)
                        </Text>
                        {canEdit && (
                          <Button size="xs" variant="subtle" color="red" leftSection={<IconTrash size={14} />} onClick={() => remove(r)}>
                            Usuń raport
                          </Button>
                        )}
                      </Group>
                    </Stack>
                  </Accordion.Panel>
                </Accordion.Item>
              ))}
            </Accordion>
          )}
          {total > 0 && (
            <Group justify="space-between" mt="sm">
              <Text size="sm" c="dimmed">
                Pokazano {reports.data.length} z {total} raportów
              </Text>
              {pages.hasNextPage && (
                <Button variant="light" size="xs" loading={pages.isFetchingNextPage} onClick={() => pages.fetchNextPage()}>
                  Pokaż więcej
                </Button>
              )}
            </Group>
          )}
        </Card>
      </Grid.Col>
      <Grid.Col span={{ base: 12, md: 4 }}>
        {cost ? (
          <CostPanel cost={cost} onProtocol={() => setProtocol(true)} />
        ) : (
          <Card withBorder className="site-cost">
            <Text size="xs" c="dimmed" tt="uppercase" fw={600} mb="xs">
              Koszt zleceń
            </Text>
            {(summary.data ?? []).length === 0 && (
              <Alert color="gray" p="xs">
                Gdy pracownicy wyślą raporty, tu pojawi się koszt każdego zlecenia.
              </Alert>
            )}
            <Stack gap={4}>
              {(summary.data ?? []).map((s) => (
                <UnstyledButton key={s.project_id} onClick={() => setPid(String(s.project_id))} className="site-cost-row">
                  <Group justify="space-between" wrap="nowrap">
                    <div style={{ minWidth: 0 }}>
                      <Text size="sm" fw={500} truncate>
                        {s.project_name}
                      </Text>
                      <Text size="xs" c="dimmed">
                        {s.reports} raportów · {fmtNum(s.labor_hours)} h
                      </Text>
                    </div>
                    <Text size="sm" fw={600} className="num">
                      {fmtMoney(s.total_cost, s.currency)}
                    </Text>
                  </Group>
                </UnstyledButton>
              ))}
            </Stack>
            {(summary.data ?? []).length > 0 && (
              <Text size="xs" c="dimmed" mt="sm">
                Wybierz zlecenie, aby zobaczyć szczegóły i przygotować dokument dla klienta.
              </Text>
            )}
          </Card>
        )}
      </Grid.Col>
      {protocol && cost && <ProtocolModal project={cost} onClose={() => setProtocol(false)} />}
    </Grid>
  )
}
