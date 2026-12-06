import { getSymbol, allCategories } from '../symbols/library'
import { polylineLength, realLengthMm, scaleOf, type ScaleAccuracy } from '../geometry/measure'
import type { CountAs } from '../symbols/types'
import type { LineElement, Project, SymbolElement } from '../model/types'

export const CATEGORY_LABELS: Record<CountAs, string> = {
  outlet: 'Gniazda',
  switch: 'Łączniki',
  light: 'Punkty oświetleniowe',
  board: 'Rozdzielnice i zasilanie',
  sensor: 'Czujniki i sterowanie',
  device: 'Punkty zasilania urządzeń i wentylatory',
  lowvoltage: 'Teletechnika',
}
const CATEGORY_ORDER: CountAs[] = ['outlet', 'switch', 'light', 'board', 'device', 'sensor', 'lowvoltage']

export interface ReportScope {
  /** null = cały projekt */
  page: string | null
}

export interface TypeRow { symbolId: string; name: string; category: CountAs; count: number; modules: number }
export interface CategoryRow { category: CountAs; label: string; points: number; modules: number }
export interface RoomRow { room: string; counts: Partial<Record<CountAs, number>>; total: number }
export interface CircuitRow { label: string; name: string; points: number; byCategory: Partial<Record<CountAs, number>>; routeLengthM: number | null; accuracy: ScaleAccuracy; cables: string[] }
export interface RouteRow { id: string; page: string; circuit: string; cable: string; from: string; to: string; lengthM: number | null; reserveM: number; totalM: number | null; accuracy: ScaleAccuracy; lengthPt: number }
export interface CableRow { cable: string; totalM: number | null; accuracy: ScaleAccuracy; routes: number }

export interface Report {
  scopeLabel: string
  totalPoints: number
  types: TypeRow[]
  categories: CategoryRow[]
  rooms: RoomRow[]
  circuits: CircuitRow[]
  routes: RouteRow[]
  cables: CableRow[]
  /** ostrzeżenia, np. trasy na stronach bez skali */
  warnings: string[]
}

const worst = (a: ScaleAccuracy, b: ScaleAccuracy): ScaleAccuracy => (a === 'none' || b === 'none' ? 'none' : a === 'declared' || b === 'declared' ? 'declared' : 'calibrated')
const round2 = (n: number) => Math.round(n * 100) / 100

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
    const row = roomMap.get(name) ?? { room: name, counts: {}, total: 0 }
    row.counts[def.countAs] = (row.counts[def.countAs] ?? 0) + 1
    row.total++
    roomMap.set(name, row)
  }
  const rooms = [...roomMap.values()].sort((a, b) => (a.room.startsWith('(') ? 1 : b.room.startsWith('(') ? -1 : a.room.localeCompare(b.room, 'pl')))

  // trasy
  const routeRows: RouteRow[] = routes.map((r) => {
    const sc = scaleOf(project.pages[r.page]?.calibration)
    const lengthPt = polylineLength(r.points)
    const mm = realLengthMm(lengthPt, sc)
    const label = (id?: string) => {
      const el = id ? project.elements[id] : undefined
      return el?.type === 'symbol' ? (el.number ?? getSymbol(el.symbolId)?.name ?? '') : ''
    }
    const reserveM = (r.reserveMm ?? 0) / 1000
    return {
      id: r.id,
      page: r.page,
      circuit: circuitOf(r.circuitId)?.label ?? '',
      cable: r.cableType ?? '',
      from: label(r.fromElementId),
      to: label(r.toElementId),
      lengthM: mm === null ? null : round2(mm / 1000),
      reserveM,
      totalM: mm === null ? null : round2(mm / 1000 + reserveM),
      accuracy: sc.accuracy,
      lengthPt,
    }
  })
  if (routeRows.some((r) => r.accuracy === 'none')) warnings.push('Część tras leży na stronach bez skali – ich długość nie jest liczona. Skalibruj te strony.')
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
    const key = r.cable || '(nie określono)'
    const row = cableMap.get(key) ?? { cable: key, totalM: 0, accuracy: 'calibrated' as ScaleAccuracy, routes: 0 }
    row.routes++
    row.accuracy = worst(row.accuracy, r.accuracy)
    row.totalM = row.totalM === null || r.totalM === null ? null : round2(row.totalM + r.totalM)
    cableMap.set(key, row)
  }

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
    cables: [...cableMap.values()].sort((a, b) => a.cable.localeCompare(b.cable, 'pl')),
    warnings,
  }
}
