import type { Point } from '../geometry/matrix'
import { setPosition, setRotation } from '../commands/elements'
import { edgesOf, nearestWallOf, projectOnSegment, SegmentIndex, type Segment, type WallCandidate, type WallHit } from '../geometry/walls'
import type { PageKey } from '../model/types'
import type { PdfDocumentHandle } from '../pdf/types'
import { wallCandidates } from '../pdf/vectorSegments'
import { pairFaces, totalLength, type WallFace } from '../walls/pairs'
import { detectRasterWalls } from '../walls/rasterRunner'
import { getEditorStore } from '../store/editor'
import { transient } from '../store/transient'
import { getSymbol } from '../symbols/library'
import { slop } from './pointer'

/** promień przyciągania do pewnej ściany (pas z dwoma licami) w px ekranu */
export const WALL_SNAP_PX = 30
/** promień przyciągania do niepewnej ściany (pojedyncza gruba kreska bez pary) w px ekranu */
export const WEAK_WALL_SNAP_PX = 14

/** Ściany strony: pewne (lica pasów ścian, ze stroną pomieszczenia) i niepewne (grube kreski bez pary). */
export interface PageWalls {
  strong: SegmentIndex<WallFace> | null
  weak: SegmentIndex | null
}

type Entry = PageWalls & { all: SegmentIndex | null; loading: boolean }
const pdfCache = new WeakMap<PdfDocumentHandle, Map<string, Entry>>()

const warn = (what: string) => (err: unknown) => {
  console.warn(`Wykrywanie ścian (${what}) nie powiodło się`, err)
  return null
}

/** Zakres grubości ścian w pt strony: z kalibracji 5–80 cm, bez niej – typowe rzuty 1:50 i 1:100. */
export function wallThicknessRange(mmPerPt: number | undefined): { dmin: number; dmax: number } {
  return mmPerPt ? { dmin: 50 / mmPerPt, dmax: 800 / mmPerPt } : { dmin: 1.2, dmax: 40 }
}

/**
 * Wykrywanie ścian strony. Ściana = pas między dwoma równoległymi licami (D-33):
 * 1. PDF wektorowy: grube kreski i krawędzie wypełnień, sparowane w pasy. Gdy rysunek ma pasy ścian,
 *    obraz strony nie jest analizowany (dokładał meble, napisy i kreskowanie grzejników).
 * 2. W przeciwnym razie (skan, zdjęcie, PDF bez wyróżnionych ścian) – analiza obrazu strony w Web Workerze.
 * Kreski bez pary zostają jako ściany niepewne – przyciągają tylko z bliska.
 */
async function loadWalls(pdf: PdfDocumentHandle, pageIndex: number, size: { width: number; height: number }, mmPerPt: number | undefined): Promise<{ strong: WallFace[]; weak: Segment[] }> {
  const vector = (pdf.lineSegments ? await pdf.lineSegments(pageIndex).catch(warn('linie PDF')) : null) ?? []
  const cands = wallCandidates(vector)
  const range = wallThicknessRange(mmPerPt)
  const strong = pairFaces(cands, { ...range, minOverlap: Math.max(6, range.dmin * 2) })
  const thick = cands.filter((c) => c.width)
  // rysunek wektorowy ze ścianami: wystarczy, gdy pasy pokrywają choć część grubych kresek
  if (strong.length && totalLength(strong) >= 0.15 * totalLength(thick)) return withoutCovered(strong, thick)
  const raster = typeof document !== 'undefined' ? await detectRasterWalls(pdf, pageIndex, size, vector.length > 0, mmPerPt).catch(warn('obraz strony')) : null
  return withoutCovered([...strong, ...(raster?.strong ?? [])], [...thick, ...(raster?.weak ?? [])])
}

/**
 * Niepewne = kreski i krawędzie, które nie są już licem pewnej ściany (kontur ściany ma swoje lico przesunięte
 * o pół grubości kreski – bez tego środek konturu „podkradałby” przyklejenie z obrotem w złą stronę).
 */
function withoutCovered(strong: WallFace[], weak: (Segment & { width?: number })[]): { strong: WallFace[]; weak: Segment[] } {
  const idx = new SegmentIndex(strong)
  const covered = (w: Segment & { width?: number }) => {
    const r = (w.width ?? 0) / 2 + 0.75
    return [w.a, { x: (w.a.x + w.b.x) / 2, y: (w.a.y + w.b.y) / 2 }, w.b].every((p) => idx.near(p, r).some((s) => projectOnSegment(p, s).d <= r))
  }
  return { strong, weak: weak.filter((w) => !covered(w)).map(({ a, b }) => ({ a, b })) }
}

function entryFor(pageKey: PageKey): Entry | null {
  const s = getEditorStore().getState()
  const page = s.project.pages[pageKey]
  const pdf = page ? s.sources[page.sourceId]?.pdf : undefined
  if (!page || !pdf) return null
  let pages = pdfCache.get(pdf)
  if (!pages) pdfCache.set(pdf, (pages = new Map()))
  const mmPerPt = page.calibration?.mmPerPt
  const key = `${page.index}:${mmPerPt ?? ''}`
  const e = pages.get(key)
  if (e) return e
  const entry: Entry = { strong: null, weak: null, all: null, loading: true }
  pages.set(key, entry)
  loadWalls(pdf, page.index, page, mmPerPt)
    .then(({ strong, weak }) => {
      entry.strong = strong.length ? new SegmentIndex(strong) : null
      entry.weak = weak.length ? new SegmentIndex(weak) : null
      entry.all = strong.length + weak.length ? new SegmentIndex([...strong, ...weak]) : null
      wallsReady.add(pageKey)
      wallsListeners.forEach((f) => f(pageKey))
    })
    .catch((err) => console.warn('Wykrywanie ścian nie powiodło się', err))
    .finally(() => {
      entry.loading = false
    })
  return entry
}

/** Ściany strony (pewne i niepewne); wykrywane w tle przy pierwszym użyciu (do tego czasu puste). */
export function pageWalls(pageKey: PageKey): PageWalls | null {
  const e = entryFor(pageKey)
  return e ? { strong: e.strong, weak: e.weak } : null
}

/** Indeks wszystkich ścian strony (pewne i niepewne) – do prowadzenia tras (null = brak / jeszcze trwa). */
export function pdfWallIndex(pageKey: PageKey): SegmentIndex | null {
  return entryFor(pageKey)?.all ?? null
}

/** strony z zakończonym wykrywaniem ścian (testy e2e, diagnostyka) */
export const wallsReady = new Set<PageKey>()
/** powiadomienia o zakończeniu wykrywania (podgląd ścian) */
export const wallsListeners = new Set<(pageKey: PageKey) => void>()

/** Diagnostyka: liczba wykrytych lic ścian na stronie (null = jeszcze trwa). */
export function wallCount(pageKey: PageKey): number | null {
  const w = pageWalls(pageKey)
  if (!wallsReady.has(pageKey)) return null
  return (w?.strong?.segments.length ?? 0) + (w?.weak?.segments.length ?? 0)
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

/** Kandydaci do przyklejenia w pobliżu p: lica narysowane i pewne (promień tol), niepewne (promień weakTol). */
function nearWalls(pageKey: PageKey, p: Point, tol: number, weakTol: number, drawn?: Segment[]): WallCandidate[] {
  const out: WallCandidate[] = (drawn ?? drawnWalls(pageKey)).map((seg) => ({ seg, tol }))
  const w = pageWalls(pageKey)
  if (w?.strong) for (const seg of w.strong.near(p, tol)) out.push({ seg, tol })
  if (w?.weak) for (const seg of w.weak.near(p, weakTol)) out.push({ seg, tol: weakTol })
  return out
}

/**
 * Przyciąga punkt wstawienia symbolu ściennego do najbliższego lica ściany i wylicza obrót,
 * przy którym symbol jest skierowany do pomieszczenia. Alt wyłącza.
 */
export function snapToWall(p: Point, zoom: number, pageKey: PageKey, alt: boolean, side: Point = p): WallHit | null {
  if (alt || !transient().snap.walls) return null
  const k = slop() / zoom
  return nearestWallOf(p, nearWalls(pageKey, p, WALL_SNAP_PX * k, WEAK_WALL_SNAP_PX * k), side)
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
export const WALL_BATCH_PX = 50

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
  const drawnByPage = new Map<PageKey, Segment[]>()
  for (const id of ids) {
    const el = s.project.elements[id]
    if (!el || el.type !== 'symbol' || el.locked || lockedLayers.has(el.layerId) || !isWallSymbol(el.symbolId)) {
      res.skipped++
      continue
    }
    let drawn = drawnByPage.get(el.page)
    if (!drawn) {
      const page = s.project.pages[el.page]
      if (page && s.sources[page.sourceId]?.pdf && !wallsReady.has(el.page)) res.pending = true
      drawnByPage.set(el.page, (drawn = drawnWalls(el.page)))
    }
    const p = { x: el.x, y: el.y }
    // tu nikt nie celuje kursorem: pewne ściany z szerszego promienia, niepewne jak przy wstawianiu
    const hit = nearestWallOf(p, nearWalls(el.page, p, tol, (WEAK_WALL_SNAP_PX * 1.5) / zoom, drawn), p)
    if (!hit) {
      res.far++
      continue
    }
    // już na licu (albo prawie) – obrót z położenia nic by nie mówił, więc zostaje jak jest
    if (hit.dist < 0.05 && (!hit.seg.room || Math.abs(hit.rotation - el.rotation) < 0.5)) {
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
