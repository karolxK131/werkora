import { ActionIcon, Alert, Button, Card, Group, NumberInput, Select, SimpleGrid, Stack, Table, Text, TextInput } from '@mantine/core'
import { IconPlus, IconTrash } from '@tabler/icons-react'
import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { api, fmtNum, notifyError, notifyOk } from '../../api'
import type { Mut } from '../ProjectEditor'

const METHODS = [
  { value: 'podtynkowy', label: 'Podtynkowo' },
  { value: 'natynkowy', label: 'Natynkowo (na uchwytach)' },
  { value: 'rurki', label: 'W rurkach' },
  { value: 'peszle', label: 'W peszlach' },
  { value: 'koryta', label: 'W korytach kablowych' },
  { value: 'drabinki', label: 'Na drabinkach kablowych' },
  { value: 'konstrukcje', label: 'Na konstrukcjach wsporczych' },
]

// Podpowiedzi domyślne (przykładowe, można zmienić w formularzu)
const METHOD_HINTS: Record<string, { conduit?: string; tray?: string; fixing?: string; spacing?: number; labor: string; route?: string }> = {
  podtynkowy: { labor: 'R-BRUZDA' },
  natynkowy: { fixing: 'OSP-UCH', spacing: 0.4, labor: 'R-PRZ-NATYNK' },
  rurki: { conduit: 'OSP-RL20', fixing: 'OSP-UCH', spacing: 0.75, labor: 'R-PRZ-PESZEL', route: 'R-PESZEL' },
  peszle: { conduit: 'OSP-PES20', labor: 'R-PRZ-PESZEL', route: 'R-PESZEL' },
  koryta: { tray: 'OSP-KK100', labor: 'R-PRZ-KORYTO', route: 'R-KORYTO' },
  drabinki: { tray: 'OSP-DRAB', labor: 'R-PRZ-KORYTO', route: 'R-KORYTO' },
  konstrukcje: { fixing: 'OSP-KK-WSP', spacing: 1.5, labor: 'R-PRZ-KORYTO' },
}

function CableCalc({ p, mut, canEdit, mats, norms }: any) {
  const byCode = (list: any[], code?: string) => (code ? list.find((x) => x.code === code)?.id ?? null : null)
  const [f, setF] = useState<any>({
    method: 'podtynkowy',
    route_length: 20,
    runs: 1,
    points: 0,
    drop_per_point: 0,
    branches: 0,
    branch_length: 0,
    end_allowance: 0.3,
    reserve_pct: 5,
    conduit_reserve_pct: 5,
    fixing_spacing: 0.5,
    cable_material_id: null,
    conduit_material_id: null,
    tray_material_id: null,
    fixing_material_id: null,
    cable_labor_norm_id: byCode(norms, 'R-BRUZDA'),
    route_labor_norm_id: null,
    section_id: p.sections[0]?.id ?? null,
    name: '',
  })
  const [res, setRes] = useState<any>(null)
  const set = (k: string, v: any) => setF((x: any) => ({ ...x, [k]: v }))
  const cables = mats.filter((m: any) => m.code.startsWith('PRZ-') || (m.category || '').toLowerCase().includes('przew'))
  const matOpts = (list: any[]) => list.map((m: any) => ({ value: String(m.id), label: m.name }))
  const normOpts = norms.map((n: any) => ({ value: String(n.id), label: `${n.name} [${n.unit}]` }))

  function applyMethod(m: string) {
    const h = METHOD_HINTS[m] || { labor: 'R-BRUZDA' }
    setF((x: any) => ({
      ...x,
      method: m,
      conduit_material_id: byCode(mats, h.conduit),
      tray_material_id: byCode(mats, h.tray),
      fixing_material_id: byCode(mats, h.fixing),
      fixing_spacing: h.spacing ?? x.fixing_spacing,
      cable_labor_norm_id: byCode(norms, h.labor),
      route_labor_norm_id: byCode(norms, h.route),
    }))
  }

  async function run(add: boolean) {
    try {
      const body: any = { ...f, add_to_project: add }
      for (const k of ['route_length', 'drop_per_point', 'branch_length', 'end_allowance', 'reserve_pct', 'conduit_reserve_pct', 'fixing_spacing'])
        body[k] = String(f[k] ?? 0)
      for (const k of ['cable_material_id', 'conduit_material_id', 'tray_material_id', 'fixing_material_id', 'cable_labor_norm_id', 'route_labor_norm_id', 'section_id'])
        body[k] = f[k] ? Number(f[k]) : null
      if (!body.fixing_material_id) body.fixing_spacing = null
      const r = add ? await mut(`/projects/${p.id}/cable-calculator`, { body }) : await api(`/projects/${p.id}/cable-calculator`, { body })
      setRes(add ? r.cable_result : r.result)
      if (add) notifyOk('Dodano trasę do kosztorysu')
    } catch (e) {
      if (!add) notifyError(e)
    }
  }

  const num = (k: string, label: string, extra: any = {}) => (
    <NumberInput label={label} decimalSeparator="," min={0} value={f[k]} onChange={(v) => set(k, v)} {...extra} />
  )

  return (
    <Card withBorder>
      <Text fw={600}>Kalkulator przewodów i tras kablowych</Text>
      <Text size="xs" c="dimmed" mb="sm">
        Długość przewodu ≠ długość trasy: program dolicza odgałęzienia, podejścia do punktów, zapasy na podłączenie, liczbę przewodów i zapas materiałowy.
      </Text>
      <SimpleGrid cols={{ base: 1, sm: 2, md: 4 }}>
        <Select label="Sposób prowadzenia" data={METHODS} value={f.method} onChange={(v) => applyMethod(v || 'podtynkowy')} allowDeselect={false} />
        <Select label="Przewód" searchable data={matOpts(cables)} value={f.cable_material_id ? String(f.cable_material_id) : null} onChange={(v) => set('cable_material_id', v)} />
        {num('route_length', 'Długość trasy [m]')}
        {num('runs', 'Liczba przewodów na trasie', { description: 'np. 3 dla 3 żył H07V', allowDecimal: false, min: 1 })}
        {num('points', 'Liczba punktów', { allowDecimal: false })}
        {num('drop_per_point', 'Podejście do punktu [m]')}
        {num('branches', 'Liczba odgałęzień', { allowDecimal: false })}
        {num('branch_length', 'Śr. długość odgałęzienia [m]')}
        {num('end_allowance', 'Zapas na podłączenie (na koniec) [m]')}
        {num('reserve_pct', 'Zapas materiałowy przewodu [%]')}
        <Select label="Peszel / rurka" clearable searchable data={matOpts(mats)} value={f.conduit_material_id ? String(f.conduit_material_id) : null} onChange={(v) => set('conduit_material_id', v)} />
        <Select label="Koryto / drabinka" clearable searchable data={matOpts(mats)} value={f.tray_material_id ? String(f.tray_material_id) : null} onChange={(v) => set('tray_material_id', v)} />
        <Select label="Uchwyty / mocowania" clearable searchable data={matOpts(mats)} value={f.fixing_material_id ? String(f.fixing_material_id) : null} onChange={(v) => set('fixing_material_id', v)} />
        {num('fixing_spacing', 'Rozstaw mocowań [m]')}
        {num('conduit_reserve_pct', 'Zapas peszla/koryta [%]')}
        <Select label="Robocizna: układanie przewodu [m]" clearable searchable data={normOpts} value={f.cable_labor_norm_id ? String(f.cable_labor_norm_id) : null} onChange={(v) => set('cable_labor_norm_id', v)} />
        <Select label="Robocizna: wykonanie trasy [m]" clearable searchable data={normOpts} value={f.route_labor_norm_id ? String(f.route_labor_norm_id) : null} onChange={(v) => set('route_labor_norm_id', v)} />
      </SimpleGrid>
      <Group mt="md" align="flex-end">
        <Button variant="light" onClick={() => run(false)}>
          Oblicz
        </Button>
        {canEdit && (
          <>
            <Select
              label="Sekcja"
              w={240}
              data={p.sections.map((s: any) => ({ value: String(s.id), label: s.name }))}
              value={f.section_id ? String(f.section_id) : null}
              onChange={(v) => set('section_id', v)}
            />
            <TextInput label="Nazwa pozycji (opcjonalnie)" value={f.name} onChange={(e) => set('name', e.currentTarget.value)} />
            <Button disabled={!f.cable_material_id || !f.section_id} onClick={() => run(true)}>
              Dodaj do kosztorysu
            </Button>
          </>
        )}
      </Group>
      {res && (
        <Alert mt="md" title={`Przewód do zamówienia: ${fmtNum(res.cable_length)} m`}>
          <Stack gap={2}>
            {res.steps.map((s: string, i: number) => (
              <Text size="sm" key={i}>
                {s}
              </Text>
            ))}
            {Number(res.conduit_length) > 0 && <Text size="sm">Peszel/rurka: {fmtNum(res.conduit_length)} m</Text>}
            {Number(res.tray_length) > 0 && <Text size="sm">Koryto/drabinka: {fmtNum(res.tray_length)} m</Text>}
            {res.fixings > 0 && <Text size="sm">Mocowania: {res.fixings} szt.</Text>}
            <Text size="xs" c="dimmed">
              Koszt i czas montażu policzy kosztorys po dodaniu pozycji (te same reguły i stawki co w całym projekcie).
            </Text>
          </Stack>
        </Alert>
      )}
    </Card>
  )
}

function SwitchboardCalc({ p, mut, canEdit, mats, norms }: any) {
  const byCode = (list: any[], code: string) => list.find((x) => x.code === code)?.id ?? null
  const [f, setF] = useState<any>({
    name: 'Rozdzielnica',
    rows: 3,
    modules_per_row: 12,
    reserve_pct: 20,
    enclosure_material_id: byCode(mats, 'RZ-OB-312'),
    enclosure_labor_norm_id: byCode(norms, 'R-OBUDOWA'),
    device_labor_norm_id: byCode(norms, 'R-APARAT'),
    section_id: p.sections.find((s: any) => s.name.toLowerCase().includes('rozdziel'))?.id ?? p.sections[0]?.id,
  })
  const [devices, setDevices] = useState<any[]>([])
  const [acc, setAcc] = useState<any[]>([])
  const [res, setRes] = useState<any>(null)
  const set = (k: string, v: any) => setF((x: any) => ({ ...x, [k]: v }))
  const modular = mats.filter((m: any) => m.modules != null)
  const enclosures = mats.filter((m: any) => (m.category || '').toLowerCase().includes('obudow'))
  const others = mats.filter((m: any) => m.modules == null)

  async function run(add: boolean) {
    try {
      const body = {
        ...f,
        reserve_pct: String(f.reserve_pct),
        add_to_project: add,
        devices: devices.filter((d) => d.material_id).map((d) => ({ material_id: Number(d.material_id), quantity: Number(d.quantity) || 1 })),
        accessories: acc.filter((d) => d.material_id).map((d) => ({ material_id: Number(d.material_id), quantity: Number(d.quantity) || 1 })),
        section_id: f.section_id ? Number(f.section_id) : null,
        enclosure_material_id: f.enclosure_material_id ? Number(f.enclosure_material_id) : null,
        enclosure_labor_norm_id: f.enclosure_labor_norm_id ? Number(f.enclosure_labor_norm_id) : null,
        device_labor_norm_id: f.device_labor_norm_id ? Number(f.device_labor_norm_id) : null,
      }
      const r = add ? await mut(`/projects/${p.id}/switchboard-calculator`, { body }) : await api(`/projects/${p.id}/switchboard-calculator`, { body })
      setRes(add ? r.switchboard_result : r.result)
      if (add) notifyOk('Dodano rozdzielnicę do kosztorysu')
    } catch (e) {
      if (!add) notifyError(e)
    }
  }

  const list = (rows: any[], setRows: (r: any[]) => void, options: any[], label: string) => (
    <Stack gap={4}>
      <Text size="sm" fw={500}>
        {label}
      </Text>
      {rows.map((d, i) => (
        <Group key={i} gap="xs" wrap="nowrap">
          <Select
            searchable
            style={{ flex: 1 }}
            data={options.map((m: any) => ({ value: String(m.id), label: m.modules != null ? `${m.name} (${fmtNum(m.modules)} mod.)` : m.name }))}
            value={d.material_id ? String(d.material_id) : null}
            onChange={(v) => setRows(rows.map((x, j) => (j === i ? { ...x, material_id: v } : x)))}
          />
          <NumberInput w={90} min={1} allowDecimal={false} value={d.quantity} onChange={(v) => setRows(rows.map((x, j) => (j === i ? { ...x, quantity: v } : x)))} />
          <ActionIcon variant="subtle" color="red" onClick={() => setRows(rows.filter((_, j) => j !== i))} aria-label="Usuń">
            <IconTrash size={14} />
          </ActionIcon>
        </Group>
      ))}
      <Button size="xs" variant="subtle" leftSection={<IconPlus size={14} />} onClick={() => setRows([...rows, { material_id: null, quantity: 1 }])} w="fit-content">
        Dodaj
      </Button>
    </Stack>
  )

  return (
    <Card withBorder>
      <Text fw={600}>Kalkulator rozdzielnicy</Text>
      <Alert color="yellow" p="xs" my="sm">
        Kalkulacja ilościowo-kosztowa. Nie jest doborem zabezpieczeń ani projektem elektrycznym – dobór aparatury, przekrojów i parametrów wymaga weryfikacji zgodnie z normami i
        dokumentacją projektową.
      </Alert>
      <SimpleGrid cols={{ base: 1, sm: 2, md: 4 }}>
        <TextInput label="Nazwa" value={f.name} onChange={(e) => set('name', e.currentTarget.value)} />
        <Select label="Obudowa" searchable clearable data={enclosures.map((m: any) => ({ value: String(m.id), label: m.name }))} value={f.enclosure_material_id ? String(f.enclosure_material_id) : null} onChange={(v) => set('enclosure_material_id', v)} />
        <NumberInput label="Rzędy obudowy" min={1} allowDecimal={false} value={f.rows} onChange={(v) => set('rows', v)} />
        <NumberInput label="Moduły w rzędzie" min={1} allowDecimal={false} value={f.modules_per_row} onChange={(v) => set('modules_per_row', v)} />
        <NumberInput label="Rezerwa miejsca [%]" min={0} value={f.reserve_pct} onChange={(v) => set('reserve_pct', v)} />
        <Select label="Robocizna: obudowa" clearable searchable data={norms.map((n: any) => ({ value: String(n.id), label: n.name }))} value={f.enclosure_labor_norm_id ? String(f.enclosure_labor_norm_id) : null} onChange={(v) => set('enclosure_labor_norm_id', v)} />
        <Select label="Robocizna: aparat" clearable searchable data={norms.map((n: any) => ({ value: String(n.id), label: n.name }))} value={f.device_labor_norm_id ? String(f.device_labor_norm_id) : null} onChange={(v) => set('device_labor_norm_id', v)} />
      </SimpleGrid>
      <SimpleGrid cols={{ base: 1, md: 2 }} mt="md">
        {list(devices, setDevices, modular, 'Aparatura modułowa (szerokość w modułach z bazy materiałów)')}
        {list(acc, setAcc, others, 'Akcesoria: szyny, listwy, przewody, oznaczniki')}
      </SimpleGrid>
      <Group mt="md" align="flex-end">
        <Button variant="light" onClick={() => run(false)} disabled={!devices.some((d) => d.material_id)}>
          Oblicz
        </Button>
        {canEdit && (
          <>
            <Select label="Sekcja" w={240} data={p.sections.map((s: any) => ({ value: String(s.id), label: s.name }))} value={f.section_id ? String(f.section_id) : null} onChange={(v) => set('section_id', v)} />
            <Button disabled={!devices.some((d) => d.material_id) || !f.section_id} onClick={() => run(true)}>
              Dodaj do kosztorysu
            </Button>
          </>
        )}
      </Group>
      {res && (
        <Table mt="md" w="auto">
          <Table.Tbody>
            <Table.Tr>
              <Table.Td>Liczba aparatów</Table.Td>
              <Table.Td className="num">{res.devices_count}</Table.Td>
            </Table.Tr>
            <Table.Tr>
              <Table.Td>Zajęte moduły</Table.Td>
              <Table.Td className="num">{fmtNum(res.modules_used)}</Table.Td>
            </Table.Tr>
            <Table.Tr>
              <Table.Td>Wymagane z rezerwą</Table.Td>
              <Table.Td className="num">{fmtNum(res.modules_required)}</Table.Td>
            </Table.Tr>
            <Table.Tr>
              <Table.Td>Pojemność obudowy</Table.Td>
              <Table.Td className="num">{res.capacity_per_enclosure}</Table.Td>
            </Table.Tr>
            <Table.Tr>
              <Table.Td>Liczba obudów</Table.Td>
              <Table.Td className="num">{res.enclosures}</Table.Td>
            </Table.Tr>
            <Table.Tr>
              <Table.Td>Zajętość szyn DIN</Table.Td>
              <Table.Td className="num">{fmtNum(res.occupancy_pct)}%</Table.Td>
            </Table.Tr>
            {res.warnings.map((w: string, i: number) => (
              <Table.Tr key={i}>
                <Table.Td colSpan={2}>
                  <Text c="orange" size="sm">
                    {w}
                  </Text>
                </Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      )}
    </Card>
  )
}

export function CalculatorsTab({ p, mut, canEdit }: { p: any; mut: Mut; canEdit: boolean }) {
  const mats = useQuery({ queryKey: ['materials-all'], queryFn: () => api('/materials?limit=1000') })
  const norms = useQuery({ queryKey: ['labor-norms'], queryFn: () => api('/labor-norms') })
  if (!mats.data || !norms.data) return null
  return (
    <Stack>
      <CableCalc p={p} mut={mut} canEdit={canEdit} mats={mats.data.items} norms={norms.data} />
      <SwitchboardCalc p={p} mut={mut} canEdit={canEdit} mats={mats.data.items} norms={norms.data} />
    </Stack>
  )
}
