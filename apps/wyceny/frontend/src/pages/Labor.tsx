import { Alert, Badge, Button, Card, Group, Modal, NumberInput, Select, Stack, Table, Tabs, Text, TextInput, Title } from '@mantine/core'
import { IconPlus } from '@tabler/icons-react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useCanEdit, useCanSeeCosts } from '../App'
import { MoreOptions } from '../components/MoreOptions'
import { api, notifyError, notifyOk } from '../api'
import { EditableText } from '../components/Editable'
import { useAppConfig } from '../appConfig'

function Norms() {
  const qc = useQueryClient()
  const canEdit = useCanEdit()
  const [q, setQ] = useState('')
  const { data = [] } = useQuery({ queryKey: ['labor-norms', q], queryFn: () => api(`/labor-norms?q=${encodeURIComponent(q)}`) })
  const costs = useCanSeeCosts()
  const trades = useQuery({ queryKey: ['trades'], queryFn: () => api('/labor-trades'), enabled: costs })
  const tradeNames = [...new Set<string>((trades.data || []).map((t: any) => t.name))]
  const [open, setOpen] = useState(false)
  const [f, setF] = useState<any>({ code: '', name: '', category: '', unit: 'szt', norm_hours: 0.5, trade_name: 'Elektryk' })

  async function save(n: any, patch: any) {
    try {
      const body = { ...n, ...patch }
      for (const k of ['id', 'created_at', 'updated_at', 'is_demo', 'archived']) delete body[k]
      for (const k of ['norm_hours', 'hours_difficult', 'hours_very_difficult']) body[k] = body[k] === '' || body[k] == null ? (k === 'norm_hours' ? '0' : null) : String(body[k])
      await api(`/labor-norms/${n.id}`, { method: 'PUT', body })
      qc.invalidateQueries({ queryKey: ['labor-norms'] })
    } catch (e) {
      notifyError(e)
    }
  }

  return (
    <Stack>
      <Alert color="orange" p="xs">
        Czasy startowe są danymi demonstracyjnymi, a nie oficjalnymi normatywami (KNR itp.). Ustaw własne czasy – zmiana dotyczy nowych pozycji; zapisane wyceny mają własne kopie.
      </Alert>
      <Group>
        <TextInput placeholder="Szukaj czynności" value={q} onChange={(e) => setQ(e.currentTarget.value)} style={{ flex: 1 }} />
        {canEdit && (
          <Button leftSection={<IconPlus size={16} />} onClick={() => setOpen(true)}>
            Nowa czynność / usługa
          </Button>
        )}
      </Group>
      <div className="table-scroll">
        <Table>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>Kod</Table.Th>
              <Table.Th>Czynność</Table.Th>
              <Table.Th>J.m.</Table.Th>
              <Table.Th className="num">Standard [h]</Table.Th>
              <Table.Th className="num">Trudne [h]</Table.Th>
              <Table.Th className="num">B. trudne [h]</Table.Th>
              <Table.Th>Rodzaj pracy (stawka)</Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {data.map((n: any) => (
              <Table.Tr key={n.id}>
                <Table.Td>{n.code}</Table.Td>
                <Table.Td>
                  {canEdit ? <EditableText w={300} value={n.name} onSave={(v) => save(n, { name: v })} /> : n.name}
                  {n.is_demo && (
                    <Badge size="xs" color="orange" ml={4} className="demo-badge">
                      DEMO
                    </Badge>
                  )}
                </Table.Td>
                <Table.Td>{canEdit ? <EditableText w={60} value={n.unit} onSave={(v) => save(n, { unit: v })} /> : n.unit}</Table.Td>
                <Table.Td>
                  <EditableText numeric w={80} align="right" disabled={!canEdit} value={n.norm_hours} onSave={(v) => save(n, { norm_hours: v })} />
                  <Text size="10px" c="dimmed" ta="right">
                    {Math.round(Number(n.norm_hours) * 60)} min
                  </Text>
                </Table.Td>
                <Table.Td>
                  <EditableText numeric w={80} align="right" disabled={!canEdit} value={n.hours_difficult} placeholder="×wsp." onSave={(v) => save(n, { hours_difficult: v })} />
                </Table.Td>
                <Table.Td>
                  <EditableText numeric w={80} align="right" disabled={!canEdit} value={n.hours_very_difficult} placeholder="×wsp." onSave={(v) => save(n, { hours_very_difficult: v })} />
                </Table.Td>
                <Table.Td>
                  <Select size="xs" w={170} data={[...new Set([...tradeNames, n.trade_name].filter(Boolean))]} value={n.trade_name} disabled={!canEdit} onChange={(v) => v && save(n, { trade_name: v })} />
                </Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      </div>
      <Text size="xs" c="dimmed">
        Puste pola „Trudne / B. trudne” = czas standardowy × współczynnik poziomu trudności. Wpisany czas ma pierwszeństwo przed współczynnikiem.
      </Text>
      <Modal opened={open} onClose={() => setOpen(false)} title="Nowa czynność">
        <Stack>
          <TextInput label="Kod" value={f.code} onChange={(e) => setF({ ...f, code: e.currentTarget.value })} />
          <TextInput label="Nazwa" value={f.name} onChange={(e) => setF({ ...f, name: e.currentTarget.value })} />
          <Select label="Jednostka" data={['szt', 'm', 'm²', 'kpl', 'h', 'pkt', 'pomieszczenie']} value={f.unit} onChange={(v) => setF({ ...f, unit: v })} searchable />
          <NumberInput label="Czas standardowy [h]" decimalSeparator="," step={0.05} value={f.norm_hours} onChange={(v) => setF({ ...f, norm_hours: v })} />
          <Select label="Rodzaj pracy" data={tradeNames} value={f.trade_name} onChange={(v) => setF({ ...f, trade_name: v })} />
          <MoreOptions>
            <TextInput label="Kategoria" value={f.category} onChange={(e) => setF({ ...f, category: e.currentTarget.value })} />
          </MoreOptions>
          <Button
            disabled={!f.code || !f.name}
            onClick={async () => {
              try {
                await api('/labor-norms', { body: { ...f, norm_hours: String(f.norm_hours) } })
                qc.invalidateQueries({ queryKey: ['labor-norms'] })
                setOpen(false)
                notifyOk('Dodano czynność')
              } catch (e) {
                notifyError(e)
              }
            }}
          >
            Zapisz
          </Button>
        </Stack>
      </Modal>
    </Stack>
  )
}

function Trades() {
  const cfg = useAppConfig()
  const qc = useQueryClient()
  const canEdit = useCanEdit()
  const { data = [] } = useQuery({ queryKey: ['trades'], queryFn: () => api('/labor-trades') })
  const [n, setN] = useState({ name: '', market: 'PL', hourly_rate: '' })
  return (
    <Stack>
      <Text size="sm" c="dimmed">
        Stawki godzinowe są osobne dla każdego rynku i nie są przenoszone między krajami. Zmiana stawki dotyczy nowych pozycji (lub „Aktualizuj ceny z bazy” w projekcie).
      </Text>
      <Table w="auto">
        <Table.Thead>
          <Table.Tr>
            <Table.Th>Rodzaj pracy</Table.Th>
            <Table.Th>Rynek</Table.Th>
            <Table.Th className="num">Stawka / h</Table.Th>
            <Table.Th />
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {data.map((t: any) => (
            <Table.Tr key={t.id}>
              <Table.Td>{t.name}</Table.Td>
              <Table.Td>
                {t.market} ({t.currency})
              </Table.Td>
              <Table.Td>
                <EditableText
                  numeric
                  w={100}
                  align="right"
                  disabled={!canEdit}
                  value={t.hourly_rate}
                  onSave={async (v) => {
                    try {
                      await api(`/labor-trades/${t.id}`, { method: 'PUT', body: { name: t.name, market: t.market, currency: t.currency, hourly_rate: v || '0' } })
                      qc.invalidateQueries({ queryKey: ['trades'] })
                    } catch (e) {
                      notifyError(e)
                    }
                  }}
                />
              </Table.Td>
              <Table.Td>
                {t.is_demo && (
                  <Badge size="xs" color="orange" className="demo-badge">
                    DEMO
                  </Badge>
                )}
                {Number(t.hourly_rate) === 0 && (
                  <Badge size="xs" color="red">
                    ustaw stawkę
                  </Badge>
                )}
              </Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
      {canEdit && (
        <Group align="flex-end">
          <TextInput label="Nowy rodzaj pracy" value={n.name} onChange={(e) => setN({ ...n, name: e.currentTarget.value })} />
          <Select label="Rynek" w={100} data={cfg.enabled_markets} value={n.market} onChange={(v) => setN({ ...n, market: v || 'PL' })} />
          <TextInput label="Stawka" w={100} value={n.hourly_rate} onChange={(e) => setN({ ...n, hourly_rate: e.currentTarget.value })} />
          <Button
            disabled={!n.name}
            onClick={async () => {
              try {
                await api('/labor-trades', { body: { ...n, currency: n.market === 'PL' ? 'PLN' : 'EUR', hourly_rate: n.hourly_rate.replace(',', '.') || '0' } })
                qc.invalidateQueries({ queryKey: ['trades'] })
                setN({ name: '', market: 'PL', hourly_rate: '' })
              } catch (e) {
                notifyError(e)
              }
            }}
          >
            Dodaj
          </Button>
        </Group>
      )}
    </Stack>
  )
}

function Factors() {
  const qc = useQueryClient()
  const canEdit = useCanEdit()
  const { data = [] } = useQuery({ queryKey: ['factors'], queryFn: () => api('/difficulty-factors') })
  const [n, setN] = useState({ code: '', name: '', kind: 'condition', multiplier: '1.1' })
  const save = async (body: any): Promise<boolean> => {
    try {
      await api(`/difficulty-factors/${body.code}`, { method: 'PUT', body: { ...body, multiplier: String(body.multiplier) } })
      qc.invalidateQueries({ queryKey: ['factors'] })
      return true
    } catch (e) {
      notifyError(e)
      return false
    }
  }
  // kod z polskimi literami: ą → a, ł → l itd. (zamiast „_”)
  const slug = (v: string) =>
    v
      .toLowerCase()
      .replace(/ł/g, 'l')
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .replace(/[^a-z0-9_]/g, '_')
  async function add() {
    // formularz „Dodaj” nie może nadpisać istniejącego współczynnika (np. „standard”)
    if (data.some((f: any) => f.code === n.code)) return notifyError(new Error(`Współczynnik „${n.code}” już istnieje – zmień jego mnożnik w tabeli albo wybierz inny kod`))
    if (await save(n)) setN({ code: '', name: '', kind: 'condition', multiplier: '1.1' })
  }
  return (
    <Stack>
      <Text size="sm" c="dimmed">
        Poziom trudności (jeden na pozycję) i warunki wykonania (można łączyć – mnożą się). Nowe projekty kopiują te wartości; zmiana tutaj nie zmienia istniejących wycen.
      </Text>
      <Table w="auto">
        <Table.Thead>
          <Table.Tr>
            <Table.Th>Kod</Table.Th>
            <Table.Th>Nazwa</Table.Th>
            <Table.Th>Rodzaj</Table.Th>
            <Table.Th className="num">Mnożnik czasu</Table.Th>
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {data.map((f: any) => (
            <Table.Tr key={f.code}>
              <Table.Td>{f.code}</Table.Td>
              <Table.Td>
                {f.name}{' '}
                {f.is_demo && (
                  <Badge size="xs" color="orange" className="demo-badge">
                    DEMO
                  </Badge>
                )}
              </Table.Td>
              <Table.Td>{f.kind === 'level' ? 'poziom trudności' : 'warunek'}</Table.Td>
              <Table.Td>
                <EditableText numeric w={80} align="right" disabled={!canEdit || f.code === 'standard'} value={f.multiplier} onSave={(v) => save({ ...f, multiplier: v })} />
              </Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
      {canEdit && (
        <Group align="flex-end">
          <TextInput label="Kod (małe litery)" value={n.code} onChange={(e) => setN({ ...n, code: slug(e.currentTarget.value) })} />
          <TextInput label="Nazwa" value={n.name} onChange={(e) => setN({ ...n, name: e.currentTarget.value })} />
          <Select
            label="Rodzaj"
            w={170}
            data={[
              { value: 'condition', label: 'warunek' },
              { value: 'level', label: 'poziom trudności' },
            ]}
            value={n.kind}
            onChange={(v) => setN({ ...n, kind: v || 'condition' })}
          />
          <TextInput label="Mnożnik" w={90} value={n.multiplier} onChange={(e) => setN({ ...n, multiplier: e.currentTarget.value.replace(',', '.') })} />
          <Button disabled={!n.code || !n.name} onClick={add}>
            Dodaj
          </Button>
        </Group>
      )}
    </Stack>
  )
}

export default function Labor() {
  const costs = useCanSeeCosts()
  return (
    <Stack>
      <Title order={2}>Robocizna i stawki</Title>
      <Card withBorder>
        <Tabs defaultValue="norms">
          <Tabs.List mb="md">
            <Tabs.Tab value="norms">Normy czasu (baza usług)</Tabs.Tab>
            {costs && <Tabs.Tab value="trades">Stawki godzinowe</Tabs.Tab>}
            <Tabs.Tab value="factors">Współczynniki trudności</Tabs.Tab>
          </Tabs.List>
          <Tabs.Panel value="norms">
            <Norms />
          </Tabs.Panel>
          {costs && <Tabs.Panel value="trades">
            <Trades />
          </Tabs.Panel>}
          <Tabs.Panel value="factors">
            <Factors />
          </Tabs.Panel>
        </Tabs>
      </Card>
    </Stack>
  )
}
