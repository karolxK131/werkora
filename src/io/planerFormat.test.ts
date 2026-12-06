// @vitest-environment node
import { describe, expect, it } from 'vitest'
import { strToU8, unzipSync, zipSync } from 'fflate'
import { packPlaner, unpackPlaner } from './planerFormat'
import { sampleProject } from '../test/fixtures'
import { sha256Hex } from './hash'
import { migrateProject } from '../model/migrate'
import { SCHEMA_VERSION } from '../model/types'
import { DEFAULT_SETTINGS } from '../model/factory'

async function contents() {
  const project = structuredClone(sampleProject())
  const pdf = new Uint8Array([37, 80, 68, 70, 45, 49, 46, 55, 10, 1, 2, 3, 255])
  project.sources[0]!.sha256 = await sha256Hex(pdf)
  project.sources[0]!.byteLength = pdf.byteLength
  const snap = structuredClone(project)
  project.versions.push({ id: 'v1', name: 'Wersja 1', createdAt: '2026-12-06T10:00:00.000Z' })
  return { project, sources: { src: pdf }, versions: { v1: snap } }
}

describe('plik .planer', () => {
  it('zapis i odczyt dają identyczny projekt, źródło i wersje', async () => {
    const c = await contents()
    const back = await unpackPlaner(packPlaner(c))
    expect(back.project).toEqual(c.project)
    expect(Array.from(back.sources.src!)).toEqual(Array.from(c.sources.src))
    expect(back.versions.v1).toEqual(c.versions.v1)
  })

  it('wykrywa uszkodzone źródło PDF', async () => {
    const c = await contents()
    const files = unzipSync(packPlaner(c))
    const key = Object.keys(files).find((k) => k.startsWith('sources/'))!
    files[key]![9] = 0
    await expect(unpackPlaner(zipSync(files))).rejects.toThrow(/uszkodzony/)
  })

  it('odrzuca pliki spoza formatu i nowsze wersje', async () => {
    await expect(unpackPlaner(new Uint8Array([1, 2, 3]))).rejects.toThrow()
    await expect(unpackPlaner(zipSync({ 'a.txt': strToU8('x') }))).rejects.toThrow(/nie jest projektem/)
    const c = await contents()
    const files = unzipSync(packPlaner(c))
    files['manifest.json'] = strToU8(JSON.stringify({ format: 'planer-instalacji', formatVersion: 99 }))
    await expect(unpackPlaner(zipSync(files))).rejects.toThrow(/nowszej wersji/)
  })

  it('migracja uzupełnia brakujące pola i naprawia kolejność', () => {
    const p = sampleProject()
    const raw = JSON.parse(JSON.stringify(p))
    delete raw.schemaVersion
    delete raw.rooms
    raw.order = raw.order.slice(1).concat(['nie-istnieje'])
    const m = migrateProject(raw)
    expect(m.schemaVersion).toBe(SCHEMA_VERSION)
    expect(m.rooms).toEqual([])
    expect(new Set(m.order)).toEqual(new Set(Object.keys(p.elements)))
    expect(() => migrateProject({ ...raw, schemaVersion: 42 })).toThrow(/nowszej/)
  })

  it('migracja v1 -> v2: ustawienia projektu i warstwa pomieszczeń', () => {
    const raw = JSON.parse(JSON.stringify(sampleProject()))
    raw.schemaVersion = 1
    delete raw.settings
    raw.layers = raw.layers.filter((l: { id: string }) => l.id !== 'L-pomieszczenia')
    const m = migrateProject(raw)
    expect(m.settings).toEqual(DEFAULT_SETTINGS)
    expect(m.layers.map((l) => l.id)).toContain('L-pomieszczenia')
    const partial = migrateProject({ ...raw, settings: { routeHeightCm: 0 } })
    expect(partial.settings).toMatchObject({ routeHeightCm: 0, endReserveCm: DEFAULT_SETTINGS.endReserveCm })
  })
})
