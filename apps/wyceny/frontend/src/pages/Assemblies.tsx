import { ActionIcon, Alert, Badge, Button, Card, Drawer, Group, NumberInput, Select, SimpleGrid, Stack, Switch, Table, Text, TextInput, Textarea, Title } from '@mantine/core'
import { IconCopy, IconPlus, IconSearch, IconTrash } from '@tabler/icons-react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { useCanEdit, useCanSeeCosts } from '../App'
import { api, fmtMoney, fmtNum, notifyError, notifyOk } from '../api'
import { marketOptions, useAppConfig, withCurrent } from '../appConfig'

const EMPTY = { code: '', name: '', category: '', unit: 'szt', description: '', tools: '', materials: [], labor: [], equipment: [] }

/** Historia składu zestawu (etap 5b, E5-04): każda zapisana wersja do wglądu, bez możliwości zmiany. */
function AssemblyHistory({ id, current }: { id: number; current?: number }) {
  const [sel, setSel] = useState<number | null>(null)
  const list = useQuery({ queryKey: ['assembly-versions', id, current], queryFn: () => api(`/assemblies/${id}/versions`) })
  const ver = useQuery({
    queryKey: ['assembly-version', id, sel],
    queryFn: () => api(`/assemblies/${id}/versions/${sel}`),
    enabled: sel !== null,
  })
  if (!list.data) return null
  const d = ver.data?.data
  return (
    <Card withBorder data-testid="assembly-history">
      <Text fw={600} mb="xs">
        Historia składu
      </Text>
      <Group gap={6} mb="xs">
        {list.data.map((v: any) => (
          <Button key={v.version} size="compact-xs" variant={sel === v.version ? 'filled' : 'light'} onClick={() => setSel(sel === v.version ? null : v.version)}>
            v{v.version}
            {v.current ? ' (bieżąca)' : ''}
          </Button>
        ))}
      </Group>
      {sel === null && (
        <Text size="xs" c="dimmed">
          Wybierz wersję, aby zobaczyć jej skład. Wersje sprzed aktualizacji 0.7.0 nie były zapisywane – historia zaczyna się od pierwszej zmiany po aktualizacji.
        </Text>
      )}
      {ver.isError && (
        <Text size="xs" c="red">
          {String((ver.error as Error)?.message || 'Nie udało się wczytać wersji')}
        </Text>
      )}
      {d && (
        <Stack gap={4}>
          <Text size="xs" c="dimmed">
            {d.code} – {d.name}
            {ver.data.created_at ? ` · zapisana ${new Date(ver.data.created_at).toLocaleString('pl-PL')}` : ''}
          </Text>
          <Table fz="xs" withRowBorders={false}>
            <Table.Tbody>
              {d.materials.map((m: any, i: number) => (
                <Table.Tr key={`m${i}`}>
                  <Table.Td>Materiał</Table.Td>
                  <Table.Td>{m.name}</Table.Td>
                  <Table.Td className="num">
                    {fmtNum(m.quantity, 3)} {m.unit}
                  </Table.Td>
                </Table.Tr>
              ))}
              {d.labor.map((l: any, i: number) => (
                <Table.Tr key={`l${i}`}>
                  <Table.Td>Robocizna</Table.Td>
                  <Table.Td>{l.name}</Table.Td>
                  <Table.Td className="num">
                    {fmtNum(l.quantity, 3)} {l.unit}
                  </Table.Td>
                </Table.Tr>
              ))}
              {d.equipment.map((e: any, i: number) => (
                <Table.Tr key={`e${i}`}>
                  <Table.Td>Sprzęt</Table.Td>
                  <Table.Td>{e.name}</Table.Td>
                  <Table.Td className="num">
                    {fmtNum(e.quantity, 3)} {e.unit} × {fmtMoney(e.unit_cost, e.currency)}
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Stack>
      )}
    </Card>
  )
}

function AssemblyDrawer({ id, opened, onClose }: { id: number | null; opened: boolean; onClose: () => void }) {
  const cfg = useAppConfig()
  const qc = useQueryClient()
  const canEdit = useCanEdit()
  const mats = useQuery({ queryKey: ['materials-all'], queryFn: () => api('/materials?limit=1000') })
  const norms = useQuery({ queryKey: ['labor-norms'], queryFn: () => api('/labor-norms') })
  const a = useQuery({ queryKey: ['assembly', id], queryFn: () => api(`/assemblies/${id}`), enabled: !!id && opened })
  const [market, setMarket] = useState('PL')
  const costs = useCanSeeCosts()
  const preview = useQuery({
    queryKey: ['assembly-preview', id, market, a.data?.version],
    queryFn: () => api(`/assemblies/${id}/preview?country=${market}&currency=${market === 'PL' ? 'PLN' : 'EUR'}`),
    enabled: !!id && opened && costs,
  })
  const usage = useQuery({ queryKey: ['assembly-usage', id], queryFn: () => api(`/assemblies/${id}/usage`), enabled: !!id && opened })
  const [f, setF] = useState<any>(EMPTY)
  useEffect(() => {
    if (!id) setF(EMPTY)
    else if (a.data) setF(a.data)
  }, [id, a.data, opened])
  const set = (k: string, v: any) => setF((x: any) => ({ ...x, [k]: v }))
  const setRow = (list: string, i: number, k: string, v: any) => setF((x: any) => ({ ...x, [list]: x[list].map((r: any, j: number) => (j === i ? { ...r, [k]: v } : r)) }))
  const delRow = (list: string, i: number) => setF((x: any) => ({ ...x, [list]: x[list].filter((_: any, j: number) => j !== i) }))
  const matOpts = (mats.data?.items || []).map((m: any) => ({ value: String(m.id), label: `${m.name} [${m.unit}]` }))
  const normOpts = (norms.data || []).map((n: any) => ({ value: String(n.id), label: `${n.name} [${n.unit}] – ${fmtNum(n.norm_hours, 3)} h` }))

  async function save() {
    try {
      const body = {
        code: f.code,
        name: f.name,
        category: f.category,
        unit: f.unit,
        description: f.description,
        tools: f.tools,
        materials: f.materials.filter((m: any) => m.material_id).map((m: any) => ({ material_id: Number(m.material_id), quantity: String(m.quantity), waste_pct: String(m.waste_pct || 0) })),
        labor: f.labor.filter((l: any) => l.labor_norm_id).map((l: any) => ({ labor_norm_id: Number(l.labor_norm_id), quantity: String(l.quantity) })),
        equipment: f.equipment.map((e: any) => ({ name: e.name, unit: e.unit, quantity: String(e.quantity), unit_cost: String(e.unit_cost || 0), currency: e.currency || 'PLN' })),
      }
      const r = id ? await api(`/assemblies/${id}`, { method: 'PUT', body }) : await api('/assemblies', { body })
      qc.setQueryData(['assembly', r.id], r)
      qc.invalidateQueries({ queryKey: ['assemblies'] })
      notifyOk(id ? `Zapisano zestaw (wersja ${r.version}). Istniejące wyceny nie zostały zmienione.` : 'Utworzono zestaw')
      if (!id) onClose()
    } catch (e) {
      notifyError(e)
    }
  }

  return (
    <Drawer opened={opened} onClose={onClose} position="right" size="xl" title={id ? `${f.code} – wersja ${f.version ?? ''}` : 'Nowy zestaw montażowy'}>
      <Stack>
        {f.is_demo && (
          <Alert color="orange" p="xs">
            Zestaw startowy: ilości (np. długości przewodu) i normy czasu są przykładowe – dostosuj je do swojej praktyki.
          </Alert>
        )}
        <SimpleGrid cols={{ base: 1, sm: 3 }}>
          <TextInput label="Kod" value={f.code} disabled={!canEdit} onChange={(e) => set('code', e.currentTarget.value)} />
          <TextInput label="Kategoria" value={f.category} disabled={!canEdit} onChange={(e) => set('category', e.currentTarget.value)} />
          <TextInput label="Jednostka" value={f.unit} disabled={!canEdit} onChange={(e) => set('unit', e.currentTarget.value)} />
        </SimpleGrid>
        <TextInput label="Nazwa" value={f.name} disabled={!canEdit} onChange={(e) => set('name', e.currentTarget.value)} />
        <Textarea label="Opis (trafia do pozycji kosztorysu)" autosize value={f.description} disabled={!canEdit} onChange={(e) => set('description', e.currentTarget.value)} />
        <TextInput label="Wymagane narzędzia / sprzęt" value={f.tools} disabled={!canEdit} onChange={(e) => set('tools', e.currentTarget.value)} />

        <Text fw={600}>Materiały</Text>
        {f.materials.map((m: any, i: number) => (
          <Group key={i} gap="xs" wrap="nowrap" align="flex-end">
            <Select searchable style={{ flex: 1 }} data={matOpts} value={m.material_id ? String(m.material_id) : null} disabled={!canEdit} onChange={(v) => setRow('materials', i, 'material_id', v)} limit={80} label={i === 0 ? 'Materiał' : undefined} />
            <NumberInput w={90} decimalSeparator="," label={i === 0 ? 'Ilość' : undefined} value={Number(m.quantity)} disabled={!canEdit} onChange={(v) => setRow('materials', i, 'quantity', v)} />
            <NumberInput w={90} decimalSeparator="," label={i === 0 ? 'Zużycie %' : undefined} value={Number(m.waste_pct || 0)} disabled={!canEdit} onChange={(v) => setRow('materials', i, 'waste_pct', v)} />
            {canEdit && (
              <ActionIcon variant="subtle" color="red" onClick={() => delRow('materials', i)} aria-label="Usuń" mb={4}>
                <IconTrash size={14} />
              </ActionIcon>
            )}
          </Group>
        ))}
        {canEdit && (
          <Button size="xs" variant="subtle" w="fit-content" leftSection={<IconPlus size={14} />} onClick={() => set('materials', [...f.materials, { material_id: null, quantity: 1, waste_pct: 0 }])}>
            Dodaj materiał
          </Button>
        )}

        <Text fw={600}>Robocizna</Text>
        {f.labor.map((l: any, i: number) => (
          <Group key={i} gap="xs" wrap="nowrap" align="flex-end">
            <Select searchable style={{ flex: 1 }} data={normOpts} value={l.labor_norm_id ? String(l.labor_norm_id) : null} disabled={!canEdit} onChange={(v) => setRow('labor', i, 'labor_norm_id', v)} label={i === 0 ? 'Czynność (norma)' : undefined} />
            <NumberInput w={90} decimalSeparator="," label={i === 0 ? 'Ilość' : undefined} value={Number(l.quantity)} disabled={!canEdit} onChange={(v) => setRow('labor', i, 'quantity', v)} />
            {canEdit && (
              <ActionIcon variant="subtle" color="red" onClick={() => delRow('labor', i)} aria-label="Usuń" mb={4}>
                <IconTrash size={14} />
              </ActionIcon>
            )}
          </Group>
        ))}
        {canEdit && (
          <Button size="xs" variant="subtle" w="fit-content" leftSection={<IconPlus size={14} />} onClick={() => set('labor', [...f.labor, { labor_norm_id: null, quantity: 1 }])}>
            Dodaj czynność
          </Button>
        )}

        <Text fw={600}>Sprzęt (koszt S)</Text>
        {f.equipment.map((e: any, i: number) => (
          <Group key={i} gap="xs" wrap="nowrap" align="flex-end">
            <TextInput style={{ flex: 1 }} label={i === 0 ? 'Nazwa' : undefined} value={e.name} disabled={!canEdit} onChange={(ev) => setRow('equipment', i, 'name', ev.currentTarget.value)} />
            <TextInput w={60} label={i === 0 ? 'J.m.' : undefined} value={e.unit} disabled={!canEdit} onChange={(ev) => setRow('equipment', i, 'unit', ev.currentTarget.value)} />
            <NumberInput w={80} decimalSeparator="," label={i === 0 ? 'Ilość' : undefined} value={Number(e.quantity)} disabled={!canEdit} onChange={(v) => setRow('equipment', i, 'quantity', v)} />
            <NumberInput w={90} decimalSeparator="," label={i === 0 ? 'Koszt jedn.' : undefined} value={Number(e.unit_cost)} disabled={!canEdit} onChange={(v) => setRow('equipment', i, 'unit_cost', v)} />
            <Select w={80} data={withCurrent(cfg.currencies, e.currency)} label={i === 0 ? 'Waluta' : undefined} value={e.currency} disabled={!canEdit} onChange={(v) => setRow('equipment', i, 'currency', v)} />
            {canEdit && (
              <ActionIcon variant="subtle" color="red" onClick={() => delRow('equipment', i)} aria-label="Usuń" mb={4}>
                <IconTrash size={14} />
              </ActionIcon>
            )}
          </Group>
        ))}
        {canEdit && (
          <Button size="xs" variant="subtle" w="fit-content" leftSection={<IconPlus size={14} />} onClick={() => set('equipment', [...f.equipment, { name: '', unit: 'mg', quantity: 1, unit_cost: 0, currency: 'PLN' }])}>
            Dodaj sprzęt
          </Button>
        )}

        {canEdit && (
          <Group justify="flex-end">
            {id && (
              <Button
                variant="default"
                leftSection={<IconCopy size={14} />}
                onClick={async () => {
                  const r = await api(`/assemblies/${id}/duplicate`, { method: 'POST' })
                  qc.invalidateQueries({ queryKey: ['assemblies'] })
                  notifyOk(`Utworzono kopię ${r.code}`)
                }}
              >
                Duplikuj
              </Button>
            )}
            <Button onClick={save}>Zapisz zestaw</Button>
          </Group>
        )}

        {id && preview.data && (
          <Card withBorder>
            <Group justify="space-between" mb="xs">
              <Text fw={600}>Kalkulacja zestawu (1 {f.unit})</Text>
              <Select
                w={130}
                size="xs"
                data={marketOptions(cfg, market)}
                value={market}
                onChange={(v) => setMarket(v || 'PL')}
                allowDeselect={false}
              />
            </Group>
            <SimpleGrid cols={{ base: 2, sm: 4 }}>
              <div>
                <Text size="xs" c="dimmed">Koszt materiałów</Text>
                <Text fw={600}>{fmtMoney(preview.data.costs.M, preview.data.currency)}</Text>
              </div>
              <div>
                <Text size="xs" c="dimmed">Koszt robocizny</Text>
                <Text fw={600}>{fmtMoney(preview.data.costs.R, preview.data.currency)}</Text>
              </div>
              <div>
                <Text size="xs" c="dimmed">Czas pracy</Text>
                <Text fw={600}>{fmtNum(preview.data.labor_hours, 3)} h</Text>
              </div>
              <div>
                <Text size="xs" c="dimmed">Cena sprzedaży netto</Text>
                <Text fw={700} c="var(--mantine-primary-color-filled)">
                  {fmtMoney(preview.data.unit_price, preview.data.currency)}
                </Text>
              </div>
            </SimpleGrid>
            <Text size="xs" c="dimmed" mt="xs">
              Wg aktualnych cen z bazy i domyślnych narzutów firmy ({preview.data.surcharges_used.map((s: any) => `${s.code} ${fmtNum(s.pct)}%`).join(', ')}). W projekcie zestaw jest kopiowany z cenami z chwili dodania.
            </Text>
            {preview.data.warnings.map((w: string, i: number) => (
              <Text key={i} size="xs" c="orange">
                {w}
              </Text>
            ))}
          </Card>
        )}
        {id && usage.data && usage.data.length > 0 && (
          <Text size="sm" c="dimmed">
            Używany w {usage.data.length} projektach: {usage.data.map((u: any) => u.number).join(', ')} (każdy ma własną kopię).
          </Text>
        )}
        {id && costs && <AssemblyHistory id={id} current={a.data?.version} />}
        {id && canEdit && (
          <Button
            variant="subtle"
            color="orange"
            w="fit-content"
            onClick={async () => {
              await api(`/assemblies/${id}/archive?archived=${!f.archived}`, { method: 'POST' })
              qc.invalidateQueries({ queryKey: ['assemblies'] })
              onClose()
            }}
          >
            {f.archived ? 'Przywróć z archiwum' : 'Archiwizuj zestaw'}
          </Button>
        )}
      </Stack>
    </Drawer>
  )
}

export default function Assemblies() {
  const canEdit = useCanEdit()
  const [q, setQ] = useState('')
  const [archived, setArchived] = useState(false)
  const [sel, setSel] = useState<number | null>(null)
  const [opened, setOpened] = useState(false)
  const { data = [] } = useQuery({ queryKey: ['assemblies', q, archived], queryFn: () => api(`/assemblies?q=${encodeURIComponent(q)}&archived=${archived}`) })
  const groups: Record<string, any[]> = {}
  data.forEach((a: any) => (groups[a.category || 'Inne'] ||= []).push(a))

  return (
    <Stack>
      <Group justify="space-between">
        <Title order={2}>Zestawy montażowe</Title>
        {canEdit && (
          <Button
            leftSection={<IconPlus size={16} />}
            onClick={() => {
              setSel(null)
              setOpened(true)
            }}
          >
            Nowy zestaw
          </Button>
        )}
      </Group>
      <Text size="sm" c="dimmed">
        Zestaw = materiały z ilościami i zużyciem + czynności z normami czasu + sprzęt. Zmiana zestawu tworzy nową wersję i nie zmienia zapisanych wycen.
      </Text>
      <Card withBorder>
        <Group mb="sm">
          <TextInput placeholder="Szukaj zestawu" leftSection={<IconSearch size={16} />} value={q} onChange={(e) => setQ(e.currentTarget.value)} style={{ flex: 1 }} />
          <Switch label="Archiwum" checked={archived} onChange={(e) => setArchived(e.currentTarget.checked)} />
        </Group>
        <div className="table-scroll">
          <Table highlightOnHover>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Kod</Table.Th>
                <Table.Th>Nazwa</Table.Th>
                <Table.Th>J.m.</Table.Th>
                <Table.Th className="hide-mobile">Skład</Table.Th>
                <Table.Th>Wersja</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {Object.entries(groups).map(([g, list]) => [
                <Table.Tr key={g}>
                  <Table.Td colSpan={5}>
                    <Text fw={700} size="sm">
                      {g}
                    </Text>
                  </Table.Td>
                </Table.Tr>,
                ...list.map((a: any) => (
                  <Table.Tr
                    key={a.id}
                    className="clickable"
                    onClick={() => {
                      setSel(a.id)
                      setOpened(true)
                    }}
                  >
                    <Table.Td>{a.code}</Table.Td>
                    <Table.Td>
                      {a.name}{' '}
                      {a.is_demo && (
                        <Badge size="xs" color="orange" variant="light" className="demo-badge">
                          startowy
                        </Badge>
                      )}
                    </Table.Td>
                    <Table.Td>{a.unit}</Table.Td>
                    <Table.Td className="hide-mobile">
                      <Text size="xs" c="dimmed">
                        {a.materials.length} mat. · {a.labor.length} czynn. · {fmtNum(a.labor.reduce((s: number, l: any) => s + Number(l.quantity) * Number(l.norm_hours), 0), 3)} h
                      </Text>
                    </Table.Td>
                    <Table.Td>v{a.version}</Table.Td>
                  </Table.Tr>
                )),
              ])}
            </Table.Tbody>
          </Table>
        </div>
      </Card>
      <AssemblyDrawer id={sel} opened={opened} onClose={() => setOpened(false)} />
    </Stack>
  )
}
