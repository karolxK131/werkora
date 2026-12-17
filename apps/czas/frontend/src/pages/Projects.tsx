import {
  Alert,
  Anchor,
  Badge,
  Button,
  Card,
  Group,
  Loader,
  Modal,
  NumberInput,
  Progress,
  Select,
  SimpleGrid,
  Stack,
  Text,
  Textarea,
  TextInput,
  Title,
} from '@mantine/core'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, type EmployeeListItem, fmtDate, notifyError, notifyOk } from '../api'
import { fmtMin } from '../timesheet'
import { can, useMe } from '../useMe'
import { ProjectTasks } from './Tasks'
import { TONE } from '../theme'

export type Project = {
  id: number
  number: string | null
  name: string
  client_name: string | null
  location: string | null
  start_date: string | null
  end_date: string | null
  status: string
  budget_minutes: number | null
  manager_user_id: number | null
  manager_name: string | null
  notes: string | null
  approved_minutes: number
  total_minutes: number
  budget_percent: number | null
  members_count: number
  can_manage: boolean
  members?: { employee_id: number; name: string; minutes: number | null }[]
  estimate_project_id?: number | null
  estimate?: EstimateJob | null
  estimate_missing?: boolean
}

/** Werkora (wspólna baza): zlecenie z Wycen. */
export type EstimateJob = {
  id: number
  number: string | null
  name: string
  status: string
  address: string | null
  client_id: number | null
  client_name: string | null
}

const PROJECT_STATUS: Record<string, { label: string; color: string }> = {
  planned: { label: 'Planowany', color: TONE.info },
  active: { label: 'W realizacji', color: TONE.success },
  on_hold: { label: 'Wstrzymany', color: TONE.warning },
  completed: { label: 'Zakończony', color: TONE.neutral },
  cancelled: { label: 'Anulowany', color: TONE.danger },
}

function Budget({ p }: { p: Project }) {
  if (!p.budget_minutes) return <Text size="sm">{fmtMin(p.total_minutes)} (bez budżetu godzin)</Text>
  const pct = p.budget_percent ?? 0
  return (
    <Stack gap={2}>
      <Text size="sm">
        {fmtMin(p.total_minutes)} z {fmtMin(p.budget_minutes)} ({pct}%){p.approved_minutes !== p.total_minutes &&
          ` · zatwierdzone ${fmtMin(p.approved_minutes)}`}
      </Text>
      <Progress value={Math.min(pct, 100)} color={pct >= 100 ? TONE.danger : pct >= 80 ? TONE.warning : TONE.success} size="sm" />
    </Stack>
  )
}

/** Projekty: godziny z kart względem budżetu godzinowego, zadania (etap 6a). */
export default function Projects() {
  const { data: me } = useMe()
  const nav = useNavigate()
  const q = useQuery({ queryKey: ['projects'], queryFn: () => api<Project[]>('/projects') })
  const [creating, setCreating] = useState(false)
  return (
    <Stack maw={900}>
      <Group justify="space-between">
        <Title order={2}>Projekty</Title>
        {can(me, 'project.manage') && <Button onClick={() => setCreating(true)}>Nowy projekt</Button>}
      </Group>
      {q.isLoading && <Loader />}
      {q.data?.length === 0 && <Text c="dimmed">Brak projektów.</Text>}
      <SimpleGrid cols={{ base: 1, sm: 2 }}>
        {q.data?.map((p) => (
          <Card key={p.id} withBorder component={Link} to={`/projekty/${p.id}`}>
            <Group justify="space-between" wrap="nowrap" mb={4}>
              <Text fw={600} truncate>
                {p.number ? `${p.number} · ` : ''}{p.name}
              </Text>
              <Badge variant="light" color={PROJECT_STATUS[p.status].color}>{PROJECT_STATUS[p.status].label}</Badge>
            </Group>
            {p.client_name && <Text size="sm" c="dimmed">{p.client_name}</Text>}
            <Budget p={p} />
            <Text size="xs" c="dimmed" mt={4}>
              Osób: {p.members_count}{p.manager_name ? ` · kierownik: ${p.manager_name}` : ''}
            </Text>
          </Card>
        ))}
      </SimpleGrid>
      {creating && <ProjectModal onClose={() => setCreating(false)} onSaved={(p) => nav(`/projekty/${p.id}`)} />}
    </Stack>
  )
}

export function ProjectDetail() {
  const { id } = useParams()
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ['project', id], queryFn: () => api<Project>(`/projects/${id}`), retry: false })
  const employees = useQuery({
    queryKey: ['employees', 'active'],
    queryFn: () => api<EmployeeListItem[]>('/employees?status=active'),
    enabled: !!q.data?.can_manage,
  })
  const [editing, setEditing] = useState(false)
  const [pick, setPick] = useState<string | null>(null)
  if (q.isLoading) return <Loader />
  if (!q.data) return <Alert color={TONE.danger}>Nie znaleziono projektu</Alert>
  const p = q.data
  const refresh = (data: Project) => {
    qc.setQueryData(['project', id], data)
    qc.invalidateQueries({ queryKey: ['projects'] })
  }
  const member = async (method: 'POST' | 'DELETE', employeeId: number) => {
    try {
      refresh(await api<Project>(method === 'POST' ? `/projects/${p.id}/members` : `/projects/${p.id}/members/${employeeId}`,
        { method, body: method === 'POST' ? { employee_id: employeeId } : undefined }))
      setPick(null)
    } catch (e) {
      notifyError(e)
    }
  }
  const inProject = new Set(p.members?.map((m) => m.employee_id))
  return (
    <Stack maw={760}>
      <Anchor component={Link} to="/projekty" size="sm">← Projekty</Anchor>
      <Group justify="space-between" wrap="nowrap">
        <div>
          <Title order={2}>{p.name}</Title>
          <Text c="dimmed">{[p.number, p.client_name, p.location].filter(Boolean).join(' · ')}</Text>
          {p.estimate && (
            <Text size="sm">Zlecenie z Wycen: <Anchor href={`/projekty/${p.estimate.id}`}>{p.estimate.number ? `${p.estimate.number} · ` : ''}{p.estimate.name}</Anchor></Text>
          )}
        </div>
        <Badge color={PROJECT_STATUS[p.status].color}>{PROJECT_STATUS[p.status].label}</Badge>
      </Group>
      {p.estimate_missing && (
        <Alert color={TONE.warning} title="Zlecenie z Wycen zostało usunięte">
          To zlecenie jest w koszu albo zostało usunięte w Wycenach, a projekt nadal przyjmuje godziny. Przywróć zlecenie
          w Wycenach albo zamknij ten projekt.
        </Alert>
      )}
      <Card withBorder>
        <Stack gap="xs">
          <Budget p={p} />
          <Text size="sm">
            {[p.start_date || p.end_date ? `Termin: ${p.start_date ? fmtDate(p.start_date) : '…'} – ${p.end_date ? fmtDate(p.end_date) : '…'}` : null, p.manager_name ? `kierownik: ${p.manager_name}` : null].filter(Boolean).join(' · ') || 'Bez terminu i kierownika'}
          </Text>
          {p.notes && <Text size="sm">{p.notes}</Text>}
          {p.can_manage && <Group><Button size="xs" variant="light" onClick={() => setEditing(true)}>Edytuj</Button></Group>}
        </Stack>
      </Card>
      <Card withBorder>
        <Text fw={600} mb="xs">Zespół projektu</Text>
        <Stack gap={6}>
          {p.members?.length === 0 && <Text size="sm" c="dimmed">Dodaj osoby, które będą wpisywać czas na ten projekt.</Text>}
          {p.members?.map((m) => (
            <Group key={m.employee_id} justify="space-between">
              <Text size="sm">{m.name}</Text>
              <Group gap="xs">
                {m.minutes !== null && <Text size="sm">{fmtMin(m.minutes)}</Text>}
                {p.can_manage && (
                  <Button size="compact-xs" variant="subtle" color={TONE.danger} onClick={() => member('DELETE', m.employee_id)}>Usuń</Button>
                )}
              </Group>
            </Group>
          ))}
          {p.can_manage && (
            <Group gap="xs" mt="xs" wrap="nowrap">
              <Select style={{ flex: 1 }} size="sm" searchable placeholder="Dodaj pracownika" value={pick} onChange={setPick}
                      data={(employees.data ?? []).filter((e) => !inProject.has(e.id))
                        .map((e) => ({ value: String(e.id), label: `${e.last_name} ${e.first_name}` }))} />
              <Button size="sm" disabled={!pick} onClick={() => member('POST', Number(pick))}>Dodaj</Button>
            </Group>
          )}
        </Stack>
      </Card>
      <ProjectTasks projectId={p.id} members={p.members ?? []} canManage={p.can_manage} />
      {editing && <ProjectModal project={p} onClose={() => setEditing(false)} onSaved={refresh} />}
    </Stack>
  )
}

function ProjectModal({ project, onClose, onSaved }: { project?: Project; onClose: () => void; onSaved: (p: Project) => void }) {
  const [f, setF] = useState({
    number: project?.number ?? '',
    name: project?.name ?? '',
    client_name: project?.client_name ?? '',
    location: project?.location ?? '',
    start_date: project?.start_date ?? '',
    end_date: project?.end_date ?? '',
    status: project?.status ?? 'active',
    budget_h: project?.budget_minutes ? project.budget_minutes / 60 : ('' as number | ''),
    notes: project?.notes ?? '',
    estimate_project_id: (project?.estimate_project_id ?? null) as number | null,
  })
  const [busy, setBusy] = useState(false)
  const jobs = useQuery({ queryKey: ['estimate-jobs'], queryFn: () => api<{ enabled: boolean; items: EstimateJob[] }>('/projects/estimate-jobs') })
  const jobItems = [...(jobs.data?.items ?? [])]
  if (project?.estimate && !jobItems.some((j) => j.id === project.estimate!.id)) jobItems.push(project.estimate)
  const pickJob = (v: string | null) => {
    const j = jobItems.find((x) => String(x.id) === v)
    if (!j) return setF({ ...f, estimate_project_id: null })
    // puste pola uzupełniamy ze zlecenia, wpisanych nie nadpisujemy
    setF({
      ...f, estimate_project_id: j.id, name: f.name || j.name, number: f.number || j.number || '',
      client_name: f.client_name || j.client_name || '', location: f.location || j.address || '',
    })
  }
  const save = async () => {
    setBusy(true)
    try {
      const body = {
        number: f.number || null, name: f.name, client_name: f.client_name || null, location: f.location || null,
        start_date: f.start_date || null, end_date: f.end_date || null, status: f.status,
        budget_minutes: f.budget_h === '' ? null : Math.round(Number(f.budget_h) * 60), notes: f.notes || null,
        manager_user_id: project?.manager_user_id ?? null, estimate_project_id: f.estimate_project_id,
      }
      const p = await api<Project>(project ? `/projects/${project.id}` : '/projects', { method: project ? 'PUT' : 'POST', body })
      notifyOk('Zapisano projekt')
      onSaved(p)
      onClose()
    } catch (e) {
      notifyError(e)
    } finally {
      setBusy(false)
    }
  }
  const t = (k: keyof typeof f) => ({ value: String(f[k] ?? ''), onChange: (e: { currentTarget: { value: string } }) => setF({ ...f, [k]: e.currentTarget.value }) })
  return (
    <Modal opened onClose={onClose} title={project ? 'Edycja projektu' : 'Nowy projekt'}>
      <Stack gap="xs">
        {jobs.data?.enabled && (
          <Select label="Zlecenie z Wycen" description="Klient, adres i numer zostaną wzięte ze zlecenia" searchable clearable
                  placeholder="Bez zlecenia" nothingFoundMessage="Brak zleceń" value={f.estimate_project_id ? String(f.estimate_project_id) : null}
                  onChange={pickJob}
                  data={jobItems.map((j) => ({ value: String(j.id), label: [j.number, j.name, j.client_name].filter(Boolean).join(' · ') }))} />
        )}
        <Group grow>
          <TextInput label="Numer" {...t('number')} />
          <Select label="Status" value={f.status} allowDeselect={false} onChange={(v) => setF({ ...f, status: v || 'active' })}
                  data={Object.entries(PROJECT_STATUS).map(([value, s]) => ({ value, label: s.label }))} />
        </Group>
        <TextInput label="Nazwa" required {...t('name')} />
        <TextInput label="Klient" {...t('client_name')} />
        <TextInput label="Miejsce" {...t('location')} />
        <Group grow>
          <TextInput type="date" label="Początek" {...t('start_date')} />
          <TextInput type="date" label="Koniec" {...t('end_date')} />
        </Group>
        <NumberInput label="Budżet godzin" min={0} step={10} allowNegative={false} clampBehavior="strict" value={f.budget_h} onChange={(v) => setF({ ...f, budget_h: v === '' ? '' : Number(v) })} />
        <Textarea label="Uwagi" autosize minRows={1} {...t('notes')} />
        {f.start_date && f.end_date && f.end_date < f.start_date && (
          <Text size="sm" c={TONE.danger}>Data zakończenia nie może być wcześniejsza niż data rozpoczęcia.</Text>
        )}
        <Button loading={busy} disabled={!f.name.trim() || (!!f.start_date && !!f.end_date && f.end_date < f.start_date)} onClick={save}>Zapisz</Button>
      </Stack>
    </Modal>
  )
}
