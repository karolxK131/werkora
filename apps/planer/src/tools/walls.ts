import type { Point } from '../geometry/matrix'
import { edgesOf, nearestWall, SegmentIndex, type Segment, type WallHit } from '../geometry/walls'
import type { PageKey } from '../model/types'
import type { PdfDocumentHandle } from '../pdf/types'
import { getEditorStore } from '../store/editor'
import { transient } from '../store/transient'
import { getSymbol } from '../symbols/library'
import { slop } from './pointer'

/** promień przyciągania do ściany w px ekranu */
export const WALL_SNAP_PX = 18

type Entry = { index: SegmentIndex | null; loading: boolean }
const pdfCache = new WeakMap<PdfDocumentHandle, Map<number, Entry>>()

/** Indeks linii wektorowych strony PDF; ładowany w tle przy pierwszym użyciu (do tego czasu null). */
export function pdfWallIndex(pageKey: PageKey): SegmentIndex | null {
  const s = getEditorStore().getState()
  const page = s.project.pages[pageKey]
  const pdf = page ? s.sources[page.sourceId]?.pdf : undefined
  if (!page || !pdf?.lineSegments) return null
  let pages = pdfCache.get(pdf)
  if (!pages) pdfCache.set(pdf, (pages = new Map()))
  const e = pages.get(page.index)
  if (e) return e.index
  const entry: Entry = { index: null, loading: true }
  pages.set(page.index, entry)
  pdf
    .lineSegments(page.index)
    .then((segs) => {
      entry.index = segs.length ? new SegmentIndex(segs) : null
    })
    .catch(() => {
      entry.index = null
    })
    .finally(() => {
      entry.loading = false
    })
  return null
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


