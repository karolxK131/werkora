import type { Point } from '../geometry/matrix'
import { edgesOf, nearestWall, SegmentIndex, type Segment, type WallHit } from '../geometry/walls'
import type { PageKey } from '../model/types'
import type { PdfDocumentHandle } from '../pdf/types'
import { pickWallSegments } from '../pdf/vectorSegments'
import { detectRasterWalls } from '../walls/rasterRunner'
import { getEditorStore } from '../store/editor'
import { transient } from '../store/transient'
import { getSymbol } from '../symbols/library'
import { slop } from './pointer'

/** promień przyciągania do ściany w px ekranu */
export const WALL_SNAP_PX = 18

type Entry = { index: SegmentIndex | null; loading: boolean }
const pdfCache = new WeakMap<PdfDocumentHandle, Map<number, Entry>>()

/**
 * Ściany strony: grube linie rysunku wektorowego PDF oraz ściany wykryte na obrazie strony
 * (działa też dla skanów i zdjęć). Gdy nic nie wykryto – wszystkie linie PDF.
 */
const warn = (what: string) => (err: unknown) => {
  console.warn(`Wykrywanie ścian (${what}) nie powiodło się`, err)
  return []
}

async function loadWalls(pdf: PdfDocumentHandle, pageIndex: number, size: { width: number; height: number }): Promise<Segment[]> {
  const vector = pdf.lineSegments ? await pdf.lineSegments(pageIndex).catch(warn('linie PDF')) : []
  const raster = typeof document !== 'undefined' ? await detectRasterWalls(pdf, pageIndex, size, vector.length > 0).catch(warn('obraz strony')) : []
  const walls = [...pickWallSegments(vector), ...raster]
  return walls.length ? walls : vector.map(({ a, b }) => ({ a, b }))
}

/** Indeks ścian strony; wykrywany w tle przy pierwszym użyciu (do tego czasu null). */
export function pdfWallIndex(pageKey: PageKey): SegmentIndex | null {
  const s = getEditorStore().getState()
  const page = s.project.pages[pageKey]
  const pdf = page ? s.sources[page.sourceId]?.pdf : undefined
  if (!page || !pdf) return null
  let pages = pdfCache.get(pdf)
  if (!pages) pdfCache.set(pdf, (pages = new Map()))
  const e = pages.get(page.index)
  if (e) return e.index
  const entry: Entry = { index: null, loading: true }
  pages.set(page.index, entry)
  loadWalls(pdf, page.index, page)
    .then((segs) => {
      entry.index = segs.length ? new SegmentIndex(segs) : null
      wallsReady.add(pageKey)
    })
    .catch((err) => {
      console.warn('Wykrywanie ścian nie powiodło się', err)
      entry.index = null
    })
    .finally(() => {
      entry.loading = false
    })
  return null
}

/** strony z zakończonym wykrywaniem ścian (testy e2e, diagnostyka) */
export const wallsReady = new Set<PageKey>()

/** Diagnostyka: liczba wykrytych lic ścian na stronie (null = jeszcze trwa). */
export function wallCount(pageKey: PageKey): number | null {
  const index = pdfWallIndex(pageKey)
  if (!wallsReady.has(pageKey)) return null
  return index?.segments.length ?? 0
}

/** Lica ścian narysowane w programie: obrysy pomieszczeń i linie pomocnicze (widoczne warstwy). */
export function drawnWalls(pageKey: PageKey): Segment[] {
  const { project } = getEditorStore().getState()
  const hidden = new Set(project.layers.filter((l) => !l.visible).map((l) => l.id))
  const out: Segment[] = []
  for (const el of Object.values(project.elements)) {
    if (el.page !== pageKey || hidden.has(el.layerId)) continue
    if (el.type === 'room') out.push(...edgesOf(el.points, true))
    else if (el.type === 'line' && el.kind === 'auxiliary') out.push(...edgesOf(el.points, false))
  }
  return out
}

/** Czy symbol jest montowany na ścianie (przykleja się do ścian). */
export function isWallSymbol(symbolId: string | null | undefined): boolean {
  return !!symbolId && !!getSymbol(symbolId)?.wall
}

/**
 * Przyciąga punkt wstawienia symbolu ściennego do najbliższego lica ściany i wylicza obrót,
 * przy którym symbol jest skierowany do pomieszczenia (w stronę kursora). Alt wyłącza.
 */
export function snapToWall(p: Point, zoom: number, pageKey: PageKey, alt: boolean, side: Point = p): WallHit | null {
  if (alt || !transient().snap.walls) return null
  const tol = (WALL_SNAP_PX * slop()) / zoom
  const segs = drawnWalls(pageKey)
  const pdf = pdfWallIndex(pageKey)
  if (pdf) segs.push(...pdf.near(p, tol))
  return nearestWall(p, segs, tol, side)
}


