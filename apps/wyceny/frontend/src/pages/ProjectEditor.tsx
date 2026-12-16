import {
  ActionIcon,
  Alert,
  Badge,
  Button,
  Card,
  Divider,
  Grid,
  Group,
  Loader,
  Menu,
  Modal,
  MultiSelect,
  Select,
  Stack,
  Table,
  Tabs,
  Text,
  TextInput,
  Title,
  Tooltip,
} from '@mantine/core'
import {
  IconArrowLeft,
  IconChevronDown,
  IconChevronRight,
  IconCopy,
  IconDeviceFloppy,
  IconFileSpreadsheet,
  IconFileTypePdf,
  IconPlus,
  IconTrash,
} from '@tabler/icons-react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { type CSSProperties, Fragment, useCallback, useMemo, useRef, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { useCanEdit, useCanSeeCosts, useMe } from '../App'
import { COST_LABELS, METHODS, STATUS, ApiError, api, download, fmtMoney, fmtNum, fmtPerM2, notifyError, notifyOk } from '../api'
import { EditableText } from '../components/Editable'
import { CalculatorsTab } from './project/CalculatorsTab'
import { EmployeeProjectView } from './project/EmployeeView'
import { LOCKED_STATUSES, LockBanner } from './project/LockBanner'
import { confirmDiscard } from './project/dirty'
import { DataTab, HistoryTab, OfferTab } from './project/OfferTab'
import { ExecutionTab } from './project/ExecutionTab'
import { SettingsTab } from './project/SettingsTab'
import { VariantsTab, VersionsTab } from './project/VersionsTab'

/** Wysokość elementu razem z odstępami i obramowaniem (ref zwrotny – element może pojawić się później). */
function useBorderBoxHeight(): [number, (el: HTMLElement | null) => void] {
  const [h, setH] = useState(0)
  const ro = useRef<ResizeObserver | null>(null)
  const ref = useCallback((el: HTMLElement | null) => {
    ro.current?.disconnect()
    if (!el || typeof ResizeObserver === 'undefined') return
    ro.current = new ResizeObserver(() => setH(el.offsetHeight))
    ro.current.observe(el)
    setH(el.offsetHeight)
  }, [])
  return [h, ref]
}

export type Mut = (path: string, opts?: { method?: string; body?: any }) => Promise<any>

/** Odpowiedź częściowa (X-Partial): tylko zmienione sekcje i ich wyniki – dołączamy je do projektu z pamięci podręcznej. */
export function mergePartial(old: any, r: any): any {
  if (!r?.partial) return r
  if (!old || String(old.id) !== String(r.id)) return null // brak bazy do scalenia – trzeba pobrać projekt
  const secs = new Map<number, any>(r.sections.map((s: any) => [s.id, s]))
  const res = new Map<string, any>(r.calculation.sections.map((s: any) => [String(s.id), s]))
  const { partial: _p, ...rest } = r
  return {
    ...old,
    ...rest,
    sections: old.sections.map((s: any) => secs.get(s.id) ?? s),
    calculation: { ...r.calculation, sections: old.calculation.sections.map((s: any) => res.get(String(s.id)) ?? s) },
  }
}

export function useProjectMutation(id: string): Mut {
  const qc = useQueryClient()
  return async (path, opts = {}) => {
    try {
      const r = await api(path, { method: opts.method || 'POST', body: opts.body ?? {} })
      if (r && r.calculation) {
        const merged = mergePartial(qc.getQueryData(['project', id]), r)
        if (merged) qc.setQueryData(['project', id], merged)
        else qc.invalidateQueries({ queryKey: ['project', id] })
      }
      qc.invalidateQueries({ queryKey: ['projects'] })
      qc.invalidateQueries({ queryKey: ['dashboard'] })
      return r
    } catch (e) {
      notifyError(e)
      // Projekt zmieniony w innej karcie / przez inną osobę: pokazujemy aktualny stan, użytkownik ponawia zmianę
      if (e instanceof ApiError && e.conflict) await qc.invalidateQueries({ queryKey: ['project', id] })
      throw e
    }
  }
}

function Summary({ p }: { p: any }) {
  const c = p.calculation
  const cur = p.currency
  const row = (label: string, v: string, bold = false, color?: string) => (
    <Group justify="space-between" gap="xs" wrap="nowrap">
      <Text size="sm" fw={bold ? 700 : 400} c={color}>
        {label}
      </Text>
      <Text size="sm" fw={bold ? 700 : 500} className="num" c={color}>
        {v}
      </Text>
    </Group>
  )
  return (
    <Card withBorder className="sticky-summary">
      <Text fw={700} mb="xs">
        Podsumowanie
      </Text>
      <Stack gap={4}>
        {Object.entries(COST_LABELS).map(([k, l]) => (Number(c.costs[k]) ? <Fragment key={k}>{row(l, fmtMoney(c.costs[k]))}</Fragment> : null))}
        {row('Koszty bezpośrednie', fmtMoney(c.direct_cost), true)}
        <Divider my={4} />
        {c.surcharges.map((s: any) => (
          <Fragment key={s.code}>{row(`${s.name} ${fmtNum(s.pct)}% (${s.base.join('+')})`, fmtMoney(s.amount), false, s.kind === 'cost' ? undefined : 'teal')}</Fragment>
        ))}
        {Number(c.fixed_adjustment) !== 0 && row('Pozycje z ręczną ceną (cena − koszt)', fmtMoney(c.fixed_adjustment))}
        {Number(c.rounding_diff) !== 0 && row('Zaokrąglenia cen jedn.', fmtMoney(c.rounding_diff))}
        {Number(c.lump_sum_adjustment) !== 0 && row('Korekta do ryczałtu', fmtMoney(c.lump_sum_adjustment))}
        <Divider my={4} />
        <Stack gap={4} className="summary-total" pt="xs" mt={4}>
          {row('Cena netto', fmtMoney(c.net, cur), true)}
          {row(`VAT ${fmtNum(c.vat_rate)}%`, fmtMoney(c.vat, cur))}
          <Group justify="space-between" gap="xs" wrap="nowrap">
            <Text fw={700}>Cena brutto</Text>
            <Text fw={700} size="lg" className="num" c="var(--mantine-primary-color-filled)" data-testid="summary-gross">
              {fmtMoney(c.gross, cur)}
            </Text>
          </Group>
        </Stack>
        <Divider my={4} />
        {row('Koszt całkowity', fmtMoney(c.cost_total))}
        {row(`Marża (${fmtNum(c.margin_pct)}% ceny)`, fmtMoney(c.margin), true, Number(c.margin) < 0 ? 'red' : 'teal')}
        {row('Roboczogodziny', `${fmtNum(c.labor_hours, 1)} h`)}
        {row(`Czas realizacji (${p.crew_size} os.)`, `${fmtNum(c.duration_days, 1)} dni`)}
        {c.workers_for_deadline != null && row('Pracowników na termin', String(c.workers_for_deadline))}
        {row('Netto / m²', fmtPerM2(c.net, p.area_m2))}
      </Stack>
      {c.warnings.length > 0 && (
        <Alert color="yellow" mt="sm" p="xs" title={`Ostrzeżenia (${c.warnings.length})`}>
          <Stack gap={2} mah={160} style={{ overflow: 'auto' }}>
            {c.warnings.slice(0, 30).map((w: string, i: number) => (
              <Text key={i} size="xs">
                {w}
              </Text>
            ))}
          </Stack>
        </Alert>
      )}
    </Card>
  )
}

/** Netto / VAT / brutto przyklejone do dołu ekranu, gdy panel podsumowania jest pod tabelą. */
function TotalsBar({ p }: { p: any }) {
  const c = p.calculation
  const cell = (label: string, v: string, strong = false) => (
    <div>
      <Text size="xs" c="dimmed">
        {label}
      </Text>
      <Text size={strong ? 'md' : 'sm'} fw={strong ? 700 : 500} className="num" c={strong ? 'var(--mantine-primary-color-filled)' : undefined}>
        {v}
      </Text>
    </div>
  )
  return (
    <Group className="totals-bar" hiddenFrom="lg" justify="space-between" gap="md" wrap="nowrap">
      {cell('Netto', fmtMoney(c.net, p.currency))}
      {cell(`VAT ${fmtNum(c.vat_rate)}%`, fmtMoney(c.vat, p.currency))}
      {cell('Brutto', fmtMoney(c.gross, p.currency), true)}
    </Group>
  )
}

const KIND_LABEL: Record<string, string> = { material: 'Materiał', labor: 'Robocizna', equipment: 'Sprzęt', other: 'Inne' }

function useCatalog() {
  const asm = useQuery({ queryKey: ['assemblies'], queryFn: () => api('/assemblies') })
  // cały katalog (partiami po 1000) – lista wyboru nie może po cichu kończyć się na pierwszym tysiącu
  const mats = useQuery({
    queryKey: ['materials-all'],
    queryFn: async () => {
      const first = await api('/materials?limit=1000&offset=0')
      let items = first.items
      while (items.length < first.total) {
        const next = await api(`/materials?limit=1000&offset=${items.length}`)
        if (!next.items.length) break
        items = items.concat(next.items)
      }
      return { total: first.total, items }
    },
  })
  const norms = useQuery({ queryKey: ['labor-norms'], queryFn: () => api('/labor-norms') })
  return useMemo(() => {
    const options = [
      { group: 'Zestawy montażowe', items: (asm.data || []).map((a: any) => ({ value: `assembly:${a.id}`, label: `${a.name} [${a.unit}]` })) },
      { group: 'Materiały', items: (mats.data?.items || []).map((m: any) => ({ value: `material:${m.id}`, label: `${m.name} [${m.unit}]` })) },
      { group: 'Robocizna / usługi', items: (norms.data || []).map((n: any) => ({ value: `labor:${n.id}`, label: `${n.name} [${n.unit}]` })) },
    ]
    return { options, materials: mats.data?.items || [], norms: norms.data || [] }
  }, [asm.data, mats.data, norms.data])
}

function QuickAdd({ p, mut, catalog }: { p: any; mut: Mut; catalog: ReturnType<typeof useCatalog> }) {
  const [section, setSection] = useState<string | null>(p.sections[0] ? String(p.sections[0].id) : null)
  const [src, setSrc] = useState<string | null>(null)
  const [qty, setQty] = useState('1')
  const [manual, setManual] = useState({ name: '', unit: 'szt', unit_cost: '', labor_hours: '' })
  const [mode, setMode] = useState<'catalog' | 'manual'>('catalog')

  const [busy, setBusy] = useState(false)

  async function add() {
    if (!section || busy) return
    const q = qty.trim()
    if (!q) {
      notifyError(new Error('Podaj ilość (np. 12 lub 2*3,5+4)'))
      return
    }
    const isFormula = /[+\-*/()]/.test(q.replace(/^-/, ''))
    const qbody = isFormula ? { quantity_formula: q } : { quantity: q.replace(/\s/g, '').replace(',', '.') }
    setBusy(true)
    try {
      if (mode === 'catalog') {
        if (!src) return
        const [type, id] = src.split(':')
        await mut(`/projects/${p.id}/items`, { body: { section_id: Number(section), source_type: type, source_id: Number(id), ...qbody } })
        setSrc(null)
      } else {
        await mut(`/projects/${p.id}/items`, {
          body: {
            section_id: Number(section),
            source_type: 'manual',
            name: manual.name,
            unit: manual.unit,
            unit_cost: manual.unit_cost ? manual.unit_cost.replace(/\s/g, '').replace(',', '.') : null,
            labor_hours: manual.labor_hours ? manual.labor_hours.replace(/\s/g, '').replace(',', '.') : null,
            ...qbody,
          },
        })
        setManual({ name: '', unit: 'szt', unit_cost: '', labor_hours: '' })
      }
      setQty('1')
    } catch {
      /* komunikat błędu pokazał już mut */
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card withBorder p="sm">
      <Group align="flex-end" gap="xs" wrap="wrap">
        <Select
          label="Sekcja"
          w={200}
          data={p.sections.map((s: any) => ({ value: String(s.id), label: s.name }))}
          value={section}
          onChange={setSection}
          allowDeselect={false}
        />
        <Select
          label="Tryb"
          w={130}
          data={[
            { value: 'catalog', label: 'Z bazy' },
            { value: 'manual', label: 'Ręcznie' },
          ]}
          value={mode}
          onChange={(v) => setMode((v as any) || 'catalog')}
          allowDeselect={false}
        />
        {mode === 'catalog' ? (
          <Select
            label="Zestaw, materiał lub usługa"
            placeholder="Zacznij pisać, np. gniazdo"
            searchable
            data={catalog.options}
            value={src}
            onChange={setSrc}
            style={{ flex: 1, minWidth: 260 }}
            limit={80}
            nothingFoundMessage="Nic nie znaleziono"
          />
        ) : (
          <>
            <TextInput label="Nazwa pozycji" value={manual.name} onChange={(e) => setManual({ ...manual, name: e.currentTarget.value })} style={{ flex: 1, minWidth: 200 }} />
            <TextInput label="J.m." w={70} value={manual.unit} onChange={(e) => setManual({ ...manual, unit: e.currentTarget.value })} />
            <TextInput label="Materiał / jedn." w={110} value={manual.unit_cost} onChange={(e) => setManual({ ...manual, unit_cost: e.currentTarget.value })} />
            <TextInput label="Rbh / jedn." w={90} value={manual.labor_hours} onChange={(e) => setManual({ ...manual, labor_hours: e.currentTarget.value })} />
          </>
        )}
        <TextInput
          label="Ilość / przedmiar"
          description="np. 12 lub 2*3,5+4"
          w={150}
          value={qty}
          onChange={(e) => setQty(e.currentTarget.value)}
          onKeyDown={(e) => e.key === 'Enter' && add()}
        />
        <Button leftSection={<IconPlus size={16} />} onClick={add} loading={busy} disabled={mode === 'catalog' ? !src : !manual.name}>
          Dodaj
        </Button>
      </Group>
    </Card>
  )
}

/** Kopiowanie pozycji do innego projektu (API /copy-items) – bez zmiany otwartego projektu. */
function CopyItem({ p, item }: { p: any; item: any }) {
  const projects = useQuery({ queryKey: ['projects', 'copy-targets'], queryFn: () => api('/projects') })
  const qc = useQueryClient()
  const [target, setTarget] = useState<string | null>(null)
  return (
    <Group gap={4} align="flex-end" wrap="nowrap">
      <Select
        size="xs"
        label="Kopiuj do projektu"
        w={240}
        searchable
        placeholder="wybierz projekt"
        data={(projects.data || [])
          .filter((x: any) => x.id !== p.id && x.currency === p.currency && !['sent', 'awaiting', 'accepted', 'in_execution', 'completed'].includes(x.status))
          .map((x: any) => ({ value: String(x.id), label: `${x.number} – ${x.name}` }))}
        value={target}
        onChange={setTarget}
      />
      <Button
        size="xs"
        variant="light"
        disabled={!target}
        onClick={async () => {
          try {
            await api(`/projects/${p.id}/copy-items`, { body: { item_ids: [item.id], target_project_id: Number(target) } })
            notifyOk('Skopiowano pozycję do wybranego projektu')
            qc.invalidateQueries({ queryKey: ['project', target] })
            qc.invalidateQueries({ queryKey: ['project', String(p.id)] }) // odpowiedź dotyczyła innego projektu – odśwież stan tego
            setTarget(null)
          } catch (e) {
            notifyError(e)
          }
        }}
      >
        Kopiuj
      </Button>
    </Group>
  )
}

function ItemDetails({ p, item, res, mut, canEdit, catalog }: any) {
  const levels = Object.keys(p.level_factors || {})
  const conds = Object.keys(p.condition_factors || {})
  const [addSrc, setAddSrc] = useState<string | null>(null)
  const lineByIdx = res?.lines || []
  const compOptions = [
    { group: 'Materiały', items: catalog.materials.map((m: any) => ({ value: `material:${m.id}`, label: m.name })) },
    { group: 'Robocizna', items: catalog.norms.map((n: any) => ({ value: `labor:${n.id}`, label: n.name })) },
  ]
  // Kolejność linii wyniku = materiały, robocizna, sprzęt, inne (jak w silniku)
  const order = ['material', 'labor', 'equipment', 'other']
  const sorted = [...item.components].sort((a: any, b: any) => order.indexOf(a.kind) - order.indexOf(b.kind))

  return (
    <Stack gap="xs" p="xs" style={{ background: 'var(--mantine-color-default-hover)', borderRadius: 8 }}>
      <Group gap="xs" wrap="wrap">
        <Select
          size="xs"
          label="Poziom trudności"
          w={180}
          placeholder="z sekcji/projektu"
          clearable
          data={levels.map((l) => ({ value: l, label: `${l} (×${p.level_factors[l]})` }))}
          value={item.difficulty_level}
          disabled={!canEdit}
          onChange={(v) => mut(`/items/${item.id}`, { method: 'PATCH', body: { difficulty_level: v } })}
        />
        <MultiSelect
          size="xs"
          label="Warunki wykonania"
          w={320}
          data={conds.map((c) => ({ value: c, label: `${c} (×${p.condition_factors[c]})` }))}
          value={item.conditions || []}
          disabled={!canEdit}
          onChange={(v) => mut(`/items/${item.id}`, { method: 'PATCH', body: { conditions: v } })}
        />
        <Select
          size="xs"
          label="Cena"
          w={190}
          data={[
            { value: 'calculated', label: 'Liczona z kosztów' },
            { value: 'fixed_unit_price', label: 'Ręczna cena jednostkowa' },
          ]}
          value={item.pricing_mode}
          disabled={!canEdit}
          allowDeselect={false}
          onChange={(v) => mut(`/items/${item.id}`, { method: 'PATCH', body: { pricing_mode: v } })}
        />
        {item.pricing_mode === 'fixed_unit_price' && (
          <div>
            <Text size="xs" fw={500}>
              Cena jedn. netto
            </Text>
            <EditableText
              numeric
              w={110}
              align="right"
              value={item.fixed_unit_price}
              disabled={!canEdit}
              onSave={(v) => mut(`/items/${item.id}`, { method: 'PATCH', body: { fixed_unit_price: v || null } })}
            />
          </div>
        )}
        {canEdit && p.sections.length > 1 && (
          <Select
            size="xs"
            label="Przenieś do sekcji"
            w={200}
            placeholder="wybierz sekcję"
            data={p.sections.filter((s: any) => s.id !== item.section_id).map((s: any) => ({ value: String(s.id), label: s.name }))}
            value={null}
            onChange={(v) => v && mut(`/items/${item.id}`, { method: 'PATCH', body: { section_id: Number(v) } })}
          />
        )}
        {canEdit && <CopyItem p={p} item={item} />}
        <div>
          <Text size="xs" fw={500}>
            Kondygnacja / pomieszczenie
          </Text>
          <Group gap={4}>
            <EditableText w={90} value={item.floor} disabled={!canEdit} onSave={(v) => mut(`/items/${item.id}`, { method: 'PATCH', body: { floor: v } })} placeholder="kond." />
            <EditableText w={110} value={item.room} disabled={!canEdit} onSave={(v) => mut(`/items/${item.id}`, { method: 'PATCH', body: { room: v } })} placeholder="pomieszcz." />
          </Group>
        </div>
      </Group>
      <div className="table-scroll">
        <Table withRowBorders={false} verticalSpacing={2}>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>Rodzaj</Table.Th>
              <Table.Th>Składnik</Table.Th>
              <Table.Th className="num">Ilość / jedn.</Table.Th>
              <Table.Th className="num">Zużycie %</Table.Th>
              <Table.Th className="num">Norma h</Table.Th>
              <Table.Th className="num">Cena / stawka</Table.Th>
              <Table.Th className="num">Ilość razem</Table.Th>
              <Table.Th className="num">Koszt</Table.Th>
              <Table.Th>Źródło ceny</Table.Th>
              <Table.Th />
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {sorted.map((c: any, i: number) => {
              const line = lineByIdx[i]
              return (
                <Table.Tr key={c.id}>
                  <Table.Td>
                    <Text size="xs">{KIND_LABEL[c.kind]}</Text>
                  </Table.Td>
                  <Table.Td>
                    <Text size="xs" component="div">
                      {canEdit ? (
                        <EditableText w={220} value={c.name} onSave={(v) => (v.trim() ? mut(`/components/${c.id}`, { method: 'PATCH', body: { name: v.trim() } }) : notifyError(new Error('Nazwa składnika nie może być pusta')))} />
                      ) : (
                        c.name
                      )}{' '}
                      {c.price_missing && (
                        <Badge size="xs" color="red">
                          brak ceny
                        </Badge>
                      )}
                    </Text>
                  </Table.Td>
                  <Table.Td>
                    <EditableText numeric w={80} align="right" value={c.qty_per_unit} disabled={!canEdit} onSave={(v) => mut(`/components/${c.id}`, { method: 'PATCH', body: { qty_per_unit: v } })} />
                  </Table.Td>
                  <Table.Td>
                    {c.kind === 'material' && (
                      <EditableText numeric w={60} align="right" value={c.waste_pct} disabled={!canEdit} onSave={(v) => mut(`/components/${c.id}`, { method: 'PATCH', body: { waste_pct: v } })} />
                    )}
                  </Table.Td>
                  <Table.Td>
                    {c.kind === 'labor' && (
                      <Tooltip label={line?.explanation || ''} multiline w={360} disabled={!line}>
                        <div>
                          <EditableText numeric w={70} align="right" value={c.norm_hours} disabled={!canEdit} onSave={(v) => mut(`/components/${c.id}`, { method: 'PATCH', body: { norm_hours: v } })} />
                        </div>
                      </Tooltip>
                    )}
                  </Table.Td>
                  <Table.Td>
                    <EditableText numeric w={90} align="right" value={c.unit_cost} disabled={!canEdit} onSave={(v) => mut(`/components/${c.id}`, { method: 'PATCH', body: { unit_cost: v } })} />
                  </Table.Td>
                  <Table.Td className="num">
                    <Text size="xs">
                      {line ? fmtNum(line.quantity, 3) : ''} {c.unit}
                      {c.kind === 'labor' && line && c.unit !== 'h' ? ` · ${fmtNum(line.hours, 2)} h` : ''}
                    </Text>
                  </Table.Td>
                  <Table.Td className="num">
                    <Text size="xs">{line ? fmtMoney(line.cost) : ''}</Text>
                  </Table.Td>
                  <Table.Td>
                    <Text size="xs" c="dimmed">
                      {c.kind === 'labor' ? c.trade_name : c.supplier_name}
                      {c.price_is_demo && (
                        <Badge ml={4} size="xs" color="orange" className="demo-badge">
                          DEMO
                        </Badge>
                      )}
                    </Text>
                  </Table.Td>
                  <Table.Td>
                    {canEdit && (
                      <ActionIcon size="sm" variant="subtle" color="red" onClick={() => mut(`/components/${c.id}`, { method: 'DELETE' })} aria-label="Usuń składnik">
                        <IconTrash size={14} />
                      </ActionIcon>
                    )}
                  </Table.Td>
                </Table.Tr>
              )
            })}
          </Table.Tbody>
        </Table>
      </div>
      {canEdit && (
        <Group gap="xs">
          <Select size="xs" searchable placeholder="Dodaj składnik: materiał lub czynność" data={compOptions} value={addSrc} onChange={setAddSrc} w={360} limit={60} />
          <Button
            size="xs"
            variant="light"
            disabled={!addSrc}
            onClick={async () => {
              const [kind, id] = addSrc!.split(':')
              await mut(`/items/${item.id}/components`, { body: kind === 'material' ? { kind, material_id: Number(id) } : { kind, labor_norm_id: Number(id) } })
              setAddSrc(null)
            }}
          >
            Dodaj składnik
          </Button>
          <Button size="xs" variant="subtle" onClick={() => mut(`/items/${item.id}/components`, { body: { kind: 'other', name: 'Transport', cost_component: 'T', unit_cost: '0' } })}>
            + transport
          </Button>
          <Button size="xs" variant="subtle" onClick={() => mut(`/items/${item.id}/components`, { body: { kind: 'equipment', name: 'Sprzęt', unit: 'mg', unit_cost: '0' } })}>
            + sprzęt
          </Button>
          <Button size="xs" variant="subtle" onClick={() => mut(`/items/${item.id}/components`, { body: { kind: 'other', name: 'Koszt dodatkowy', cost_component: 'D', unit_cost: '0' } })}>
            + koszt dodatkowy
          </Button>
        </Group>
      )}
      {item.description && (
        <Text size="xs" c="dimmed">
          Opis: {item.description}
        </Text>
      )}
    </Stack>
  )
}

function EstimateTab({ p, mut, canEdit }: { p: any; mut: Mut; canEdit: boolean }) {
  const catalog = useCatalog()
  const [open, setOpen] = useState<Record<number, boolean>>({})
  const [newSection, setNewSection] = useState('')
  const [hideEmpty, setHideEmpty] = useState(false)
  const resById = useMemo(() => {
    const m: Record<string, any> = {}
    p.calculation.sections.forEach((s: any) => s.items.forEach((i: any) => (m[i.id] = i)))
    return m
  }, [p])
  const secRes = useMemo(() => Object.fromEntries(p.calculation.sections.map((s: any) => [s.id, s])), [p])

  return (
    <Stack>
      {canEdit && <QuickAdd p={p} mut={mut} catalog={catalog} />}
      <Group justify="space-between">
        <Button size="xs" variant="subtle" onClick={() => setHideEmpty(!hideEmpty)}>
          {hideEmpty ? 'Pokaż puste sekcje' : 'Ukryj puste sekcje'}
        </Button>
        {canEdit && (
          <Group gap="xs">
            <TextInput size="xs" placeholder="Nazwa nowej sekcji" value={newSection} onChange={(e) => setNewSection(e.currentTarget.value)} />
            <Button
              size="xs"
              variant="light"
              disabled={!newSection}
              onClick={async () => {
                await mut(`/projects/${p.id}/sections`, { body: { name: newSection } })
                setNewSection('')
              }}
            >
              Dodaj sekcję
            </Button>
          </Group>
        )}
      </Group>
      {p.sections
        .filter((s: any) => !hideEmpty || s.items.length)
        .map((s: any, si: number) => {
          const sr = secRes[String(s.id)]
          return (
            <Card withBorder key={s.id} p="sm" className="sticky-card">
              <Group justify="space-between" mb={s.items.length ? 'xs' : 0}>
                <Group gap="xs">
                  <Text fw={700}>{si + 1}.</Text>
                  {canEdit ? (
                    <EditableText size="sm" w={280} value={s.name} onSave={(v) => (v.trim() ? mut(`/sections/${s.id}`, { method: 'PUT', body: { name: v.trim(), difficulty_level: s.difficulty_level, conditions: s.conditions } }) : notifyError(new Error('Nazwa sekcji nie może być pusta')))} />
                  ) : (
                    <Text fw={700}>{s.name}</Text>
                  )}
                  <Badge variant="light">{s.items.length} poz.</Badge>
                  {s.source_plan_uid && (
                    <Badge variant="outline" color="green" title="Sekcja powstała z planu w Projektowaniu. Ponowne „Do Wycen” tego planu zastąpi jej pozycje (ręczne zmiany w tej sekcji zostaną utracone).">
                      z planu
                    </Badge>
                  )}
                </Group>
                <Group gap="xs">
                  <Text size="sm" c="dimmed" className="hide-mobile">
                    M {fmtMoney(sr?.costs.M)} · R {fmtMoney(sr?.costs.R)} · {fmtNum(sr?.labor_hours, 1)} h
                  </Text>
                  <Text fw={700} className="num">
                    {fmtMoney(sr?.value, p.currency)}
                  </Text>
                  {canEdit && (
                    <ActionIcon
                      variant="subtle"
                      color="red"
                      aria-label="Usuń sekcję"
                      onClick={() => {
                        if (s.items.length === 0 || window.confirm(`Usunąć sekcję „${s.name}” z ${s.items.length} pozycjami? Przed usunięciem zostanie zapisana wersja projektu.`))
                          mut(`/sections/${s.id}`, { method: 'DELETE' })
                      }}
                    >
                      <IconTrash size={16} />
                    </ActionIcon>
                  )}
                </Group>
              </Group>
              {s.items.length > 0 && (
                <div className="table-scroll sticky-ok">
                  <Table verticalSpacing={4} stickyHeader stickyHeaderOffset="calc(var(--app-shell-header-offset, 56px) + var(--page-head-h, 0px))">
                    <Table.Thead>
                      <Table.Tr>
                        <Table.Th w={30} />
                        <Table.Th>Pozycja</Table.Th>
                        <Table.Th className="num">Ilość</Table.Th>
                        <Table.Th>J.m.</Table.Th>
                        <Table.Th className="num hide-mobile">Materiały</Table.Th>
                        <Table.Th className="num hide-mobile">Robocizna</Table.Th>
                        <Table.Th className="num hide-mobile">Rbh</Table.Th>
                        <Table.Th className="num">Cena jedn.</Table.Th>
                        <Table.Th className="num">Wartość</Table.Th>
                        <Table.Th w={30} />
                      </Table.Tr>
                    </Table.Thead>
                    <Table.Tbody>
                      {s.items.map((it: any) => {
                        const r = resById[String(it.id)]
                        const missing = it.components.some((c: any) => c.price_missing)
                        return (
                          <Fragment key={it.id}>
                            <Table.Tr className="item-row">
                              <Table.Td>
                                <ActionIcon size="sm" variant="subtle" onClick={() => setOpen({ ...open, [it.id]: !open[it.id] })} aria-label="Szczegóły">
                                  {open[it.id] ? <IconChevronDown size={14} /> : <IconChevronRight size={14} />}
                                </ActionIcon>
                              </Table.Td>
                              <Table.Td miw={220}>
                                {canEdit ? (
                                  <EditableText value={it.name} onSave={(v) => (v.trim() ? mut(`/items/${it.id}`, { method: 'PATCH', body: { name: v.trim() } }) : notifyError(new Error('Nazwa pozycji nie może być pusta')))} />
                                ) : (
                                  <Text size="sm">{it.name}</Text>
                                )}
                                <Group gap={4} mt={2}>
                                  {it.source_code && (
                                    <Text size="10px" c="dimmed">
                                      {it.source_code}
                                      {it.source_version ? ` v${it.source_version}` : ''}
                                    </Text>
                                  )}
                                  {it.difficulty_level && (
                                    <Badge size="xs" variant="outline">
                                      {it.difficulty_level}
                                    </Badge>
                                  )}
                                  {(it.conditions || []).map((c: string) => (
                                    <Badge key={c} size="xs" variant="outline">
                                      {c}
                                    </Badge>
                                  ))}
                                  {it.pricing_mode === 'fixed_unit_price' && (
                                    <Badge size="xs" variant="outline" color="amber">
                                      cena ręczna
                                    </Badge>
                                  )}
                                  {missing && (
                                    <Badge size="xs" color="red">
                                      brak ceny
                                    </Badge>
                                  )}
                                  {it.room && (
                                    <Text size="10px" c="dimmed">
                                      {it.floor} {it.room}
                                    </Text>
                                  )}
                                </Group>
                              </Table.Td>
                              <Table.Td>
                                <Tooltip label={it.quantity_formula ? `Przedmiar: ${it.quantity_formula}` : 'Wpisz liczbę lub wyrażenie, np. 2*3,5+4'}>
                                  <div>
                                    <EditableText
                                      w={84}
                                      align="right"
                                      value={it.quantity_formula || String(Number(it.quantity)).replace('.', ',')}
                                      disabled={!canEdit}
                                      onSave={(v) => {
                                        const isFormula = /[+*/()]/.test(v) || /\d-/.test(v)
                                        return mut(`/items/${it.id}`, {
                                          method: 'PATCH',
                                          body: isFormula ? { quantity_formula: v } : { quantity: v.replace(',', '.').replace(/\s/g, '') },
                                        })
                                      }}
                                    />
                                  </div>
                                </Tooltip>
                              </Table.Td>
                              <Table.Td>
                                <Text size="sm">{it.unit}</Text>
                              </Table.Td>
                              <Table.Td className="num hide-mobile">
                                <Text size="sm">{fmtMoney(r?.costs.M)}</Text>
                              </Table.Td>
                              <Table.Td className="num hide-mobile">
                                <Text size="sm">{fmtMoney(r?.costs.R)}</Text>
                              </Table.Td>
                              <Table.Td className="num hide-mobile">
                                <Text size="sm">{fmtNum(r?.labor_hours, 2)}</Text>
                              </Table.Td>
                              <Table.Td className="num">
                                <Text size="sm">{fmtMoney(r?.unit_price)}</Text>
                              </Table.Td>
                              <Table.Td className="num">
                                <Text size="sm" fw={600}>
                                  {fmtMoney(r?.value)}
                                </Text>
                              </Table.Td>
                              <Table.Td>
                                {canEdit && (
                                  <ActionIcon
                                    size="sm"
                                    variant="subtle"
                                    color="red"
                                    aria-label="Usuń pozycję"
                                    onClick={() => window.confirm(`Usunąć pozycję „${it.name}”? Dane pozycji zostaną zachowane w historii zmian.`) && mut(`/items/${it.id}`, { method: 'DELETE' })}
                                  >
                                    <IconTrash size={14} />
                                  </ActionIcon>
                                )}
                              </Table.Td>
                            </Table.Tr>
                            {open[it.id] && (
                              <Table.Tr>
                                <Table.Td colSpan={10}>
                                  <ItemDetails p={p} item={it} res={r} mut={mut} canEdit={canEdit} catalog={catalog} />
                                </Table.Td>
                              </Table.Tr>
                            )}
                          </Fragment>
                        )
                      })}
                    </Table.Tbody>
                  </Table>
                </div>
              )}
            </Card>
          )
        })}
    </Stack>
  )
}

export default function ProjectEditor() {
  const { id = '' } = useParams()
  const nav = useNavigate()
  const qc = useQueryClient()
  const canEdit = useCanEdit()
  const me = useMe()
  const costs = useCanSeeCosts()
  const { data: p, isLoading, error } = useQuery({ queryKey: ['project', id], queryFn: () => api(`/projects/${id}`) })
  const mut = useProjectMutation(id)
  const projectOffers = useQuery({ queryKey: ['offers', Number(id)], queryFn: () => api(`/offers?project_id=${id}`), enabled: !!p })
  const [tab, setTab] = useState<string | null>('estimate')
  const [dupOpen, setDupOpen] = useState(false)
  const [variantName, setVariantName] = useState('')
  const [headH, headRef] = useBorderBoxHeight()

  if (isLoading) return <Loader />
  if (error || !p) return <Alert color="red">Nie udało się wczytać projektu</Alert>
  if (!me.data) return <Loader />
  if (!costs) return <EmployeeProjectView p={p} />
  const readOnly = !canEdit || !!p.deleted_at
  // Po wysłaniu oferty treść jest zablokowana także na serwerze (409); tu tylko nie zachęcamy do edycji.
  const contentRO = readOnly || !!p.locked

  async function offer(kind: 'detailed' | 'simple') {
    try {
      // brak danych firmy / klienta kończy się pustym nagłówkiem oferty – pytamy, zanim dokument trafi do archiwum
      const company = await api('/settings/company')
      const missing = [!company.name && 'danych firmy (Ustawienia → Firma)', !p.client && 'klienta (Dane projektu)'].filter(Boolean)
      if (missing.length && !window.confirm(`Na ofercie zabraknie ${missing.join(' i ')}. Oferta trafi do archiwum i nie da się jej zmienić. Wystawić mimo to?`)) return
      await download(`/projects/${p.id}/offers`, { method: 'POST', body: { kind, mark_sent: true } })
      notifyOk('Oferta zapisana jako nowa wersja projektu, pobrana, a zlecenie oznaczone jako wysłane')
      qc.invalidateQueries({ queryKey: ['project', id] })
      qc.invalidateQueries({ queryKey: ['offers', p.id] })
    } catch (e) {
      notifyError(e)
    }
  }

  return (
    <Stack style={{ '--page-head-h': `${headH}px` } as CSSProperties}>
      <div className="page-head" ref={headRef}>
        <Group justify="space-between" wrap="wrap" gap="sm">
          <Group gap="xs" wrap="nowrap" style={{ flex: '1 1 340px', minWidth: 0 }}>
            <ActionIcon variant="subtle" color="gray" onClick={() => nav('/projekty')} aria-label="Wróć">
              <IconArrowLeft />
            </ActionIcon>
            <div style={{ minWidth: 0 }}>
              <Group gap="xs">
                <Title order={3} lineClamp={1}>
                  {p.name}
                </Title>
                {p.is_demo && (
                  <Badge color="orange" className="demo-badge">
                    DEMO – dane fikcyjne
                  </Badge>
                )}
                {p.variant_name && <Badge variant="outline">Wariant: {p.variant_name}</Badge>}
                {p.deleted_at && <Badge color="red">W koszu</Badge>}
                {p.locked && <Badge color="yellow">Zablokowany – oferta wysłana</Badge>}
              </Group>
              <Text size="sm" c="dimmed" lineClamp={1}>
                {p.number} · {p.client?.name || 'bez klienta'} · {p.country}/{p.currency} · {METHODS[p.method]}
              </Text>
            </div>
          </Group>
          <Group gap="xs" className="page-actions">
            <Select
              w={190}
              aria-label="Status projektu"
              data={Object.entries(STATUS).map(([k, v]) => ({
                value: k,
                label: v.label,
                // z zablokowanego projektu do statusu „przed wysłaniem” tylko przez „Wróć do wyceny” (z powodem)
                disabled: !!p.locked && !LOCKED_STATUSES.includes(k) && !['rejected', 'archived'].includes(k),
              }))}
              value={p.status}
              disabled={readOnly}
              allowDeselect={false}
              onChange={(v) => {
                if (!v) return
                // „Wysłany/Oczekuje/Zaakceptowany” bez wystawionej oferty – prawdopodobna pomyłka (oferta nie istnieje)
                if (['sent', 'awaiting', 'accepted', 'in_execution'].includes(v) && !p.locked && (projectOffers.data || []).length === 0 && !window.confirm(`Dla tego zlecenia nie wystawiono jeszcze oferty. Ustawić status „${STATUS[v].label}” mimo to? Zlecenie zostanie zablokowane do edycji.`)) return
                mut(`/projects/${p.id}/status`, { body: { status: v } })
              }}
            />
            {p.deleted_at ? (
              canEdit && (
                <Button
                  onClick={async () => {
                    await api(`/projects/${p.id}/restore`, { method: 'POST' })
                    qc.invalidateQueries({ queryKey: ['project', id] })
                  }}
                >
                  Przywróć z kosza
                </Button>
              )
            ) : (
              <>
                <Tooltip label="Kosztorys wewnętrzny do Excela">
                  <Button variant="default" leftSection={<IconFileSpreadsheet size={16} />} onClick={() => download(`/projects/${p.id}/export/xlsx`).catch(notifyError)}>
                    Excel
                  </Button>
                </Tooltip>
                {!readOnly && (
                  <Menu position="bottom-end">
                    <Menu.Target>
                      <Button variant="default" rightSection={<IconChevronDown size={14} />} aria-label="Więcej">
                        Więcej
                      </Button>
                    </Menu.Target>
                    <Menu.Dropdown>
                      <Menu.Item
                        leftSection={<IconDeviceFloppy size={14} />}
                        onClick={async () => {
                          await mut(`/projects/${p.id}/versions`, { body: { label: '' } })
                          notifyOk('Zapisano wersję')
                        }}
                      >
                        Zapisz wersję
                      </Menu.Item>
                      <Menu.Item
                        leftSection={<IconCopy size={14} />}
                        onClick={async () => {
                          const r = await mut(`/projects/${p.id}/duplicate`, { body: {} })
                          nav(`/projekty/${r.id}`)
                        }}
                      >
                        Duplikuj projekt
                      </Menu.Item>
                      <Menu.Item onClick={() => setDupOpen(true)}>Utwórz wariant cenowy…</Menu.Item>
                      <Menu.Divider />
                      <Menu.Item
                        color="red"
                        leftSection={<IconTrash size={14} />}
                        onClick={async () => {
                          if (!window.confirm('Przenieść projekt do kosza? Można go przywrócić.')) return
                          try {
                            await api(`/projects/${p.id}`, { method: 'DELETE' })
                          } catch (e) {
                            // projekt z wysłaną/zaakceptowaną ofertą: serwer prosi o osobne potwierdzenie
                            if (!(e instanceof ApiError && e.needsConfirm) || !window.confirm(`${e.message}\n\nPrzenieść do kosza mimo to?`)) {
                              if (!(e instanceof ApiError && e.needsConfirm)) notifyError(e)
                              return
                            }
                            await api(`/projects/${p.id}?confirm_sent_offers=true`, { method: 'DELETE' })
                          }
                          qc.invalidateQueries({ queryKey: ['projects'] })
                          qc.invalidateQueries({ queryKey: ['offers'] })
                          qc.invalidateQueries({ queryKey: ['dashboard'] })
                          nav('/projekty')
                        }}
                      >
                        Przenieś do kosza
                      </Menu.Item>
                    </Menu.Dropdown>
                  </Menu>
                )}
                <Menu position="bottom-end">
                  <Menu.Target>
                    <Button leftSection={<IconFileTypePdf size={16} />} rightSection={<IconChevronDown size={14} />} disabled={readOnly}>
                      Wystaw ofertę
                    </Button>
                  </Menu.Target>
                  <Menu.Dropdown>
                    <Menu.Item onClick={() => offer('detailed')}>Szczegółowa (pozycje i ceny)</Menu.Item>
                    <Menu.Item onClick={() => offer('simple')}>Uproszczona (zakres i cena końcowa)</Menu.Item>
                    <Menu.Item onClick={() => setTab('offer')}>Więcej opcji…</Menu.Item>
                  </Menu.Dropdown>
                </Menu>
              </>
            )}
          </Group>
        </Group>
      </div>
      {p.locked && !p.deleted_at && <LockBanner p={p} canReopen={!readOnly} />}
      <Grid>
        <Grid.Col span={{ base: 12, lg: 9 }}>
          <Tabs value={tab} onChange={(t) => confirmDiscard() && setTab(t)} keepMounted={false}>
            <Tabs.List mb="sm" style={{ flexWrap: 'wrap' }}>
              <Tabs.Tab value="estimate">Kosztorys</Tabs.Tab>
              <Tabs.Tab value="settings">Narzuty i kalkulacja</Tabs.Tab>
              <Tabs.Tab value="data">Dane projektu</Tabs.Tab>
              <Tabs.Tab value="offer">Oferta</Tabs.Tab>
              <Tabs.Tab value="versions">Wersje ({p.versions.length})</Tabs.Tab>
              <Tabs.Tab value="variants">Warianty</Tabs.Tab>
              <Tabs.Tab value="execution">Realizacja</Tabs.Tab>
              <Tabs.Tab value="calc">Kalkulatory</Tabs.Tab>
              <Tabs.Tab value="history">Historia</Tabs.Tab>
            </Tabs.List>
            <Tabs.Panel value="estimate">
              <EstimateTab p={p} mut={mut} canEdit={!contentRO} />
            </Tabs.Panel>
            <Tabs.Panel value="settings">
              <SettingsTab p={p} mut={mut} canEdit={!contentRO} />
            </Tabs.Panel>
            <Tabs.Panel value="data">
              <DataTab p={p} mut={mut} canEdit={!contentRO} />
            </Tabs.Panel>
            <Tabs.Panel value="offer">
              <OfferTab p={p} mut={mut} canEdit={!readOnly} />
            </Tabs.Panel>
            <Tabs.Panel value="versions">
              <VersionsTab p={p} mut={mut} canEdit={!readOnly} locked={!!p.locked} />
            </Tabs.Panel>
            <Tabs.Panel value="variants">
              <VariantsTab p={p} onCreate={() => setDupOpen(true)} canEdit={!readOnly} />
            </Tabs.Panel>
            <Tabs.Panel value="execution">
              <ExecutionTab p={p} canEdit={!readOnly} />
            </Tabs.Panel>
            <Tabs.Panel value="calc">
              <CalculatorsTab p={p} mut={mut} canEdit={!contentRO} />
            </Tabs.Panel>
            <Tabs.Panel value="history">
              <HistoryTab p={p} />
            </Tabs.Panel>
          </Tabs>
        </Grid.Col>
        <Grid.Col span={{ base: 12, lg: 3 }}>
          <Summary p={p} />
        </Grid.Col>
      </Grid>
      <TotalsBar p={p} />
      <Modal opened={dupOpen} onClose={() => setDupOpen(false)} title="Nowy wariant cenowy">
        <Stack>
          <Text size="sm" c="dimmed">
            Wariant to kopia wyceny w tej samej grupie (np. ekonomiczny / standard / premium). Każdy wariant jest liczony niezależnie – zmień w nim osprzęt, przewody lub zakres.
          </Text>
          <Select label="Nazwa wariantu" data={['Ekonomiczny', 'Standard', 'Premium']} searchable value={variantName || null} onChange={(v) => setVariantName(v || '')} />
          <TextInput label="lub własna nazwa" value={variantName} onChange={(e) => setVariantName(e.currentTarget.value)} />
          <Button
            disabled={!variantName}
            onClick={async () => {
              const r = await mut(`/projects/${p.id}/duplicate`, { body: { variant_name: variantName } })
              setDupOpen(false)
              setVariantName('')
              nav(`/projekty/${r.id}`)
            }}
          >
            Utwórz wariant
          </Button>
        </Stack>
      </Modal>
    </Stack>
  )
}
