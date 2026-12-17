// Szkic karty czasu w localStorage: zmiany nie giną przy braku sieci ani po wygaśnięciu sesji (B17, R2 16).
import type { Rows } from './timesheet'

export type CardDraft = { rows: Rows; comment: string; version: number; at: string }

const key = (monday: string) => `czas-karta-szkic:${monday}`

export function saveDraft(monday: string, d: CardDraft): void {
  try {
    localStorage.setItem(key(monday), JSON.stringify(d))
  } catch {
    /* brak miejsca albo tryb prywatny – szkic jest tylko dodatkiem */
  }
}

export function loadDraft(monday: string): CardDraft | null {
  try {
    const raw = localStorage.getItem(key(monday))
    if (!raw) return null
    const d = JSON.parse(raw)
    return d && typeof d === 'object' && d.rows ? (d as CardDraft) : null
  } catch {
    return null
  }
}

export function clearDraft(monday: string): void {
  try {
    localStorage.removeItem(key(monday))
  } catch {
    /* jw. */
  }
}
