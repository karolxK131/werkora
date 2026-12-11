import dayjs from 'dayjs'
import { TONE } from './theme'

/** Zadania: typy i etykiety wspólne dla listy, tablicy Kanban i kalendarza. */

export type Task = {
  id: number
  project_id: number
  project_name: string
  project_number: string | null
  title: string
  description: string | null
  due_date: string | null
  priority: string
  status: string
  position: number
  assignee_employee_id: number | null
  assignee_name: string | null
  created_by_name: string | null
  created_at: string
  completed_at: string | null
  comments_count: number
  overdue: boolean
  can_edit: boolean
  can_change_status: boolean
}

export type Comment = {
  id: number
  author_name: string | null
  body: string
  created_at: string
  edited_at: string | null
  can_edit: boolean
  can_delete: boolean
}

export type Attachment = {
  id: number
  file_name: string
  file_size: number
  uploaded_by_name: string | null
  created_at: string
  can_delete: boolean
}

export type TaskDetail = Task & {
  attachments: Attachment[]
  comments: Comment[]
  history: { ts: string; user_name: string | null; action: string; changes: Record<string, unknown> }[]
}

export const TASK_STATUS: Record<string, { label: string; color: string }> = {
  todo: { label: 'Do zrobienia', color: TONE.neutral },
  in_progress: { label: 'W toku', color: TONE.info },
  review: { label: 'Do sprawdzenia', color: TONE.review },
  done: { label: 'Zrobione', color: TONE.success },
  cancelled: { label: 'Anulowane', color: TONE.danger },
}

export const PRIORITY: Record<string, { label: string; color: string }> = {
  low: { label: 'Niski', color: TONE.neutral },
  normal: { label: 'Normalny', color: TONE.info },
  high: { label: 'Wysoki', color: TONE.warning },
  urgent: { label: 'Pilny', color: TONE.danger },
}

export const BOARD_STATUSES = ['todo', 'in_progress', 'review', 'done'] as const

export type Drop = { status: string; position: number }

export function moveTarget(tasks: Task[], status: string, beforeId: number | null, draggedId: number): Drop {
  const column = tasks.filter((t) => t.status === status && t.id !== draggedId)
  const i = beforeId === null ? -1 : column.findIndex((t) => t.id === beforeId)
  return { status, position: i < 0 ? column.length : i }
}

export function byPosition(a: Task, b: Task) {
  return a.position - b.position || a.id - b.id
}

/** Dni siatki miesiąca: od poniedziałku przed 1. dniem do niedzieli po ostatnim. */
export function monthGrid(month: string): string[] {
  const first = dayjs(`${month}-01`)
  const start = first.subtract((first.day() + 6) % 7, 'day')
  const last = first.endOf('month')
  const end = last.add((7 - last.day()) % 7, 'day')
  const out: string[] = []
  for (let d = start; !d.isAfter(end, 'day'); d = d.add(1, 'day')) out.push(d.format('YYYY-MM-DD'))
  return out
}
