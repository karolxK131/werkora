/**
 * Zadania po MVP (etap 6b): tablica Kanban z przeciąganiem i kalendarz terminów.
 * Przeciąganie działa myszą (komputer). Na telefonie status zmienia się w karcie zadania.
 */
import { ActionIcon, Badge, Button, Card, Group, Loader, SimpleGrid, Stack, Text, UnstyledButton } from '@mantine/core'
import { useMediaQuery } from '@mantine/hooks'
import { IconChevronLeft, IconChevronRight } from '@tabler/icons-react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import dayjs from 'dayjs'
import { useState, type DragEvent } from 'react'
import { api, fmtDate, notifyError } from '../api'
import { BOARD_STATUSES, PRIORITY, TASK_STATUS, byPosition, monthGrid, moveTarget, type Task } from '../tasks'
import { TONE } from '../theme'

// ---------------- Kanban ----------------

function BoardCard({ t, onOpen, onDragStart, onDropBefore }: {
  t: Task
  onOpen: () => void
  onDragStart: (e: DragEvent) => void
  onDropBefore: (e: DragEvent) => void
}) {
  return (
    // Karta otwiera się też z klawiatury (Tab + Enter/Spacja) – wcześniej była dostępna tylko myszą.
    <Card withBorder padding="xs" shadow="xs" onClick={onOpen} data-testid="board-card" className="board-card"
          role="button" tabIndex={0} aria-label={`${t.title} – otwórz zadanie`}
          onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onOpen() } }}
          draggable={t.can_change_status} onDragStart={onDragStart}
          onDragOver={(e) => e.preventDefault()} onDrop={onDropBefore}>
      <Text size="sm" fw={500} lineClamp={2}>{t.title}</Text>
      <Group gap={6} mt={4}>
        {t.priority !== 'normal' && (
          <Badge size="xs" variant="outline" color={PRIORITY[t.priority].color}>{PRIORITY[t.priority].label}</Badge>
        )}
        {t.due_date && (
          <Text size="xs" c={t.overdue ? TONE.danger : 'dimmed'} fw={t.overdue ? 600 : undefined}>
            {fmtDate(t.due_date)}{t.overdue ? ' · po terminie' : ''}
          </Text>
        )}
        <Text size="xs" c="dimmed">{t.assignee_name ?? 'bez wykonawcy'}</Text>
      </Group>
    </Card>
  )
}

/** Tablica Kanban projektu: kolumny statusów (bez anulowanych), kolejność z przeciągania. */
export function TaskBoard({ projectId, onOpen }: { projectId: number; onOpen: (id: number) => void }) {
  const qc = useQueryClient()
  const key = ['tasks', 'project', projectId, 'all']
  const q = useQuery({ queryKey: key, queryFn: () => api<Task[]>(`/projects/${projectId}/tasks`) })
  const [dragged, setDragged] = useState<number | null>(null)
  const [over, setOver] = useState<string | null>(null)
  if (q.isLoading) return <Loader size="sm" />
  const tasks = q.data ?? []

  const drop = async (e: DragEvent, status: string, beforeId: number | null) => {
    e.preventDefault()
    e.stopPropagation()
    setOver(null)
    const id = dragged ?? Number(e.dataTransfer.getData('text/plain'))
    setDragged(null)
    const t = tasks.find((x) => x.id === id)
    if (!t || beforeId === id) return
    const target = moveTarget(tasks, status, beforeId, id)
    // od razu na tablicy, potem dane z serwera
    const column = tasks.filter((x) => x.status === status && x.id !== id).sort(byPosition)
    column.splice(target.position, 0, { ...t, status })
    const pos = new Map(column.map((x, i) => [x.id, i]))
    qc.setQueryData<Task[]>(key, tasks.map((x) => (x.id === id ? { ...x, status, position: pos.get(id)! }
      : pos.has(x.id) ? { ...x, position: pos.get(x.id)! } : x)))
    try {
      await api(`/tasks/${id}/move`, { method: 'POST', body: target })
    } catch (err) {
      notifyError(err)
    }
    qc.invalidateQueries({ queryKey: ['tasks'] })
  }

  return (
    <SimpleGrid cols={{ base: 1, sm: 2, md: 4 }} spacing="xs">
        {BOARD_STATUSES.map((status) => {
          const col = tasks.filter((t) => t.status === status).sort(byPosition)
          return (
            <Card key={status} padding="xs" className="board-column" data-over={over === status || undefined}
                  data-testid={`column-${status}`} aria-label={`${TASK_STATUS[status].label}: ${col.length}`} component="section"
                  onDragOver={(e) => { e.preventDefault(); setOver(status) }}
                  onDragLeave={() => setOver(null)}
                  onDrop={(e) => drop(e, status, null)}>
              <Group justify="space-between" mb="xs">
                <Badge color={TASK_STATUS[status].color}>{TASK_STATUS[status].label}</Badge>
                <Text size="xs" c="dimmed" aria-hidden>{col.length}</Text>
              </Group>
              <Stack gap={6} mih={60}>
                {col.map((t) => (
                  <BoardCard key={t.id} t={t} onOpen={() => onOpen(t.id)}
                             onDragStart={(e) => { setDragged(t.id); e.dataTransfer.setData('text/plain', String(t.id)) }}
                             onDropBefore={(e) => drop(e, status, t.id)} />
                ))}
                {col.length === 0 && (
                  <Text size="xs" c="dimmed" ta="center" py="md">
                    {dragged !== null ? 'Upuść tutaj' : 'Brak zadań'}
                  </Text>
                )}
              </Stack>
            </Card>
          )
        })}
    </SimpleGrid>
  )
}

// ---------------- Kalendarz ----------------

const WEEKDAYS = ['pn', 'wt', 'śr', 'cz', 'pt', 'so', 'nd']
const MONTHS = ['styczeń', 'luty', 'marzec', 'kwiecień', 'maj', 'czerwiec', 'lipiec', 'sierpień', 'wrzesień',
  'październik', 'listopad', 'grudzień']

function CalendarItem({ t, onOpen, showProject }: { t: Task; onOpen: () => void; showProject?: boolean }) {
  const s = TASK_STATUS[t.status]
  return (
    <UnstyledButton onClick={onOpen} data-testid="calendar-item" w="100%">
      <Text size="xs" truncate c={t.overdue ? TONE.danger : undefined} td={t.status === 'done' ? 'line-through' : undefined}
            style={{ borderLeft: `3px solid var(--mantine-color-${s.color}-5)`, paddingLeft: 4 }}>
        {showProject && t.project_number ? `${t.project_number}: ` : ''}{t.title}
      </Text>
    </UnstyledButton>
  )
}

/** Kalendarz terminów zadań: projekt (projectId) albo moje zadania (mine). */
export function TaskCalendar({ projectId, mine, onOpen }: { projectId?: number; mine?: boolean; onOpen: (t: Task) => void }) {
  const [month, setMonth] = useState(dayjs().format('YYYY-MM'))
  const wide = useMediaQuery('(min-width: 48em)')
  const days = monthGrid(month)
  const params = new URLSearchParams({ date_from: days[0], date_to: days[days.length - 1] })
  if (projectId) params.set('project_id', String(projectId))
  if (mine) params.set('mine', 'true')
  const q = useQuery({ queryKey: ['tasks', 'calendar', params.toString()], queryFn: () => api<Task[]>(`/tasks/calendar?${params}`) })
  const byDay = new Map<string, Task[]>()
  for (const t of q.data ?? []) byDay.set(t.due_date!, [...(byDay.get(t.due_date!) ?? []), t])
  const today = dayjs().format('YYYY-MM-DD')
  const m = dayjs(`${month}-01`)
  const shift = (n: number) => setMonth(m.add(n, 'month').format('YYYY-MM'))

  return (
    <Stack gap="xs">
      <Group gap="xs">
        <ActionIcon variant="subtle" aria-label="Poprzedni miesiąc" onClick={() => shift(-1)}><IconChevronLeft size={18} /></ActionIcon>
        <Text fw={600} w={150} ta="center">{MONTHS[m.month()]} {m.year()}</Text>
        <ActionIcon variant="subtle" aria-label="Następny miesiąc" onClick={() => shift(1)}><IconChevronRight size={18} /></ActionIcon>
        {month !== dayjs().format('YYYY-MM') && (
          <Button size="compact-sm" variant="default" onClick={() => setMonth(dayjs().format('YYYY-MM'))}>Dziś</Button>
        )}
        {q.isFetching && <Loader size="xs" />}
      </Group>
      {wide ? (
        <SimpleGrid cols={7} spacing={4} verticalSpacing={4}>
          {WEEKDAYS.map((d) => <Text key={d} size="xs" c="dimmed" ta="center">{d}</Text>)}
          {days.map((d) => (
            <Card key={d} withBorder padding={4} mih={84} className="calendar-day"
                  data-today={d === today || undefined} data-weekend={dayjs(d).day() % 6 === 0 || undefined}
                  aria-current={d === today ? 'date' : undefined}
                  style={{ opacity: d.startsWith(month) ? 1 : 0.45 }}>
              <Text size="xs" c={d === today ? undefined : 'dimmed'} fw={d === today ? 700 : undefined} ta="right">
                {Number(d.slice(8))}
              </Text>
              <Stack gap={2}>
                {(byDay.get(d) ?? []).map((t) => <CalendarItem key={t.id} t={t} showProject={!projectId} onOpen={() => onOpen(t)} />)}
              </Stack>
            </Card>
          ))}
        </SimpleGrid>
      ) : (
        <Stack gap="xs">
          {days.filter((d) => d.startsWith(month) && byDay.has(d)).map((d) => (
            <div key={d}>
              <Text size="sm" fw={600} c={d === today ? TONE.accent : undefined}>{fmtDate(d)}{d === today ? ' · dziś' : ''}</Text>
              <Stack gap={2} pl="xs">
                {byDay.get(d)!.map((t) => <CalendarItem key={t.id} t={t} showProject={!projectId} onOpen={() => onOpen(t)} />)}
              </Stack>
            </div>
          ))}
          {!q.isLoading && !days.some((d) => d.startsWith(month) && byDay.has(d)) && (
            <Text size="sm" c="dimmed">Brak zadań z terminem w tym miesiącu.</Text>
          )}
        </Stack>
      )}
    </Stack>
  )
}
