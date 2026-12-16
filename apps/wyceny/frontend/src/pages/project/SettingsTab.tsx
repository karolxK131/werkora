import {
  ActionIcon,
  Alert,
  Button,
  Card,
  Group,
  Menu,
  MultiSelect,
  NumberInput,
  Select,
  SimpleGrid,
  Stack,
  Switch,
  Table,
  Text,
  TextInput,
} from '@mantine/core'
import { IconPlus, IconTrash } from '@tabler/icons-react'
import { useQuery } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { METHODS, api, notifyOk } from '../../api'
import type { Mut } from '../ProjectEditor'
import { markDirty } from './dirty'

const DIRECT = ['M', 'R', 'S', 'T', 'D']

export function SurchargeEditor({ value, onSave, canEdit }: { value: any[]; onSave: (v: any[]) => Promise<any>; canEdit: boolean }) {
  const [rows, setRows] = useState<any[]>(value)
  useEffect(() => setRows(value), [value])
  const presets = useQuery({ queryKey: ['presets'], queryFn: () => api('/surcharge-presets') })
  const set = (i: number, k: string, v: any) => setRows(rows.map((r, j) => (j === i ? { ...r, [k]: v } : r)))
  const dirty = JSON.stringify(rows) !== JSON.stringify(value)
  useEffect(() => {
    markDirty('surcharges', dirty) // ostrzeżenie przy zmianie zakładki z niezapisanymi narzutami
    return () => markDirty('surcharges', false)
  }, [dirty])

  return (
    <Stack gap="xs">
      <div className="table-scroll">
        <Table>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>Kod</Table.Th>
              <Table.Th>Nazwa</Table.Th>
              <Table.Th>%</Table.Th>
              <Table.Th>Podstawa naliczania</Table.Th>
              <Table.Th>Rodzaj</Table.Th>
              <Table.Th>Aktywny</Table.Th>
              <Table.Th />
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {rows.map((r, i) => (
              <Table.Tr key={i}>
                <Table.Td>
                  <TextInput size="xs" w={70} value={r.code} disabled={!canEdit} onChange={(e) => set(i, 'code', e.currentTarget.value.toUpperCase())} />
                </Table.Td>
                <Table.Td>
                  <TextInput size="xs" miw={180} value={r.name} disabled={!canEdit} onChange={(e) => set(i, 'name', e.currentTarget.value)} />
                </Table.Td>
                <Table.Td>
                  <NumberInput size="xs" w={80} decimalSeparator="," value={Number(r.pct)} disabled={!canEdit} onChange={(v) => set(i, 'pct', String(v))} />
                </Table.Td>
                <Table.Td>
                  <MultiSelect
                    size="xs"
                    miw={200}
                    data={[...DIRECT, ...rows.slice(0, i).map((x) => x.code)].filter(Boolean)}
                    value={r.base}
                    disabled={!canEdit}
                    onChange={(v) => set(i, 'base', v)}
                  />
                </Table.Td>
                <Table.Td>
                  <Select
                    size="xs"
                    w={130}
                    data={[
                      { value: 'profit', label: 'zysk / marża' },
                      { value: 'cost', label: 'koszt' },
                    ]}
                    value={r.kind}
                    disabled={!canEdit}
                    allowDeselect={false}
                    onChange={(v) => set(i, 'kind', v)}
                  />
                </Table.Td>
                <Table.Td>
                  <Switch checked={r.enabled !== false} disabled={!canEdit} onChange={(e) => set(i, 'enabled', e.currentTarget.checked)} />
                </Table.Td>
                <Table.Td>
                  {canEdit && (
                    <ActionIcon variant="subtle" color="red" onClick={() => setRows(rows.filter((_, j) => j !== i))} aria-label="Usuń narzut">
                      <IconTrash size={14} />
                    </ActionIcon>
                  )}
                </Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      </div>
      <Text size="xs" c="dimmed">
        Podstawa: M materiały, R robocizna, S sprzęt, T transport, D koszty dodatkowe lub kod wcześniejszego narzutu. Narzuty liczone są po kolei, każdy tylko raz od wybranej
        podstawy, więc nie ma podwójnego naliczania. „Koszt” (np. koszty pośrednie, rezerwa) obniża marżę, „zysk / marża” ją tworzy. Ujemny procent = rabat.
      </Text>
      {canEdit && (
        <Group gap="xs">
          <Button
            size="xs"
            variant="light"
            leftSection={<IconPlus size={14} />}
            onClick={() => setRows([...rows, { code: `N${rows.length + 1}`, name: 'Nowy narzut', pct: '0', base: ['M', 'R'], kind: 'profit', enabled: true }])}
          >
            Dodaj narzut
          </Button>
          <Menu>
            <Menu.Target>
              <Button size="xs" variant="default">
                Wczytaj układ…
              </Button>
            </Menu.Target>
            <Menu.Dropdown>
              {Object.entries(presets.data || {}).map(([k, v]: any) => (
                <Menu.Item key={k} onClick={() => setRows(v.surcharges.map((s: any) => ({ ...s, enabled: true })))}>
                  <Text size="sm">{v.name}</Text>
                  <Text size="xs" c="dimmed">
                    {v.description}
                  </Text>
                </Menu.Item>
              ))}
            </Menu.Dropdown>
          </Menu>
          <Button size="xs" disabled={!dirty} onClick={() => onSave(rows).then(() => notifyOk('Zapisano narzuty'))}>
            Zapisz narzuty
          </Button>
          {dirty && (
            <Button size="xs" variant="subtle" onClick={() => setRows(value)}>
              Cofnij
            </Button>
          )}
        </Group>
      )}
    </Stack>
  )
}

export function SettingsTab({ p, mut, canEdit }: { p: any; mut: Mut; canEdit: boolean }) {
  const markets = useQuery({ queryKey: ['markets'], queryFn: () => api('/markets') })
  const suppliers = useQuery({ queryKey: ['suppliers'], queryFn: () => api('/suppliers') })
  const market = markets.data?.find((m: any) => m.code === p.country)
  const patch = (body: any) => mut(`/projects/${p.id}`, { method: 'PATCH', body })
  const [changes, setChanges] = useState<any[] | null>(null)

  return (
    <Stack>
      <Card withBorder>
        <Text fw={600} mb="sm">
          Metoda kalkulacji i VAT
        </Text>
        <SimpleGrid cols={{ base: 1, sm: 3 }}>
          <Select
            label="Metoda kalkulacji"
            data={Object.entries(METHODS).map(([value, label]) => ({ value, label }))}
            value={p.method}
            disabled={!canEdit}
            allowDeselect={false}
            onChange={(v) => patch({ method: v })}
          />
          {p.method === 'lump_sum' && (
            <NumberInput
              label={`Kwota ryczałtu netto [${p.currency}]`}
              decimalSeparator=","
              thousandSeparator=" "
              value={p.lump_sum_net ? Number(p.lump_sum_net) : ''}
              disabled={!canEdit}
              onBlur={(e) => patch({ lump_sum_net: e.currentTarget.value.replace(/\s/g, '').replace(',', '.') || null })}
            />
          )}
          <Select
            label="Stawka VAT"
            data={(market?.vat_rates || ['23', '8', '0']).map((r: string) => ({ value: String(Number(r)), label: `${r}%` }))}
            value={String(Number(p.vat_rate))}
            disabled={!canEdit}
            allowDeselect={false}
            onChange={(v) => patch({ vat_rate: v })}
          />
        </SimpleGrid>
        <Text size="xs" c="dimmed" mt="xs">
          Szczegółowa: koszty + narzuty. Uproszczona: pozycje ręczne z kosztem jednostkowym (ta sama matematyka). Ryczałt: podajesz cenę końcową, program pokazuje koszt i marżę.
          Według cen jednostkowych: każda pozycja ma ręczną cenę jednostkową. Indywidualna: łączysz pozycje liczone i z ceną ręczną.
        </Text>
      </Card>

      <Card withBorder>
        <Text fw={600} mb="sm">
          Narzuty i marża
        </Text>
        <SurchargeEditor value={p.surcharges} canEdit={canEdit} onSave={(rows) => patch({ surcharges: rows })} />
      </Card>

      <Card withBorder>
        <Text fw={600} mb="sm">
          Robocizna: trudność, warunki, zespół
        </Text>
        <SimpleGrid cols={{ base: 1, sm: 2, md: 3 }}>
          <Select
            label="Domyślny poziom trudności"
            data={Object.entries(p.level_factors).map(([k, v]) => ({ value: k, label: `${k} (×${v})` }))}
            value={p.default_level}
            disabled={!canEdit}
            allowDeselect={false}
            onChange={(v) => patch({ default_level: v })}
          />
          <MultiSelect
            label="Warunki dla całego projektu"
            data={Object.entries(p.condition_factors).map(([k, v]) => ({ value: k, label: `${k} (×${v})` }))}
            value={p.conditions}
            disabled={!canEdit}
            onChange={(v) => patch({ conditions: v })}
          />
          <NumberInput label="Liczba pracowników w zespole" min={1} value={p.crew_size} disabled={!canEdit} onBlur={(e) => patch({ crew_size: Number(e.currentTarget.value) || 1 })} />
          <NumberInput label="Godzin pracy dziennie" min={1} max={24} decimalSeparator="," value={Number(p.hours_per_day)} disabled={!canEdit} onBlur={(e) => patch({ hours_per_day: e.currentTarget.value.replace(',', '.') })} />
          <NumberInput
            label="Wydajność zespołu (1 = norma)"
            description="0,85 = zespół potrzebuje 1/0,85 czasu normy"
            min={0.1}
            max={5}
            step={0.05}
            decimalScale={2}
            decimalSeparator=","
            value={Number(p.productivity)}
            disabled={!canEdit}
            onBlur={(e) => patch({ productivity: e.currentTarget.value.replace(',', '.') })}
          />
          <NumberInput
            label="Termin na wykonanie [dni robocze]"
            description="program policzy potrzebną liczbę pracowników"
            min={0}
            value={p.deadline_days ? Number(p.deadline_days) : ''}
            disabled={!canEdit}
            onBlur={(e) => patch({ deadline_days: e.currentTarget.value.replace(',', '.') || null })}
          />
        </SimpleGrid>
        <Text size="xs" c="dimmed" mt="xs">
          Współczynniki są kopią z chwili utworzenia projektu – zmiana w bibliotece nie zmienia tej wyceny. Poziom i warunki można nadpisać w sekcji lub pozycji.
        </Text>
        <SimpleGrid cols={{ base: 2, sm: 4 }} mt="sm">
          {Object.entries({ ...p.level_factors, ...p.condition_factors }).map(([k, v]: any) => (
            <NumberInput
              key={k}
              size="xs"
              label={k}
              decimalSeparator=","
              step={0.05}
              value={Number(v)}
              disabled={!canEdit}
              onBlur={(e) => {
                const val = e.currentTarget.value.replace(',', '.')
                if (k in p.level_factors) patch({ level_factors: { ...p.level_factors, [k]: val } })
                else patch({ condition_factors: { ...p.condition_factors, [k]: val } })
              }}
            />
          ))}
        </SimpleGrid>
      </Card>

      <Card withBorder>
        <Text fw={600} mb="sm">
          Ceny materiałów
        </Text>
        <Group align="flex-end">
          <Select
            label="Preferowany dostawca"
            description="używany przy dodawaniu pozycji; inaczej najniższa cena"
            clearable
            w={320}
            data={(suppliers.data || []).filter((s: any) => s.currency === p.currency).map((s: any) => ({ value: String(s.id), label: s.name }))}
            value={p.preferred_supplier_id ? String(p.preferred_supplier_id) : null}
            disabled={!canEdit}
            onChange={(v) => patch({ preferred_supplier_id: v ? Number(v) : null })}
          />
          {canEdit && (
            <Button
              variant="light"
              onClick={async () => {
                if (!window.confirm('Zaktualizować ceny materiałów i stawki w tym projekcie do aktualnych z bazy? Obecny stan zostanie zapisany jako wersja.')) return
                const r = await mut(`/projects/${p.id}/refresh-prices`, { body: {} })
                setChanges(r.price_changes)
              }}
            >
              Aktualizuj ceny z bazy
            </Button>
          )}
        </Group>
        <Text size="xs" c="dimmed" mt="xs">
          Ceny w projekcie są kopią z chwili dodania pozycji. Zmiany w cenniku nie wpływają na zapisane wyceny, dopóki świadomie nie użyjesz aktualizacji.
        </Text>
        {changes && (
          <Alert mt="sm" title={`Zmienione ceny: ${changes.length}`} withCloseButton onClose={() => setChanges(null)}>
            {changes.slice(0, 50).map((c, i) => (
              <Text size="xs" key={i}>
                {c.item} / {c.component}: {c.old} → {c.new} ({c.supplier})
              </Text>
            ))}
          </Alert>
        )}
      </Card>
    </Stack>
  )
}
