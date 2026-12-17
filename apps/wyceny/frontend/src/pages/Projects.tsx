import {
  Badge,
  Button,
  Card,
  Group,
  Modal,
  NumberInput,
  SegmentedControl,
  Select,
  Stack,
  Switch,
  Table,
  Text,
  TextInput,
  Textarea,
  Title,
} from '@mantine/core'
import { IconPlus, IconSearch } from '@tabler/icons-react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { useCanEdit, useCanSeeCosts } from '../App'
import { STATUS, api, fmtDate, fmtMoney, notifyError } from '../api'
import { MoreOptions } from '../components/MoreOptions'
import SiteReports from './SiteReports'

export function NewProjectModal({ opened, onClose }: { opened: boolean; onClose: () => void }) {
  const nav = useNavigate()
  const qc = useQueryClient()
  const clients = useQuery({ queryKey: ['clients'], queryFn: () => api('/clients'), enabled: opened })
  const templates = useQuery({ queryKey: ['templates'], queryFn: () => api('/templates'), enabled: opened })
  const projects = useQuery({ queryKey: ['projects', ''], queryFn: () => api('/projects'), enabled: opened })
  const markets = useQuery({ queryKey: ['markets'], queryFn: () => api('/markets'), enabled: opened })
  const [f, setF] = useState<any>({ name: '', country: 'PL', start: 'sections', object_type: '', installation_type: '' })
  const [newClient, setNewClient] = useState(false)
  const [client, setClient] = useState<any>({ name: '', contact_person: '', phone: '', email: '', address: '' })
  const [busy, setBusy] = useState(false)
  const set = (k: string, v: any) => setF((x: any) => ({ ...x, [k]: v }))

  const tpl = templates.data?.find((t: any) => String(t.id) === String(f.template_id))
  const scale = tpl && f.area_m2 && tpl.area_m2 ? Number(f.area_m2) / Number(tpl.area_m2) : null

  async function create() {
    if (busy) return
    if (!f.name.trim()) return notifyError(new Error('Podaj nazwę projektu'))
    if (f.start === 'template' && !f.template_id) return notifyError(new Error('Wybierz szablon'))
    if (f.start === 'project' && !f.source_project_id) return notifyError(new Error('Wybierz wycenę źródłową'))
    setBusy(true)
    try {
      const body: any = { ...f, template_id: f.template_id ? Number(f.template_id) : null }
      body.source_project_id = f.source_project_id ? Number(f.source_project_id) : null
      body.client_id = !newClient && f.client_id ? Number(f.client_id) : null
      if (newClient) body.new_client = client
      if (f.area_m2 === '' || f.area_m2 === undefined) body.area_m2 = null
      if (f.start === 'template' && f.scale_template && scale) body.template_scale = scale.toFixed(4)
      const p = await api('/projects', { body })
      qc.invalidateQueries({ queryKey: ['projects'] })
      qc.invalidateQueries({ queryKey: ['dashboard'] })
      onClose()
      nav(`/projekty/${p.id}`)
    } catch (e) {
      notifyError(e)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal opened={opened} onClose={onClose} title="Nowa wycena" size="lg">
      <Stack>
        <TextInput label="Nazwa projektu" required value={f.name} onChange={(e) => set('name', e.currentTarget.value)} />
        <Stack gap={6}>
          {!newClient ? (
            <Select
              label="Klient"
              searchable
              clearable
              data={(clients.data || []).map((c: any) => ({ value: String(c.id), label: c.name }))}
              value={f.client_id ? String(f.client_id) : null}
              onChange={(v) => set('client_id', v)}
            />
          ) : (
            <TextInput label="Nazwa nowego klienta" required value={client.name} onChange={(e) => setClient({ ...client, name: e.currentTarget.value })} />
          )}
          <Switch label="Nowy klient" size="sm" checked={newClient} onChange={(e) => setNewClient(e.currentTarget.checked)} />
        </Stack>
        {newClient && (
          <>
            <TextInput label="Telefon" value={client.phone} onChange={(e) => setClient({ ...client, phone: e.currentTarget.value })} />
            <TextInput label="E-mail" value={client.email} onChange={(e) => setClient({ ...client, email: e.currentTarget.value })} />
          </>
        )}
          <Select
            label="Rodzaj obiektu"
            data={['Mieszkanie', 'Dom jednorodzinny', 'Budynek wielorodzinny', 'Biuro', 'Lokal usługowy', 'Hala przemysłowa', 'Obiekt przemysłowy', 'Inny']}
            value={f.object_type || null}
            onChange={(v) => set('object_type', v || '')}
            searchable
          />
          <NumberInput label="Powierzchnia [m²]" min={0} decimalSeparator="," allowNegative={false} value={f.area_m2 ?? ''} onChange={(v) => set('area_m2', v)} />
        <TextInput
          label="Rodzaj instalacji / zakres"
          placeholder="np. instalacja elektryczna + LAN + CCTV"
          value={f.installation_type}
          onChange={(e) => set('installation_type', e.currentTarget.value)}
        />
        <Text size="sm" fw={500}>
          Jak zacząć?
        </Text>
        <SegmentedControl
          fullWidth
          value={f.start}
          onChange={(v) => set('start', v)}
          data={[
            { value: 'sections', label: 'Ręcznie (sekcje)' },
            { value: 'template', label: 'Z szablonu' },
            { value: 'project', label: 'Z poprzedniej wyceny' },
            { value: 'empty', label: 'Pusty' },
          ]}
        />
        {f.start === 'template' && (
          <>
            <Select
              label="Szablon"
              data={(templates.data || []).map((t: any) => ({ value: String(t.id), label: t.name }))}
              value={f.template_id ? String(f.template_id) : null}
              onChange={(v) => set('template_id', v)}
            />
            {scale && Math.abs(scale - 1) > 0.01 && (
              <Switch
                label={`Przeskaluj ilości do powierzchni (×${scale.toFixed(2)})`}
                checked={!!f.scale_template}
                onChange={(e) => set('scale_template', e.currentTarget.checked)}
              />
            )}
          </>
        )}
        {f.start === 'project' && (
          <Select
            label="Wycena źródłowa"
            searchable
            data={(projects.data || []).map((p: any) => ({ value: String(p.id), label: `${p.number} – ${p.name}` }))}
            value={f.source_project_id ? String(f.source_project_id) : null}
            onChange={(v) => set('source_project_id', v)}
          />
        )}
        <MoreOptions>
          <TextInput label="Adres inwestycji" value={f.investment_address || ''} onChange={(e) => set('investment_address', e.currentTarget.value)} />
          {newClient && (
            <>
              <TextInput label="Osoba kontaktowa klienta" value={client.contact_person} onChange={(e) => setClient({ ...client, contact_person: e.currentTarget.value })} />
              <TextInput label="Adres klienta" value={client.address} onChange={(e) => setClient({ ...client, address: e.currentTarget.value })} />
            </>
          )}
          <Select
            label="Kraj realizacji"
            data={(markets.data || []).map((m: any) => ({ value: m.code, label: `${m.name} (${m.currency})` }))}
            value={f.country}
            onChange={(v) => set('country', v || 'PL')}
            allowDeselect={false}
          />
          <Textarea label="Notatki" value={f.notes || ''} onChange={(e) => set('notes', e.currentTarget.value)} autosize minRows={2} />
        </MoreOptions>
        <Group justify="flex-end">
          <Button variant="default" onClick={onClose}>
            Anuluj
          </Button>
          <Button onClick={create} loading={busy} disabled={!f.name || (newClient && !client.name)}>
            Utwórz projekt
          </Button>
        </Group>
      </Stack>
    </Modal>
  )
}

export default function Projects() {
  const nav = useNavigate()
  const canEdit = useCanEdit()
  const costs = useCanSeeCosts()
  const [params, setParams] = useSearchParams()
  const [q, setQ] = useState('')
  const [status, setStatus] = useState<string | null>(null)
  const [trash, setTrash] = useState(false)
  const [sort, setSort] = useState<{ key: string; dir: 1 | -1 }>({ key: 'updated_at', dir: -1 })
  const [opened, setOpened] = useState(params.get('nowy') === '1')
  const view = costs && params.get('widok') === 'raporty' ? 'raporty' : 'wyceny'
  const setView = (v: string) => setParams(v === 'raporty' ? { widok: 'raporty' } : {})
  useEffect(() => {
    if (params.get('nowy') === '1') setOpened(true)
  }, [params])
  const { data = [] } = useQuery({
    queryKey: ['projects', q, status, trash],
    queryFn: () => api(`/projects?q=${encodeURIComponent(q)}&status=${status || ''}&deleted=${trash}`),
  })
  const rows = [...data].sort((a: any, b: any) => {
    const x = a[sort.key] ?? ''
    const y = b[sort.key] ?? ''
    const nx = Number(x)
    const ny = Number(y)
    const cmp = !isNaN(nx) && !isNaN(ny) && x !== '' && y !== '' ? nx - ny : String(x).localeCompare(String(y), 'pl')
    return cmp * sort.dir
  })
  const th = (key: string, label: string, cls = '') => (
    <Table.Th className={`clickable ${cls}`} onClick={() => setSort({ key, dir: sort.key === key ? (-sort.dir as 1 | -1) : 1 })}>
      {label} {sort.key === key ? (sort.dir === 1 ? '▲' : '▼') : ''}
    </Table.Th>
  )

  return (
    <Stack>
      <Group justify="space-between">
        <Title order={2}>Projekty i wyceny</Title>
        {costs && (
          <SegmentedControl
            value={view}
            onChange={setView}
            data={[
              { value: 'wyceny', label: 'Wyceny' },
              { value: 'raporty', label: 'Raporty z budowy' },
            ]}
          />
        )}
        {canEdit && view === 'wyceny' && (
          <Button leftSection={<IconPlus size={16} />} onClick={() => setOpened(true)}>
            Nowa wycena
          </Button>
        )}
      </Group>
      {view === 'raporty' ? (
        <SiteReports />
      ) : (
      <Card withBorder>
        <Group mb="sm">
          <TextInput
            placeholder="Szukaj po nazwie, numerze lub kliencie"
            leftSection={<IconSearch size={16} />}
            value={q}
            onChange={(e) => setQ(e.currentTarget.value)}
            style={{ flex: 1, minWidth: 220 }}
          />
          <Select
            placeholder="Status"
            clearable
            data={Object.entries(STATUS).map(([k, v]) => ({ value: k, label: v.label }))}
            value={status}
            onChange={setStatus}
          />
          <Switch label="Kosz" checked={trash} onChange={(e) => setTrash(e.currentTarget.checked)} />
        </Group>
        <div className="table-scroll">
          <Table highlightOnHover>
            <Table.Thead>
              <Table.Tr>
                {th('number', 'Numer')}
                {th('name', 'Nazwa')}
                {th('client_name', 'Klient', 'hide-mobile')}
                {th('status', 'Status')}
                {costs ? th('total_net', 'Netto', 'num') : th('total_gross', 'Brutto', 'num')}
                {costs && th('total_margin', 'Marża', 'num hide-mobile')}
                {th('updated_at', 'Zmieniono', 'hide-mobile')}
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {rows.map((p: any) => (
                <Table.Tr key={p.id} className="clickable" onClick={() => nav(`/projekty/${p.id}`)}>
                  <Table.Td>{p.number}</Table.Td>
                  <Table.Td>
                    {p.name}{' '}
                    {p.variant_name && (
                      <Badge size="xs" variant="outline">
                        {p.variant_name}
                      </Badge>
                    )}{' '}
                    {p.is_demo && (
                      <Badge size="xs" color="orange" className="demo-badge">
                        DEMO
                      </Badge>
                    )}
                  </Table.Td>
                  <Table.Td className="hide-mobile">{p.client_name}</Table.Td>
                  <Table.Td>
                    <Badge color={STATUS[p.status]?.color} variant="light">
                      {STATUS[p.status]?.label}
                    </Badge>
                  </Table.Td>
                  <Table.Td className="num">{fmtMoney(costs ? p.total_net : p.total_gross, p.currency)}</Table.Td>
                  {costs && <Table.Td className="num hide-mobile">{fmtMoney(p.total_margin)}</Table.Td>}
                  <Table.Td className="hide-mobile">{fmtDate(p.updated_at)}</Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </div>
        {rows.length === 0 && (
          <Text c="dimmed" ta="center" py="lg">
            Brak projektów
          </Text>
        )}
      </Card>
      )}
      <NewProjectModal
        opened={opened}
        onClose={() => {
          setOpened(false)
          if (params.get('nowy')) setParams({})
        }}
      />
    </Stack>
  )
}
