import { strFromU8, strToU8, unzipSync, zipSync, type Zippable } from 'fflate'
import { migrateProject, ProjectFormatError } from '../model/migrate'
import type { Id, Project } from '../model/types'
import { sha256Hex } from './hash'

export const PLANER_FORMAT = 'planer-instalacji'
export const PLANER_FORMAT_VERSION = 1
export const APP_VERSION = '0.1.0'
/** nazwa załącznika z projektem w wyeksportowanym PDF */
export const PLANER_ATTACHMENT_NAME = 'projekt.planer'

export interface PlanerContents {
  project: Project
  /** oryginalne bajty PDF wg id źródła */
  sources: Record<Id, Uint8Array>
  /** zapisane wersje (pełne migawki projektu) wg id wersji */
  versions: Record<Id, Project>
}

/** Pakuje projekt do pliku .planer (ZIP). PDF-y są zapisywane bez kompresji i bez zmian. */
export function packPlaner(c: PlanerContents): Uint8Array {
  const files: Zippable = {
    'manifest.json': strToU8(JSON.stringify({ format: PLANER_FORMAT, formatVersion: PLANER_FORMAT_VERSION, appVersion: APP_VERSION, savedAt: new Date().toISOString() }, null, 2)),
    'project.json': strToU8(JSON.stringify(c.project)),
  }
  for (const src of c.project.sources) {
    const bytes = c.sources[src.id]
    if (!bytes) throw new Error(`Brak danych pliku źródłowego ${src.fileName}`)
    files[`sources/${src.sha256}.pdf`] = [bytes, { level: 0 }]
  }
  for (const v of c.project.versions) {
    const snap = c.versions[v.id]
    if (snap) files[`versions/${v.id}.json`] = strToU8(JSON.stringify(snap))
  }
  return zipSync(files, { level: 6 })
}

/** Rozpakowuje i weryfikuje plik .planer (sumy SHA-256 źródeł, wersja formatu, migracja schematu). */
export async function unpackPlaner(bytes: Uint8Array): Promise<PlanerContents> {
  let files: Record<string, Uint8Array>
  try {
    files = unzipSync(bytes)
  } catch {
    throw new ProjectFormatError('Plik nie jest poprawnym projektem .planer (uszkodzone archiwum).')
  }
  const manifestRaw = files['manifest.json']
  const projectRaw = files['project.json']
  if (!manifestRaw || !projectRaw) throw new ProjectFormatError('Plik nie jest projektem Planer Instalacji.')
  const manifest = JSON.parse(strFromU8(manifestRaw)) as { format?: string; formatVersion?: number }
  if (manifest.format !== PLANER_FORMAT) throw new ProjectFormatError('Nieznany format pliku projektu.')
  if ((manifest.formatVersion ?? 0) > PLANER_FORMAT_VERSION) throw new ProjectFormatError('Plik zapisano w nowszej wersji programu. Zaktualizuj aplikację.')
  const project = migrateProject(JSON.parse(strFromU8(projectRaw)))
  const sources: Record<Id, Uint8Array> = {}
  for (const src of project.sources) {
    const data = files[`sources/${src.sha256}.pdf`]
    if (!data) throw new ProjectFormatError(`W projekcie brakuje pliku źródłowego ${src.fileName}.`)
    const sha = await sha256Hex(data)
    if (sha !== src.sha256) throw new ProjectFormatError(`Plik źródłowy ${src.fileName} jest uszkodzony (niezgodna suma kontrolna).`)
    sources[src.id] = data
  }
  const versions: Record<Id, Project> = {}
  for (const v of project.versions) {
    const raw = files[`versions/${v.id}.json`]
    if (raw) versions[v.id] = migrateProject(JSON.parse(strFromU8(raw)))
  }
  return { project, sources, versions }
}

export function isZip(bytes: Uint8Array): boolean {
  return bytes[0] === 0x50 && bytes[1] === 0x4b
}
