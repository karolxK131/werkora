// Werkora – lista projektów Projektowania (menu „Projekty”): wybór zapisanego projektu albo nowy projekt.
//
// Projekty są zapisywane w przeglądarce (IndexedDB) automatycznie kilka sekund po każdej zmianie – tak jak
// dotychczasowy autozapis, ale osobno dla każdego projektu. Dane nie wychodzą z urządzenia (local-first, offline).
// Opis (nazwa, data, liczba stron) w osobnym magazynie, żeby lista nie wczytywała całych plików.
import { create } from 'zustand'
import { getEditorStore } from '../store/editor'
import { currentPlanerBytes, newProject, openProjectBytes } from '../io/projectFile'

const DB = 'werkora-projektowanie'
const META = 'meta'
const DATA = 'data'

export type ProjectMeta = { id: string; name: string; updatedAt: string; pages: number; elements: number }

function open(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB, 1)
    req.onupgradeneeded = () => {
      req.result.createObjectStore(META, { keyPath: 'id' })
      req.result.createObjectStore(DATA)
    }
    req.onsuccess = () => resolve(req.result)
    req.onerror = () => reject(req.error)
  })
}

async function run<T>(stores: string[], mode: IDBTransactionMode, fn: (t: IDBTransaction) => IDBRequest<T> | void): Promise<T | undefined> {
  const db = await open()
  return new Promise<T | undefined>((resolve, reject) => {
    const t = db.transaction(stores, mode)
    const r = fn(t)
    t.oncomplete = () => {
      db.close()
      resolve(r ? r.result : undefined)
    }
    t.onerror = () => reject(t.error)
  })
}

export async function listProjects(): Promise<ProjectMeta[]> {
  try {
    const all = (await run<ProjectMeta[]>([META], 'readonly', (t) => t.objectStore(META).getAll())) ?? []
    return all.sort((a, b) => b.updatedAt.localeCompare(a.updatedAt))
  } catch {
    return []
  }
}

/** Zapisuje bieżący projekt na liście (tylko projekt z rzutem – pusty „Nowy projekt” nie zaśmieca listy). */
export async function storeCurrent(): Promise<void> {
  const s = getEditorStore().getState()
  if (s.project.sources.length === 0) return
  const meta: ProjectMeta = {
    id: s.project.id,
    name: s.project.name,
    updatedAt: new Date().toISOString(),
    pages: s.project.pageOrder.length,
    elements: Object.keys(s.project.elements).length,
  }
  const bytes = currentPlanerBytes()
  await run([META, DATA], 'readwrite', (t) => {
    t.objectStore(META).put(meta)
    t.objectStore(DATA).put(bytes, meta.id)
  })
  await useProjects.getState().refresh()
}

export async function openStored(id: string): Promise<void> {
  await storeCurrent() // bieżąca praca najpierw trafia na listę
  const meta = useProjects.getState().list.find((p) => p.id === id)
  const bytes = await run<Uint8Array>([DATA], 'readonly', (t) => t.objectStore(DATA).get(id))
  if (!bytes) throw new Error('Nie znaleziono projektu na tym urządzeniu')
  await openProjectBytes(meta?.name ?? 'projekt', bytes)
}

export async function createNew(): Promise<void> {
  await storeCurrent()
  newProject()
}

export async function removeStored(id: string): Promise<void> {
  await run([META, DATA], 'readwrite', (t) => {
    t.objectStore(META).delete(id)
    t.objectStore(DATA).delete(id)
  })
  await useProjects.getState().refresh()
}

export const useProjects = create<{ list: ProjectMeta[]; loaded: boolean; refresh: () => Promise<void> }>((set) => ({
  list: [],
  loaded: false,
  refresh: async () => set({ list: await listProjects(), loaded: true }),
}))

let timer: ReturnType<typeof setTimeout> | null = null
/** Zapis na listę kilka sekund po każdej zmianie projektu (jak autozapis). */
export function startProjectLibrary(delayMs = 2500): () => void {
  void useProjects.getState().refresh()
  const unsub = getEditorStore().subscribe((s, prev) => {
    if (s.project === prev.project || s.project.sources.length === 0) return
    if (timer) clearTimeout(timer)
    timer = setTimeout(() => void storeCurrent().catch((e) => console.warn('Zapis projektu na liście nie powiódł się', e)), delayMs)
  })
  const flush = () => void storeCurrent().catch(() => undefined)
  window.addEventListener('pagehide', flush)
  return () => {
    unsub()
    window.removeEventListener('pagehide', flush)
  }
}
