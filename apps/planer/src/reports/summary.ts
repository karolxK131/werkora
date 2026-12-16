import { getSymbol, allCategories } from '../symbols/library'
import { polylineLength, realLengthMm, scaleOf, type ScaleAccuracy } from '../geometry/measure'
import type { CountAs } from '../symbols/types'
import { polygonArea } from '../geometry/measure'
import { DEFAULT_SETTINGS } from '../model/factory'
import type { Element, LineElement, Project, SymbolElement } from '../model/types'

export const CATEGORY_LABELS: Record<CountAs, string> = {
  outlet: 'Gniazda',
  switch: 'Łączniki',
  light: 'Punkty oświetleniowe',
  board: 'Rozdzielnice i zasilanie',
  sensor: 'Czujniki i sterowanie',
  device: 'Punkty zasilania urządzeń i wentylatory',
  lowvoltage: 'Teletechnika',
  other: 'Aparaty, pomiary i inne oznaczenia',
}
const CATEGORY_ORDER: CountAs[] = ['outlet', 'switch', 'light', 'board', 'device', 'sensor', 'lowvoltage', 'other']

export interface ReportScope {
  /** null = cały projekt */
  page: string | null
}

export interface TypeRow { symbolId: string; name: string; category: CountAs; count: number; modules: number }
export interface CategoryRow { category: CountAs; label: string; points: number; modules: number }
export interface RoomRow { room: string; counts: Partial<Record<CountAs, number>>; total: number; areaM2: number | null; areaAccuracy: ScaleAccuracy | null }
export interface CircuitRow { label: string; name: string; points: number; byCategory: Partial<Record<CountAs, number>>; routeLengthM: number | null; accuracy: ScaleAccuracy; cables: string[] }
export interface RouteRow {
  id: string; page: string; circuit: string; cable: string; from: string; to: string
  /** długość w rzucie */
  lengthM: number | null
  /** piony do punktów na końcach (różnica wysokości trasy i montażu) */
  verticalM: number
  /** zapas: na podłączonych końcach + ręczny zapas trasy */
  reserveM: number
  totalM: number | null; accuracy: ScaleAccuracy; lengthPt: number
}
export interface CableRow { cable: string; totalM: number | null; verticalM: number; accuracy: ScaleAccuracy; routes: number }
export interface MaterialRow { group: 'przewody' | 'puszki' | 'osprzęt'; name: string; unit: 'm' | 'szt.'; qty: number | null; note: string }

export interface Report {
  scopeLabel: string
  totalPoints: number
  types: TypeRow[]
  categories: CategoryRow[]
  rooms: RoomRow[]
  circuits: CircuitRow[]
  routes: RouteRow[]
  cables: CableRow[]
  /** zestawienie materiałów do zamówienia */
  materials: MaterialRow[]
  /** ostrzeżenia, np. trasy na stronach bez skali */
  warnings: string[]
}

const worst = (a: ScaleAccuracy, b: ScaleAccuracy): ScaleAccuracy => (a === 'none' || b === 'none' ? 'none' : a === 'declared' || b === 'declared' ? 'declared' : 'calibrated')
const round2 = (n: number) => Math.round(n * 100) / 100
/** Kategorie montowane w puszce podtynkowej (1 puszka na moduł). */
const BOX_CATEGORIES: CountAs[] = ['outlet', 'switch', 'lowvoltage']

/** nazwa grupy tras bez przypisanego typu przewodu */
export const NO_CABLE = '(nie określono)'

/** Zestawienie generowane w całości z modelu projektu (czysta funkcja – zawsze aktualne). */
export function buildReport(project: Project, scope: ReportScope = { page: null }): Report {
  const inScope = Object.values(project.elements).filter((e) => scope.page === null || e.page === scope.page)
  const symbols = inScope.filter((e): e is SymbolElement => e.type === 'symbol')
  const routes = inScope.filter((e): e is LineElement => e.type === 'line' && e.kind === 'route')
  const roomName = (id?: string) => project.rooms.find((r) => r.id === id)?.name ?? '(bez pomieszczenia)'
  const circuitOf = (id?: string) => project.circuits.find((c) => c.id === id)
  const warnings: string[] = []

  // typy
  const typeMap = new Map<string, TypeRow>()
  for (const s of symbols) {
    const def = getSymbol(s.symbolId)
    if (!def) continue
    const row = typeMap.get(s.symbolId) ?? { symbolId: s.symbolId, name: def.name, category: def.countAs, count: 0, modules: 0 }
    row.count++
    row.modules += s.props.modules ?? 1
    typeMap.set(s.symbolId, row)
  }
  const catOrder = new Map(allCategories().map((c, i) => [c.id, i]))
  const types = [...typeMap.values()].sort((a, b) => CATEGORY_ORDER.indexOf(a.category) - CATEGORY_ORDER.indexOf(b.category) || (catOrder.get(getSymbol(a.symbolId)!.category) ?? 0) - (catOrder.get(getSymbol(b.symbolId)!.category) ?? 0) || a.name.localeCompare(b.name, 'pl'))

  // kategorie
  const categories: CategoryRow[] = CATEGORY_ORDER.map((c) => {
    const rows = types.filter((t) => t.category === c)
    return { category: c, label: CATEGORY_LABELS[c], points: rows.reduce((s, r) => s + r.count, 0), modules: rows.reduce((s, r) => s + r.modules, 0) }
  }).filter((r) => r.points > 0)

  // pomieszczenia
  const roomMap = new Map<string, RoomRow>()
  for (const s of symbols) {
    const def = getSymbol(s.symbolId)
    if (!def) continue
    const name = roomName(s.props.roomId)
    const row = roomMap.get(name) ?? { room: name, counts: {}, total: 0, areaM2: null, areaAccuracy: null }
    row.counts[def.countAs] = (row.counts[def.countAs] ?? 0) + 1
    row.total++
    roomMap.set(name, row)
  }
  // powierzchnie z obrysów (także pomieszczenia bez punktów)
  for (const el of inScope) {
    if (el.type !== 'room' || el.points.length < 3) continue
    const name = roomName(el.roomId)
    const row = roomMap.get(name) ?? { room: name, counts: {}, total: 0, areaM2: null, areaAccuracy: null }
    const sc = scaleOf(project.pages[el.page]?.calibration)
    const a = sc.mmPerPt === null ? null : (polygonArea(el.points) * sc.mmPerPt * sc.mmPerPt) / 1e6
    row.areaAccuracy = row.areaAccuracy === null ? sc.accuracy : worst(row.areaAccuracy, sc.accuracy)
    row.areaM2 = a === null || (row.areaAccuracy === 'none') ? null : round2((row.areaM2 ?? 0) + a)
    roomMap.set(name, row)
  }
  const rooms = [...roomMap.values()].sort((a, b) => (a.room.startsWith('(') ? 1 : b.room.startsWith('(') ? -1 : a.room.localeCompare(b.room, 'pl')))

  // trasy
  const settings = project.settings ?? DEFAULT_SETTINGS
  let missingHeights = 0
  const routeRows: RouteRow[] = routes.map((r) => {
    const sc = scaleOf(project.pages[r.page]?.calibration)
    const routeH = r.routeHeightCm ?? settings.routeHeightCm
    let verticalCm = 0
    let connected = 0
    for (const id of [r.fromElementId, r.toElementId]) {
      const el: Element | undefined = id ? project.elements[id] : undefined
      if (el?.type !== 'symbol') continue
      connected++
      const h = el.props.mountingHeightCm
      if (h === undefined) missingHeights++
      else verticalCm += Math.abs(routeH - h)
    }
    const verticalM = round2(verticalCm / 100)
    const lengthPt = polylineLength(r.points)
    const mm = realLengthMm(lengthPt, sc)
    const label = (id?: string) => {
      const el = id ? project.elements[id] : undefined
      return el?.type === 'symbol' ? (el.number ?? getSymbol(el.symbolId)?.name ?? '') : ''
    }
    const reserveM = round2((r.reserveMm ?? 0) / 1000 + (connected * settings.endReserveCm) / 100)
    return {
      id: r.id,
      page: r.page,
      circuit: circuitOf(r.circuitId)?.label ?? '',
      cable: r.cableType ?? '',
      from: label(r.fromElementId),
      to: label(r.toElementId),
      lengthM: mm === null ? null : round2(mm / 1000),
      verticalM,
      reserveM,
      totalM: mm === null ? null : round2(mm / 1000 + verticalM + reserveM),
      accuracy: sc.accuracy,
      lengthPt,
    }
  })
  if (routeRows.some((r) => r.accuracy === 'none')) warnings.push('Część tras leży na stronach bez skali – ich długość nie jest liczona. Skalibruj te strony.')
  if (missingHeights) warnings.push(`${missingHeights} ${missingHeights === 1 ? 'koniec trasy prowadzi' : 'końców tras prowadzi'} do punktu bez wysokości montażu – pion nie został doliczony. Uzupełnij wysokość w Właściwościach.`)
  if (routeRows.some((r) => r.accuracy === 'declared')) warnings.push('Część długości wynika ze skali deklarowanej (szacunkowo). Dla dokładnych wyników użyj kalibracji dwupunktowej.')

  // obwody
  const circuits: CircuitRow[] = project.circuits
    .map((c) => {
      const pts = symbols.filter((s) => s.props.circuitId === c.id)
      const rs = routeRows.filter((r) => r.circuit === c.label)
      const byCategory: Partial<Record<CountAs, number>> = {}
      for (const s of pts) {
        const cat = getSymbol(s.symbolId)?.countAs
        if (cat) byCategory[cat] = (byCategory[cat] ?? 0) + 1
      }
      const acc = rs.reduce<ScaleAccuracy>((a, r) => worst(a, r.accuracy), 'calibrated')
      const len = rs.length === 0 ? 0 : rs.some((r) => r.totalM === null) ? null : round2(rs.reduce((s, r) => s + (r.totalM ?? 0), 0))
      return { label: c.label, name: c.name, points: pts.length, byCategory, routeLengthM: len, accuracy: rs.length ? acc : 'calibrated', cables: [...new Set(rs.map((r) => r.cable).filter(Boolean))] }
    })
    .filter((c) => c.points > 0 || c.routeLengthM !== 0)
    .sort((a, b) => a.label.localeCompare(b.label, 'pl', { numeric: true }))

  // przewody
  const cableMap = new Map<string, CableRow>()
  for (const r of routeRows) {
    const key = r.cable || NO_CABLE
    const row = cableMap.get(key) ?? { cable: key, totalM: 0, verticalM: 0, accuracy: 'calibrated' as ScaleAccuracy, routes: 0 }
    row.routes++
    row.verticalM = round2(row.verticalM + r.verticalM)
    row.accuracy = worst(row.accuracy, r.accuracy)
    row.totalM = row.totalM === null || r.totalM === null ? null : round2(row.totalM + r.totalM)
    cableMap.set(key, row)
  }

  if (cableMap.has(NO_CABLE)) warnings.push('Część tras nie ma przypisanego typu przewodu – w zestawieniu i w wycenie trafią jako „typ nieokreślony”. Wybierz typ przewodu w Właściwościach trasy.')
  const cables = [...cableMap.values()].sort((a, b) => a.cable.localeCompare(b.cable, 'pl'))

  // materiały: przewody z naddatkiem (zaokrąglone w górę do pełnych metrów), puszki, osprzęt
  const materials: MaterialRow[] = []
  const waste = settings.cableWastePercent
  for (const c of cables) {
    const qty = c.totalM === null ? null : Math.ceil(c.totalM * (1 + waste / 100) - 1e-9)
    const note = c.totalM === null
      ? 'brak skali na części stron – długość nieznana'
      : `${String(c.totalM).replace('.', ',')} m z rzutu, pionów i zapasów + ${waste}% naddatku${c.accuracy === 'declared' ? ' (szacunkowo – skala deklarowana)' : ''}`
    // pozycja bez typu przewodu nie nadaje się do wyceny – nazwa mówi, co uzupełnić (zamiast „(nie określono)”)
    const name = c.cable === NO_CABLE ? 'Przewód – typ nieokreślony (przypisz typ w trasach)' : c.cable
    materials.push({ group: 'przewody', name, unit: 'm', qty, note })
  }
  const boxes = symbols.reduce((n, s) => {
    const def = getSymbol(s.symbolId)
    return def && def.wall && BOX_CATEGORIES.includes(def.countAs) ? n + (s.props.modules ?? 1) : n
  }, 0)
  if (boxes) materials.push({ group: 'puszki', name: 'Puszka instalacyjna podtynkowa Ø60', unit: 'szt.', qty: boxes, note: '1 na moduł gniazda, łącznika i gniazda teletechnicznego' })
  for (const t of types) materials.push({ group: 'osprzęt', name: t.name, unit: 'szt.', qty: t.count, note: t.modules !== t.count ? `${t.modules} modułów` : '' })

  const pageLabel = scope.page ? (() => {
    const p = project.pages[scope.page!]
    const src = project.sources.find((s) => s.id === p?.sourceId)
    return `strona ${p ? p.index + 1 : '?'} (${src?.fileName ?? ''})`
  })() : 'cały projekt'

  return {
    scopeLabel: pageLabel,
    totalPoints: symbols.length,
    types,
    categories,
    rooms,
    circuits,
    routes: routeRows,
    cables,
    materials,
    warnings,
  }
}
