import { SCHEMA_VERSION, type Layer, type NumberingSettings, type Project, type ProjectSettings } from './types'

let counter = 0
export function newId(prefix = 'e'): string {
  counter = (counter + 1) % 1_000_000
  const rnd = typeof crypto !== 'undefined' && 'randomUUID' in crypto ? crypto.randomUUID().slice(0, 8) : Math.random().toString(36).slice(2, 10)
  return `${prefix}_${rnd}${counter.toString(36)}`
}

export const pageKey = (sourceId: string, index: number) => `${sourceId}:${index}`

export const DEFAULT_LAYERS: Layer[] = [
  { id: 'L-elektryka', name: 'Elektryka', visible: true, locked: false },
  { id: 'L-trasy', name: 'Trasy i połączenia', visible: true, locked: false },
  { id: 'L-pomocnicze', name: 'Pomocnicze', visible: true, locked: false },
  { id: 'L-opisy', name: 'Opisy i pomiary', visible: true, locked: false },
  { id: 'L-pomieszczenia', name: 'Pomieszczenia', visible: true, locked: false },
]

export const DEFAULT_SETTINGS: ProjectSettings = {
  routeHeightCm: 250,
  endReserveCm: 20,
  boardReserveCm: 100,
  cableWastePercent: 5,
  symbolScale: 1,
}

/** Werkora: domyślne ustawienia nowych projektów ze wspólnych ustawień (/ustawienia/projektowanie, ta sama domena). */
export const USER_DEFAULTS_KEY = 'werkora.plan.defaults'

export function userDefaultSettings(): Partial<ProjectSettings> {
  try {
    const raw = typeof localStorage === 'undefined' ? null : localStorage.getItem(USER_DEFAULTS_KEY)
    const v = raw ? (JSON.parse(raw) as Record<string, unknown>) : {}
    const out: Partial<ProjectSettings> = {}
    for (const k of Object.keys(DEFAULT_SETTINGS) as (keyof ProjectSettings)[])
      if (typeof v[k] === 'number' && Number.isFinite(v[k])) (out as Record<string, unknown>)[k] = v[k]
    if (typeof v.routeMethod === 'string' && ['plaster', 'conduit', 'ceiling', 'surface'].includes(v.routeMethod)) out.routeMethod = v.routeMethod as ProjectSettings['routeMethod']
    return out
  } catch {
    return {}
  }
}

export const DEFAULT_NUMBERING: NumberingSettings = {
  scope: 'project',
  auto: true,
  rules: [
    { countAs: 'outlet', pattern: 'G{n}' },
    { countAs: 'switch', pattern: 'Ł{n}' },
    { countAs: 'light', pattern: 'L{n}' },
    { countAs: 'board', pattern: 'RG{n}' },
    { countAs: 'sensor', pattern: 'C{n}' },
    { countAs: 'device', pattern: 'U{n}' },
    { countAs: 'lowvoltage', pattern: 'T{n}' },
  ],
}

export function createProject(name = 'Nowy projekt'): Project {
  const now = new Date().toISOString()
  return {
    schemaVersion: SCHEMA_VERSION,
    id: newId('p'),
    name,
    createdAt: now,
    updatedAt: now,
    sources: [],
    pages: {},
    pageOrder: [],
    layers: structuredClone(DEFAULT_LAYERS),
    elements: {},
    order: [],
    circuits: [],
    rooms: [],
    parameterSets: [],
    numbering: structuredClone(DEFAULT_NUMBERING),
    settings: { ...DEFAULT_SETTINGS, ...userDefaultSettings() },
    versions: [],
  }
}
