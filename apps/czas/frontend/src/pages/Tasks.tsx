import {
  Anchor,
  Badge,
  Button,
  Card,
  Divider,
  Drawer,
  FileButton,
  Group,
  Loader,
  SegmentedControl,
  Select,
  Stack,
  Switch,
  Text,
  Textarea,
  TextInput,
  Title,
} from '@mantine/core'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useLocalStorage } from '@mantine/hooks'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api, fmtDate, fmtDateTime, notifyError, notifyOk } from '../api'
import { PRIORITY, TASK_STATUS, type Task, type TaskDetail } from '../tasks'
import { TaskBoard, TaskCalendar } from '../components/TaskViews'
import { ACCEPT } from '../components/Documents'
import { TONE } from '../theme'

export type { Task } from '../tasks'

function fmtSize(b: number) {
  return b < 1024 * 1024 ? `${Math.max(1, Math.round(b / 1024))} KB` : `${(b / 1024 / 1024).toFixed(1).replace('.', ',')} MB`
}

const FIELD_LABELS: Record<string, string> = {
  title: 'tytuł',
  description: 'opis',
  due_date: 'termin',
  priority: 'priorytet',
  status: 'status',
  assignee_employee_id: 'wykonawca',
}

function fmtValue(field: string, v: unknown): string {
  if (v === null || v === undefined || v === '') return '–'
  const s = String(v)
  if (field === 'status') return TASK_STATUS[s]?.label ?? s
  if (field === 'priority') return PRIORITY[s]?.label ?? s
  if (field === 'due_date') return fmtDate(s)
  if (field === 'description') return s.length > 40 ? `${s.slice(0, 40)}…` : s
  return s
}

function historyText(h: TaskDetail['history'][number]): string {
  if (h.action === 'create') return 'utworzył(a) zadanie'
  if (h.action === 'attach') return `dodał(a) plik ${h.changes.file}`
  if (h.action === 'detach') return `usunął(ęła) plik ${h.changes.file}`
  return Object.entries(h.changes)
    .map(([k, v]) => {
      const [from, to] = Array.isArray(v) ? v : [null, v]
      return `${FIELD_LABELS[k] ?? k}: ${fmtValue(k, from)} → ${fmtValue(k, to)}`
    })
    .join(', ')
}

function TaskRow({ t, showProject, onOpen }: { t: Task; showProject?: boolean; onOpen: () => void }) {
  return (
    <Card withBorder padding="sm" onClick={onOpen} style={{ cursor: 'pointer' }} data-testid="task-row">
      <Group justify="space-between" wrap="nowrap" gap="xs">
        <Text fw={500} truncate td={t.status === 'cancelled' ? 'line-through' : undefined}>{t.title}</Text>
        <Badge variant="light" color={TASK_STATUS[t.status].color} style={{ flexShrink: 0 }}>{TASK_STATUS[t.status].label}</Badge>
      </Group>
      <Group gap="xs" mt={4}>
        {showProject && <Text size="xs" c="dimmed">{t.project_number ? `${t.project_number} · ` : ''}{t.project_name}</Text>}
        {t.priority !== 'normal' && <Badge size="xs" variant="outline" color={PRIORITY[t.priority].color}>{PRIORITY[t.priority].label}</Badge>}
        {t.due_date && (
          <Text size="xs" c={t.overdue ? TONE.danger : 'dimmed'} fw={t.overdue ? 600 : undefined}>
            termin {fmtDate(t.due_date)}{t.overdue ? ' (po terminie)' : ''}
          </Text>
        )}
        {!showProject && <Text size="xs" c="dimmed">{t.assignee_name ?? 'bez wykonawcy'}</Text>}
        {t.comments_count > 0 && <Text size="xs" c="dimmed">komentarze: {t.comments_count}</Text>}
      </Group>
    </Card>
  )
}

type Member = { employee_id: number; name: string }

/** Zadania projektu – w szczegółach projektu: lista, tablica Kanban albo kalendarz terminów. */
export function ProjectTasks({ projectId, members, canManage }: { projectId: number; members: Member[]; canManage: boolean }) {
  // Wybrany widok (lista / tablica / kalendarz) zostaje po powrocie na stronę.
  const [view, setView] = useLocalStorage({ key: 'kadry-project-tasks-view', defaultValue: 'list' })
  const [filter, setFilter] = useState('open')
  const q = useQuery({
    queryKey: ['tasks', 'project', projectId, filter],
    queryFn: () => api<Task[]>(`/projects/${projectId}/tasks${filter === 'open' ? '?status=open' : ''}`),
    enabled: view === 'list',
  })
  const [open, setOpen] = useState<number | 'new' | null>(null)
  return (
    <Card withBorder>
      <Group justify="space-between" mb="xs">
        <Text fw={600}>Zadania</Text>
        <Group gap="xs">
          <SegmentedControl size="xs" value={view} onChange={setView}
                            data={[{ value: 'list', label: 'Lista' }, { value: 'board', label: 'Tablica' },
                              { value: 'calendar', label: 'Kalendarz' }]} />
          {view === 'list' && (
            <SegmentedControl size="xs" value={filter} onChange={setFilter}
                              data={[{ value: 'open', label: 'Otwarte' }, { value: 'all', label: 'Wszystkie' }]} />
          )}
          {canManage && <Button size="xs" onClick={() => setOpen('new')}>Nowe zadanie</Button>}
        </Group>
      </Group>
      {view === 'board' && <TaskBoard projectId={projectId} onOpen={setOpen} />}
      {view === 'calendar' && <TaskCalendar projectId={projectId} onOpen={(t) => setOpen(t.id)} />}
      {view === 'list' && (
        <>
          {q.isLoading && <Loader size="sm" />}
          <Stack gap="xs">
            {q.data?.length === 0 && <Text size="sm" c="dimmed">{filter === 'open' ? 'Brak otwartych zadań.' : 'Brak zadań.'}</Text>}
            {q.data?.map((t) => <TaskRow key={t.id} t={t} onOpen={() => setOpen(t.id)} />)}
          </Stack>
        </>
      )}
      {open !== null && (
        <TaskDrawer taskId={open === 'new' ? null : open} projectId={projectId} members={members} onClose={() => setOpen(null)} />
      )}
    </Card>
  )
}

/** Moje zadania – wszystkie projekty, w których jestem wykonawcą: lista albo kalendarz terminów. */
export default function MyTasks() {
  const [view, setView] = useLocalStorage({ key: 'kadry-my-tasks-view', defaultValue: 'list' })
  const [done, setDone] = useState(false)
  const q = useQuery({
    queryKey: ['tasks', 'mine', done],
    queryFn: () => api<Task[]>(`/me/tasks${done ? '?include_done=true' : ''}`),
    enabled: view === 'list',
  })
  const [open, setOpen] = useState<Task | null>(null)
  return (
    <Stack maw={view === 'calendar' ? 1100 : 760}>
      <Group justify="space-between">
        <Title order={2}>Moje zadania</Title>
        <Group gap="sm">
          <SegmentedControl size="xs" value={view} onChange={setView}
                            data={[{ value: 'list', label: 'Lista' }, { value: 'calendar', label: 'Kalendarz' }]} />
          {view === 'list' && <Switch label="Pokaż zakończone" checked={done} onChange={(e) => setDone(e.currentTarget.checked)} />}
        </Group>
      </Group>
      {view === 'calendar' ? (
        <TaskCalendar mine onOpen={setOpen} />
      ) : (
        <>
          {q.isLoading && <Loader />}
          {q.data?.length === 0 && <Text c="dimmed">Nie masz otwartych zadań.</Text>}
          <Stack gap="xs">
            {q.data?.map((t) => <TaskRow key={t.id} t={t} showProject onOpen={() => setOpen(t)} />)}
          </Stack>
        </>
      )}
      {open && <TaskDrawer taskId={open.id} projectId={open.project_id} members={[]} onClose={() => setOpen(null)} />}
    </Stack>
  )
}

const EMPTY = { title: '', description: '', due_date: '', priority: 'normal', status: 'todo', assignee: null as string | null }

function TaskDrawer({ taskId, projectId, members, onClose }: { taskId: number | null; projectId: number; members: Member[]; onClose: () => void }) {
  const qc = useQueryClient()
  const q = useQuery({
    queryKey: ['task', taskId],
    queryFn: () => api<TaskDetail>(`/tasks/${taskId}`),
    enabled: taskId !== null,
  })
  const t = q.data
  const [f, setF] = useState<typeof EMPTY | null>(taskId === null ? EMPTY : null)
  const [comment, setComment] = useState('')
  const [editingComment, setEditingComment] = useState<{ id: number; body: string } | null>(null)
  const [busy, setBusy] = useState(false)

  const apply = (d: TaskDetail) => {
    qc.setQueryData(['task', d.id], d)
    qc.invalidateQueries({ queryKey: ['tasks'] })
    qc.invalidateQueries({ queryKey: ['reminders'] })
  }
  const run = async (fn: () => Promise<TaskDetail | void>, ok?: string) => {
    setBusy(true)
    try {
      const d = await fn()
      if (d) apply(d)
      if (ok) notifyOk(ok)
      return true
    } catch (e) {
      notifyError(e)
      return false
    } finally {
      setBusy(false)
    }
  }
  const save = async () => {
    if (!f) return
    const body = {
      title: f.title, description: f.description || null, due_date: f.due_date || null, priority: f.priority,
      status: f.status, assignee_employee_id: f.assignee ? Number(f.assignee) : null,
    }
    const done = await run(() => api<TaskDetail>(taskId === null ? `/projects/${projectId}/tasks` : `/tasks/${taskId}`,
      { method: taskId === null ? 'POST' : 'PUT', body }), 'Zapisano zadanie')
    if (!done) return
    if (taskId === null) onClose()
    else setF(null)
  }
  const startEdit = () => t && setF({
    title: t.title, description: t.description ?? '', due_date: t.due_date ?? '', priority: t.priority, status: t.status,
    assignee: t.assignee_employee_id ? String(t.assignee_employee_id) : null,
  })
  const statusOptions = Object.entries(TASK_STATUS)
    .filter(([v]) => t?.can_edit || v !== 'cancelled' || t?.status === 'cancelled')
    .map(([value, s]) => ({ value, label: s.label }))

  return (
    <Drawer opened onClose={onClose} position="right" size="lg" title={taskId === null ? 'Nowe zadanie' : 'Zadanie'}>
      {taskId !== null && q.isLoading && <Loader />}
      {f ? (
        <Stack gap="xs">
          <TextInput label="Tytuł" required value={f.title} onChange={(e) => setF({ ...f, title: e.currentTarget.value })} />
          <Textarea label="Opis" autosize minRows={2} value={f.description} onChange={(e) => setF({ ...f, description: e.currentTarget.value })} />
          <Select label="Wykonawca" clearable placeholder="bez wykonawcy" value={f.assignee} onChange={(v) => setF({ ...f, assignee: v })}
                  data={members.map((m) => ({ value: String(m.employee_id), label: m.name }))}
                  description={members.length === 0 ? 'Najpierw dodaj osoby do zespołu projektu' : undefined} />
          <Group grow>
            <TextInput type="date" label="Termin" value={f.due_date} onChange={(e) => setF({ ...f, due_date: e.currentTarget.value })} />
            <Select label="Priorytet" allowDeselect={false} value={f.priority} onChange={(v) => setF({ ...f, priority: v || 'normal' })}
                    data={Object.entries(PRIORITY).map(([value, p]) => ({ value, label: p.label }))} />
          </Group>
          <Select label="Status" allowDeselect={false} value={f.status} onChange={(v) => setF({ ...f, status: v || 'todo' })}
                  data={Object.entries(TASK_STATUS).map(([value, s]) => ({ value, label: s.label }))} />
          <Group>
            <Button loading={busy} disabled={!f.title.trim()} onClick={save}>Zapisz</Button>
            <Button variant="default" onClick={() => (taskId === null ? onClose() : setF(null))}>Anuluj</Button>
          </Group>
        </Stack>
      ) : t ? (
        <Stack gap="sm">
          <div>
            <Title order={4}>{t.title}</Title>
            <Anchor component={Link} to={`/projekty/${t.project_id}`} size="sm" c="dimmed">
              {t.project_number ? `${t.project_number} · ` : ''}{t.project_name}
            </Anchor>
          </div>
          <Group gap="xs">
            <Badge color={PRIORITY[t.priority].color} variant="outline">Priorytet: {PRIORITY[t.priority].label}</Badge>
            {t.due_date && <Badge color={t.overdue ? TONE.danger : TONE.neutral} variant="light">Termin {fmtDate(t.due_date)}{t.overdue ? ' – po terminie' : ''}</Badge>}
          </Group>
          <Text size="sm">Wykonawca: {t.assignee_name ?? 'brak'}</Text>
          {t.description && <Text size="sm" style={{ whiteSpace: 'pre-wrap' }}>{t.description}</Text>}
          {t.can_change_status ? (
            <Select label="Status" allowDeselect={false} value={t.status} data={statusOptions} disabled={busy}
                    onChange={(v) => v && v !== t.status && run(() => api<TaskDetail>(`/tasks/${t.id}/status`, { method: 'POST', body: { status: v } }))} />
          ) : (
            <Group gap="xs"><Text size="sm">Status:</Text><Badge color={TASK_STATUS[t.status].color}>{TASK_STATUS[t.status].label}</Badge></Group>
          )}
          {t.can_edit && (
            <Group>
              <Button size="xs" variant="light" onClick={startEdit}>Edytuj</Button>
              <Button size="xs" variant="subtle" color={TONE.danger} loading={busy}
                      onClick={async () => (await run(() => api<void>(`/tasks/${t.id}`, { method: 'DELETE' }), 'Usunięto zadanie')) && onClose()}>
                Usuń
              </Button>
            </Group>
          )}
          <Divider label="Załączniki" labelPosition="left" />
          {t.attachments.map((a) => (
            <Group key={a.id} justify="space-between" gap="xs" wrap="nowrap" data-testid="attachment">
              <Anchor size="sm" href={`/api/v1/task-attachments/${a.id}/download`} truncate>
                {a.file_name}
              </Anchor>
              <Group gap={4} wrap="nowrap">
                <Text size="xs" c="dimmed">{fmtSize(a.file_size)} · {a.uploaded_by_name}</Text>
                {a.can_delete && (
                  <Button size="compact-xs" variant="subtle" color={TONE.danger}
                          onClick={() => run(() => api<TaskDetail>(`/task-attachments/${a.id}`, { method: 'DELETE' }))}>Usuń</Button>
                )}
              </Group>
            </Group>
          ))}
          <FileButton accept={ACCEPT} onChange={(file) => {
            if (!file) return
            const fd = new FormData()
            fd.append('file', file)
            run(() => api<TaskDetail>(`/tasks/${t.id}/attachments`, { method: 'POST', body: fd }), 'Dodano załącznik')
          }}>
            {(props) => <Button {...props} size="xs" variant="light" loading={busy} w="fit-content">Dodaj plik</Button>}
          </FileButton>
          <Divider label="Komentarze" labelPosition="left" />
          {t.comments.length === 0 && <Text size="sm" c="dimmed">Brak komentarzy.</Text>}
          {t.comments.map((c) => (
            <Card key={c.id} withBorder padding="xs">
              <Group justify="space-between" gap="xs">
                <Text size="xs" fw={600}>{c.author_name}</Text>
                <Text size="xs" c="dimmed">{fmtDateTime(c.created_at)}{c.edited_at ? ' (poprawiony)' : ''}</Text>
              </Group>
              {editingComment?.id === c.id ? (
                <Stack gap={4} mt={4}>
                  <Textarea autosize minRows={2} value={editingComment.body} onChange={(e) => setEditingComment({ id: c.id, body: e.currentTarget.value })} />
                  <Group gap="xs">
                    <Button size="compact-xs" disabled={!editingComment.body.trim()} loading={busy}
                            onClick={async () => (await run(() => api<TaskDetail>(`/task-comments/${c.id}`, { method: 'PUT', body: { body: editingComment.body } }))) && setEditingComment(null)}>
                      Zapisz
                    </Button>
                    <Button size="compact-xs" variant="default" onClick={() => setEditingComment(null)}>Anuluj</Button>
                  </Group>
                </Stack>
              ) : (
                <>
                  <Text size="sm" style={{ whiteSpace: 'pre-wrap' }}>{c.body}</Text>
                  {(c.can_edit || c.can_delete) && (
                    <Group gap={4} mt={2}>
                      {c.can_edit && <Button size="compact-xs" variant="subtle" onClick={() => setEditingComment({ id: c.id, body: c.body })}>Popraw</Button>}
                      {c.can_delete && (
                        <Button size="compact-xs" variant="subtle" color={TONE.danger}
                                onClick={() => run(() => api<TaskDetail>(`/task-comments/${c.id}`, { method: 'DELETE' }))}>Usuń</Button>
                      )}
                    </Group>
                  )}
                </>
              )}
            </Card>
          ))}
          <Textarea placeholder="Napisz komentarz…" autosize minRows={2} value={comment} onChange={(e) => setComment(e.currentTarget.value)} />
          <Group>
            <Button size="xs" disabled={!comment.trim()} loading={busy}
                    onClick={async () => (await run(() => api<TaskDetail>(`/tasks/${t.id}/comments`, { method: 'POST', body: { body: comment } }))) && setComment('')}>
              Dodaj komentarz
            </Button>
          </Group>
          <Divider label="Historia zmian" labelPosition="left" />
          <Stack gap={2}>
            {t.history.map((h, i) => (
              <Text key={i} size="xs" c="dimmed">
                {fmtDateTime(h.ts)} · {h.user_name ?? 'system'}: {historyText(h)}
              </Text>
            ))}
          </Stack>
        </Stack>
      ) : null}
    </Drawer>
  )
}
