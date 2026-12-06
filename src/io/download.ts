/** Zapis pliku: File System Access API (Chrome/Edge) z wyborem miejsca, w innych przeglądarkach – pobranie. */
interface FsWindow {
  showSaveFilePicker?: (o: unknown) => Promise<FileSystemFileHandleLike>
}
export interface FileSystemFileHandleLike {
  name: string
  createWritable(): Promise<{ write(d: Blob | Uint8Array): Promise<void>; close(): Promise<void> }>
}

export function downloadBytes(name: string, bytes: Uint8Array | string, mime: string) {
  const blob = new Blob([bytes as BlobPart], { type: mime })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = name
  a.style.display = 'none'
  document.body.appendChild(a)
  a.click()
  setTimeout(() => {
    URL.revokeObjectURL(url)
    a.remove()
  }, 1000)
}

export async function pickSaveHandle(suggestedName: string, description: string, ext: string, mime: string): Promise<FileSystemFileHandleLike | null> {
  const w = window as unknown as FsWindow
  if (!w.showSaveFilePicker || (window as unknown as { __planerNoFsApi?: boolean }).__planerNoFsApi) return null
  try {
    return await w.showSaveFilePicker({ suggestedName, types: [{ description, accept: { [mime]: [ext] } }] })
  } catch (e) {
    if ((e as Error).name === 'AbortError') throw e
    return null
  }
}

export async function writeHandle(h: FileSystemFileHandleLike, bytes: Uint8Array) {
  const w = await h.createWritable()
  await w.write(bytes)
  await w.close()
}

/** Zapisuje plik z wyborem miejsca (jeśli możliwe), inaczej pobiera. Zwraca false, gdy użytkownik anulował. */
export async function saveFile(name: string, bytes: Uint8Array | string, mime: string, ext: string, description: string): Promise<boolean> {
  const data = typeof bytes === 'string' ? new TextEncoder().encode(bytes) : bytes
  try {
    const h = await pickSaveHandle(name, description, ext, mime)
    if (h) {
      await writeHandle(h, data)
      return true
    }
  } catch (e) {
    if ((e as Error).name === 'AbortError') return false
  }
  downloadBytes(name, data, mime)
  return true
}

export function safeFileName(name: string): string {
  return name.replace(/[\\/:*?"<>|]+/g, '_').trim() || 'projekt'
}
