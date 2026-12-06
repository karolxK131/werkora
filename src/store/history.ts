import { applyPatches, enablePatches, produceWithPatches, type Draft, type Patch } from 'immer'

enablePatches()

export interface HistoryEntry {
  label: string
  patches: Patch[]
  inverse: Patch[]
  /** klucz scalania kolejnych drobnych zmian (np. wpisywanie w pole) */
  mergeKey?: string
  at: number
}

export interface History {
  past: HistoryEntry[]
  future: HistoryEntry[]
}

export const MAX_HISTORY = 500
export const MERGE_WINDOW_MS = 1500

export const emptyHistory = (): History => ({ past: [], future: [] })

/**
 * Wykonuje zmianę stanu jako jedną pozycję historii. Zwraca nowy stan i historię.
 * Jeśli recipe nic nie zmieni, historia pozostaje bez zmian.
 */
export function execute<T>(state: T, history: History, label: string, recipe: (draft: Draft<T>) => void, mergeKey?: string, now = Date.now()): { state: T; history: History; changed: boolean } {
  const [next, patches, inverse] = produceWithPatches(state, recipe)
  if (patches.length === 0) return { state, history, changed: false }
  const last = history.past[history.past.length - 1]
  if (mergeKey && last && last.mergeKey === mergeKey && now - last.at < MERGE_WINDOW_MS) {
    const merged: HistoryEntry = { label, patches: [...last.patches, ...patches], inverse: [...inverse, ...last.inverse], mergeKey, at: now }
    return { state: next, history: { past: [...history.past.slice(0, -1), merged], future: [] }, changed: true }
  }
  const entry: HistoryEntry = { label, patches, inverse, mergeKey, at: now }
  const past = [...history.past, entry]
  if (past.length > MAX_HISTORY) past.shift()
  return { state: next, history: { past, future: [] }, changed: true }
}

export function undo<T>(state: T, history: History): { state: T; history: History; entry?: HistoryEntry } {
  const entry = history.past[history.past.length - 1]
  if (!entry) return { state, history }
  return { state: applyPatches(state as object, entry.inverse) as T, history: { past: history.past.slice(0, -1), future: [entry, ...history.future] }, entry }
}

export function redo<T>(state: T, history: History): { state: T; history: History; entry?: HistoryEntry } {
  const entry = history.future[0]
  if (!entry) return { state, history }
  return { state: applyPatches(state as object, entry.patches) as T, history: { past: [...history.past, { ...entry, mergeKey: undefined }], future: history.future.slice(1) }, entry }
}
