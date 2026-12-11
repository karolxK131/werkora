// Autozapis do IndexedDB – chroni przed utratą pracy (zamknięta karta, awaria).
const DB = 'planer-instalacji'
const STORE = 'autosave'
const KEY = 'current'

export interface AutosaveRecord {
  savedAt: string
  name: string
  data: Uint8Array
}

function open(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB, 1)
    req.onupgradeneeded = () => req.result.createObjectStore(STORE)
    req.onsuccess = () => resolve(req.result)
    req.onerror = () => reject(req.error)
  })
}

async function tx<T>(mode: IDBTransactionMode, fn: (s: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  const db = await open()
  return new Promise<T>((resolve, reject) => {
    const t = db.transaction(STORE, mode)
    const r = fn(t.objectStore(STORE))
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
