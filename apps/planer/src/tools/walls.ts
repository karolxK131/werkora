import type { Point } from '../geometry/matrix'
import { setPosition, setRotation } from '../commands/elements'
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



export interface SnapSelectionResult {
  /** przyklejone teraz */
  snapped: number
  /** już leżały na licu ściany */
  already: number
  /** za daleko od ściany (zostały bez zmian) */
  far: number
  /** zaznaczone, ale nie ścienne (np. oprawy sufitowe) albo zablokowane */
  skipped: number
  /** ściany strony są jeszcze wykrywane */
  pending: boolean
}

/** Promień „Przyklej zaznaczone do ścian” w px ekranu – szerszy niż przy wstawianiu, bo punkty stoją już w pomieszczeniu. */
export const WALL_BATCH_PX = 40

/**
 * Przykleja już wstawione, zaznaczone symbole ścienne do najbliższego lica ściany (to samo przyciąganie
 * co przy wstawianiu, ale niezależne od przełącznika „Ściany”) i obraca je w stronę pomieszczenia –
 * tam, gdzie symbol stał. Jedna operacja cofania.
 */
export function snapSelectionToWalls(ids: readonly string[], zoom: number): SnapSelectionResult {
  const store = getEditorStore()
  const s = store.getState()
  const res: SnapSelectionResult = { snapped: 0, already: 0, far: 0, skipped: 0, pending: false }
  const lockedLayers = new Set(s.project.layers.filter((l) => l.locked).map((l) => l.id))
  const tol = WALL_BATCH_PX / zoom // bez mnożnika palca: tu nikt nie celuje kursorem
  const moves: { id: string; x: number; y: number; rotation: number }[] = []
  const segsByPage = new Map<PageKey, { drawn: Segment[]; index: SegmentIndex | null }>()
  for (const id of ids) {
    const el = s.project.elements[id]
    if (!el || el.type !== 'symbol' || el.locked || lockedLayers.has(el.layerId) || !isWallSymbol(el.symbolId)) {
      res.skipped++
      continue
    }
    let walls = segsByPage.get(el.page)
    if (!walls) {
      const index = pdfWallIndex(el.page)
      const page = s.project.pages[el.page]
      if (!index && page && s.sources[page.sourceId]?.pdf && !wallsReady.has(el.page)) res.pending = true
      segsByPage.set(el.page, (walls = { drawn: drawnWalls(el.page), index }))
    }
    const p = { x: el.x, y: el.y }
    const segs = [...walls.drawn, ...(walls.index ? walls.index.near(p, tol) : [])]
    const hit = nearestWall(p, segs, tol, p)
    if (!hit) {
      res.far++
      continue
    }
    // już na licu (albo prawie) – obrót z położenia nic by nie mówił, więc zostaje jak jest
    if (hit.dist < 0.05) {
      res.already++
      continue
    }
    moves.push({ id, x: hit.p.x, y: hit.p.y, rotation: hit.rotation })
  }
  if (moves.length) {
    s.exec(`Przyklej do ścian (${moves.length})`, (d) => {
      for (const m of moves) {
        setPosition(d, m.id, m)
        setRotation(d, [m.id], m.rotation)
      }
    })
  }
  res.snapped = moves.length
  return res
}

/** Komunikat do paska stanu po „Przyklej zaznaczone do ścian”. */
export function snapSelectionMessage(r: SnapSelectionResult): string {
  const parts: string[] = []
  if (r.snapped) parts.push(`Przyklejono do ścian: ${r.snapped}`)
  if (r.already) parts.push(`już przy ścianie: ${r.already}`)
  if (r.far) parts.push(`za daleko od ściany: ${r.far} (przybliż widok albo przesuń bliżej)`)
  if (r.skipped) parts.push(`pominięte (nie ścienne lub zablokowane): ${r.skipped}`)
  if (!r.snapped && r.pending) parts.unshift('Trwa wykrywanie ścian na planie – spróbuj za chwilę')
  return parts.length ? parts.join(', ') + '.' : 'Zaznacz symbole ścienne (gniazda, łączniki), aby przykleić je do ścian.'
}
