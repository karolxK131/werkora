import { getEditorStore, type LoadedSource } from '../store/editor'
import { openPdf } from '../pdf/pdfjs'
import { packPlaner, unpackPlaner } from './planerFormat'
import { pickSaveHandle, safeFileName, writeHandle, downloadBytes, type FileSystemFileHandleLike } from './download'
import { clearAutosave, writeAutosave } from './autosave'
import type { Id, Project } from '../model/types'
import { createProject } from '../model/factory'

const st = () => getEditorStore().getState()
let fileHandle: FileSystemFileHandleLike | null = null

export function currentPlanerBytes(): Uint8Array {
  const s = st()
  return packPlaner({ project: s.project, sources: Object.fromEntries(Object.entries(s.sources).map(([id, x]) => [id, x.bytes])), versions: s.versionData })
}

async function loadSources(project: Project, bytes: Record<Id, Uint8Array>): Promise<Record<Id, LoadedSource>> {
  const out: Record<Id, LoadedSource> = {}
  for (const src of project.sources) out[src.id] = { bytes: bytes[src.id]!, pdf: await openPdf(bytes[src.id]!) }
  return out
}

/** Otwiera projekt z bajtów pliku .planer. */
export async function openProjectBytes(name: string, bytes: Uint8Array, opts: { keepHandle?: boolean; dirty?: boolean } = {}): Promise<void> {
  const c = await unpackPlaner(bytes)
  const sources = await loadSources(c.project, c.sources)
  st().replaceProject(c.project, sources, c.versions)
  if (!opts.keepHandle) fileHandle = null
  if (opts.dirty) getEditorStore().setState({ dirty: true })
  st().setStatus(`Otwarto projekt ${name}`)
}

export async function openProjectFile(name: string, bytes: Uint8Array): Promise<void> {
  await openProjectBytes(name, bytes)
}

export function newProject() {
  st().replaceProject(createProject(), {}, {})
  fileHandle = null
  void clearAutosave()
}

/** Zapis projektu. Ctrl+S zapisuje do tego samego pliku (jeśli przeglądarka na to pozwala). */
export async function saveProject(saveAs = false): Promise<boolean> {
  // Werkora (faza 5): Zapisz = serwer firmy (z kolejką offline); Zapisz jako = plik na dysku jak dotąd
  if (import.meta.env.VITE_WERKORA === '1' && !saveAs) return (await import('../werkora/planSync')).saveToServer()
  const s = st()
  const bytes = currentPlanerBytes()
  const name = `${safeFileName(s.project.name)}.planer`
  try {
    if (!fileHandle || saveAs) {
      const h = await pickSaveHandle(name, 'Projekt Planer Instalacji', '.planer', 'application/x-planer')
      if (h) fileHandle = h
    }
  } catch (e) {
    if ((e as Error).name === 'AbortError') return false
  }
  if (fileHandle) await writeHandle(fileHandle, bytes)
  else downloadBytes(name, bytes, 'application/x-planer')
  getEditorStore().setState({ dirty: false })
  s.setStatus(`Zapisano projekt ${fileHandle?.name ?? name}`)
  void writeAutosave({ savedAt: new Date().toISOString(), name: s.project.name, data: bytes })
  return true
}

let timer: ReturnType<typeof setTimeout> | null = null
/** Autozapis kilka sekund po ostatniej zmianie. */
export function startAutosave(delayMs = 3000) {
  return getEditorStore().subscribe((s, prev) => {
    if (s.project === prev.project || s.project.sources.length === 0) return
    if (timer) clearTimeout(timer)
    timer = setTimeout(() => {
      try {
        void writeAutosave({ savedAt: new Date().toISOString(), name: st().project.name, data: currentPlanerBytes() })
      } catch (e) {
        console.warn('Autozapis nie powiódł się', e)
      }
    }, delayMs)
  })
}
