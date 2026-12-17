// Autozapis do IndexedDB – chroni przed utratą pracy (zamknięta karta, awaria).
const DB = 'planer-instalacji'
const STORE = 'autosave'
const KEY = 'current'
// Kolejka zapisów do wysłania na serwer (Werkora): osobny rekord na każdy plan, niezależny od autozapisu
const OUTBOX = 'outbox'

export interface AutosaveRecord {
  savedAt: string
  name: string
  data: Uint8Array
}

function open(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB, 2)
    req.onupgradeneeded = () => {
      const db = req.result
      if (!db.objectStoreNames.contains(STORE)) db.createObjectStore(STORE)
      if (!db.objectStoreNames.contains(OUTBOX)) db.createObjectStore(OUTBOX)
    }
    req.onsuccess = () => resolve(req.result)
    req.onerror = () => reject(req.error)
  })
}

async function tx<T>(mode: IDBTransactionMode, fn: (s: IDBObjectStore) => IDBRequest<T>, store: string = STORE): Promise<T> {
  const db = await open()
  return new Promise<T>((resolve, reject) => {
    const t = db.transaction(store, mode)
    const r = fn(t.objectStore(store))
    t.oncomplete = () => {
      db.close()
      resolve(r.result)
    }
    t.onerror = () => reject(t.error)
  })
}

export async function writeAutosave(rec: AutosaveRecord): Promise<void> {
  await tx('readwrite', (s) => s.put(rec, KEY))
}

export async function readAutosave(): Promise<AutosaveRecord | undefined> {
  try {
    return await tx<AutosaveRecord | undefined>('readonly', (s) => s.get(KEY))
  } catch {
    return undefined
  }
}

export async function clearAutosave(): Promise<void> {
  await tx('readwrite', (s) => s.delete(KEY))
}

/** Zaległy zapis planu na serwer (po id projektu). */
export interface OutboxRecord {
  projectId: string
  uid: string
  name: string
  savedAt: string
  data: Uint8Array
}

export async function putOutbox(rec: OutboxRecord): Promise<void> {
  await tx('readwrite', (s) => s.put(rec, rec.projectId), OUTBOX)
}

export async function listOutbox(): Promise<OutboxRecord[]> {
  try {
    return await tx<OutboxRecord[]>('readonly', (s) => s.getAll(), OUTBOX)
  } catch {
    return []
  }
}

export async function deleteOutbox(projectId: string): Promise<void> {
  await tx('readwrite', (s) => s.delete(projectId), OUTBOX)
}
