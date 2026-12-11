import { SCHEMA_VERSION, type Project } from './types'
import { DEFAULT_LAYERS, DEFAULT_NUMBERING, DEFAULT_SETTINGS } from './factory'

export class ProjectFormatError extends Error {}

/** Odczyt projektu z JSON z migracją starszych wersji schematu. */
export function migrateProject(raw: unknown): Project {
  if (!raw || typeof raw !== 'object') throw new ProjectFormatError('Uszkodzony plik projektu (brak danych).')
  const p = raw as Partial<Project> & { schemaVersion?: number }
  const v = p.schemaVersion ?? 0
  if (v > SCHEMA_VERSION) throw new ProjectFormatError(`Projekt zapisano w nowszej wersji programu (schemat ${v}). Zaktualizuj aplikację.`)
  if (!p.id || !p.pages || !p.elements) throw new ProjectFormatError('Uszkodzony plik projektu (brak wymaganych pól).')
  // v0 -> v1: uzupełnienie pól dodanych przed pierwszym wydaniem
  const out: Project = {
    schemaVersion: SCHEMA_VERSION,
    id: p.id,
    name: p.name ?? 'Projekt',
    createdAt: p.createdAt ?? new Date().toISOString(),
    updatedAt: p.updatedAt ?? new Date().toISOString(),
    sources: p.sources ?? [],
    pages: p.pages,
    pageOrder: p.pageOrder ?? Object.keys(p.pages),
    layers: p.layers?.length ? p.layers : structuredClone(DEFAULT_LAYERS),
    elements: p.elements,
    order: p.order ?? Object.keys(p.elements),
    circuits: p.circuits ?? [],
    rooms: p.rooms ?? [],
    parameterSets: p.parameterSets ?? [],
    numbering: p.numbering ?? structuredClone(DEFAULT_NUMBERING),
    // v1 -> v2: ustawienia projektu i warstwa pomieszczeń
    settings: { ...DEFAULT_SETTINGS, ...(p.settings ?? {}) },
    versions: p.versions ?? [],
  }
  for (const l of DEFAULT_LAYERS) if (!out.layers.some((x) => x.id === l.id)) out.layers.push({ ...l })
  // spójność: kolejność rysowania zawiera dokładnie istniejące elementy
  const ids = new Set(Object.keys(out.elements))
  out.order = [...new Set(out.order.filter((id) => ids.has(id)))]
  for (const id of ids) if (!out.order.includes(id)) out.order.push(id)
  return out
}
