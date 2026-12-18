import { getSymbol, allCategories } from '../symbols/library'
import { polylineLength, realLengthMm, scaleOf, type ScaleAccuracy } from '../geometry/measure'
import type { CountAs } from '../symbols/types'
import { polygonArea } from '../geometry/measure'
import { DEFAULT_SETTINGS } from '../model/factory'
import type { Circuit, Element, RouteMethod, LineElement, Project, SymbolElement } from '../model/types'
import { chaseLength } from './chases'
import { boardColumns, boardEnclosure, boardModules, boardSettings } from './boardDiagram'
import { ampacity, conduitSize, isThreePhase, kindPreset, parseCable, parseProtection, voltageDropPct } from '../model/circuits'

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
export interface CircuitRow {
  id: string; label: string; name: string; points: number; byCategory: Partial<Record<CountAs, number>>
  /** przewód obwodu z rzutu, pionów i zapasów (bez naddatku na odpad) */
  routeLengthM: number | null; accuracy: ScaleAccuracy; cables: string[]
  kind: string; cable: string; protection: string
  /** rozdzielnica, do której dochodzi obwód (numer punktu) */
  board: string
  /** najdłuższa droga przewodu od rozdzielnicy do punktu obwodu (rzut + piony), m */
  farthestM: number | null
  /** spadek napięcia w % do najdalszego punktu (gdy podano moc) */
  dropPct: number | null
  dropLimitPct: number
  /** punkty obwodu, do których nie dochodzi żadna trasa */
  unrouted: number
  warnings: string[]
}
export interface RouteRow {
  id: string; page: string; circuit: string; circuitId: string; cable: string; from: string; to: string
  /** długość w rzucie */
  lengthM: number | null
  /** piony do punktów na końcach (różnica wysokości trasy i montażu) */
  verticalM: number
  /** zapas: na podłączonych końcach + ręczny zapas trasy */
  reserveM: number
  totalM: number | null; accuracy: ScaleAccuracy; lengthPt: number
  method: RouteMethod
  /** bruzda w ścianie (piony, a pod tynkiem także poziom w ścianie), m */
  chaseM: number | null
  /** rura karbowana (peszel), m; średnica w mm */
  conduitM: number | null; conduitMm: number
  /** korytko natynkowe, m */
  trayM: number | null
}
export interface CableRow { cable: string; totalM: number | null; verticalM: number; accuracy: ScaleAccuracy; routes: number }
export interface MaterialRow { group: 'przewody' | 'puszki' | 'rurki' | 'osprzęt' | 'aparatura' | 'robocizna'; name: string; unit: 'm' | 'szt.'; qty: number | null; note: string }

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
  const circuitById = (id?: string): Circuit | undefined => (id ? project.circuits.find((c) => c.id === id) : undefined)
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
    let reserveCm = 0
    for (const id of [r.fromElementId, r.toElementId]) {
      const el: Element | undefined = id ? project.elements[id] : undefined
      if (el?.type !== 'symbol') continue
      // przy rozdzielnicy zostawia się dłuższy zapas niż w puszce
      reserveCm += getSymbol(el.symbolId)?.countAs === 'board' ? (settings.boardReserveCm ?? settings.endReserveCm) : settings.endReserveCm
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
    const reserveM = round2((r.reserveMm ?? 0) / 1000 + reserveCm / 100)
    const cable = r.cableType || circuitById(r.circuitId)?.cableType || ''
    const method: RouteMethod = r.method ?? settings.routeMethod ?? 'plaster'
    const horiz = mm === null ? null : mm / 1000
    // poziom w ścianie dla tras pod tynkiem na wysokości > 0 (trasa w posadzce idzie w wylewce, bez bruzdy)
    const wallHoriz = horiz === null ? null : routeH > 0 ? horiz : 0
    const along = horiz === null ? null : round2(horiz + verticalM)
    const chaseM = method === 'surface' ? 0 : method === 'ceiling' ? verticalM : wallHoriz === null ? null : round2(wallHoriz + verticalM)
    const conduitM = method === 'conduit' || method === 'ceiling' ? along : 0
    const trayM = method === 'surface' ? along : 0
    return {
      id: r.id,
      page: r.page,
      circuit: circuitOf(r.circuitId)?.label ?? '',
      circuitId: r.circuitId ?? '',
      // trasa bez własnego typu przewodu liczy się jako przewód swojego obwodu
      cable,
      from: label(r.fromElementId),
      to: label(r.toElementId),
      lengthM: mm === null ? null : round2(mm / 1000),
      verticalM,
      reserveM,
      totalM: mm === null ? null : round2(mm / 1000 + verticalM + reserveM),
      accuracy: sc.accuracy,
      lengthPt,
      method, chaseM, conduitM, conduitMm: conduitSize(cable), trayM,
    }
  })
  if (routeRows.some((r) => r.accuracy === 'none')) warnings.push('Część tras leży na stronach bez skali – ich długość nie jest liczona. Skalibruj te strony.')
  if (missingHeights) warnings.push(`${missingHeights} ${missingHeights === 1 ? 'koniec trasy prowadzi' : 'końców tras prowadzi'} do punktu bez wysokości montażu – pion nie został doliczony. Uzupełnij wysokość w Właściwościach.`)
  if (routeRows.some((r) => r.accuracy === 'declared')) warnings.push('Część długości wynika ze skali deklarowanej (szacunkowo). Dla dokładnych wyników użyj kalibracji dwupunktowej.')

  // obwody
  const circuits: CircuitRow[] = project.circuits
    .map((c) => circuitRow(project, c, symbols, routes, routeRows))
    .filter((c) => c.points > 0 || c.routeLengthM !== 0)
    .sort((a, b) => a.label.localeCompare(b.label, 'pl', { numeric: true }))
  for (const c of circuits) for (const w of c.warnings) warnings.push(`${c.label}: ${w}`)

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
  // rury, korytka i bruzdy z tras (każda trasa osobno – wspólne odcinki kilku przewodów liczone wielokrotnie)
  const conduits = new Map<number, number>()
  let trayM = 0
  for (const r of routeRows) {
    if (r.conduitM) conduits.set(r.conduitMm, (conduits.get(r.conduitMm) ?? 0) + r.conduitM)
    trayM += r.trayM ?? 0
  }
  for (const [d, m] of [...conduits].sort((a, b) => a[0] - b[0]))
    materials.push({ group: 'rurki', name: `Rura karbowana (peszel) Ø${d}`, unit: 'm', qty: Math.ceil(m * (1 + waste / 100) - 1e-9), note: `${String(round2(m)).replace('.', ',')} m z tras + ${waste}% naddatku` })
  if (trayM > 0) materials.push({ group: 'rurki', name: 'Korytko instalacyjne', unit: 'm', qty: Math.ceil(trayM * (1 + waste / 100) - 1e-9), note: `${String(round2(trayM)).replace('.', ',')} m z tras + ${waste}% naddatku` })
  const boxes = symbols.reduce((n, s) => {
    const def = getSymbol(s.symbolId)
    return def && def.wall && BOX_CATEGORIES.includes(def.countAs) ? n + (s.props.modules ?? 1) : n
  }, 0)
  if (boxes) materials.push({ group: 'puszki', name: 'Puszka instalacyjna podtynkowa Ø60', unit: 'szt.', qty: boxes, note: '1 na moduł gniazda, łącznika i gniazda teletechnicznego' })
  for (const t of types) materials.push({ group: 'osprzęt', name: t.name, unit: 'szt.', qty: t.count, note: t.modules !== t.count ? `${t.modules} modułów` : '' })
  // aparatura do rozdzielnicy: zabezpieczenia obwodów
  const prot = new Map<string, string[]>()
  for (const c of circuits) {
    const p = c.protection.trim()
    if (p) prot.set(p, [...(prot.get(p) ?? []), c.label])
  }
  for (const [p, labels] of [...prot].sort((a, b) => a[0].localeCompare(b[0], 'pl', { numeric: true })))
    materials.push({ group: 'aparatura', name: `Wyłącznik nadprądowy ${p}`, unit: 'szt.', qty: labels.length, note: `obwody ${labels.join(', ')}` })
  // rozdzielnica: różnicówki wg grup, rozłącznik, ogranicznik przepięć, obudowa (gdy są obwody z zabezpieczeniem)
  const cols = boardColumns(project.circuits.filter((c) => circuits.some((r) => r.id === c.id)))
  if (cols.some((c) => c.circuit.protection)) {
    const bs = boardSettings(settings)
    const rcds = [...new Set(cols.map((c) => c.rcd).filter(Boolean))]
    if (rcds.length && bs.rcdType) materials.push({ group: 'aparatura', name: `Wyłącznik różnicowoprądowy ${bs.rcdType}`, unit: 'szt.', qty: rcds.length, note: rcds.join(', ') })
    if (bs.mainSwitch) materials.push({ group: 'aparatura', name: `Rozłącznik izolacyjny ${bs.mainSwitch.replace(/^FR\s*/i, '')}`, unit: 'szt.', qty: 1, note: 'wyłącznik główny rozdzielnicy' })
    if (bs.spd) materials.push({ group: 'aparatura', name: `Ogranicznik przepięć ${bs.spd.replace(/^SPD\s*/i, '')}`, unit: 'szt.', qty: 1, note: '' })
    const mod = boardModules(cols, bs)
    const enc = boardEnclosure(mod)
    materials.push({ group: 'aparatura', name: `Obudowa rozdzielnicy ${enc.rows}×12 modułów`, unit: 'szt.', qty: 1, note: `aparaty zajmują ${mod} modułów, z rezerwą ok. 20%` })
  }
  // robocizna: punkty elektryczne (rynek wycenia „za punkt”) i podłączenie obwodów w rozdzielnicy
  for (const c of categories) {
    const name = LABOR_NAMES[c.category]
    if (name) materials.push({ group: 'robocizna', name, unit: 'szt.', qty: c.points, note: '' })
  }
  const powered = circuits.filter((c) => c.kind !== 'lowvoltage' && (c.points > 0 || c.routeLengthM !== 0)).length
  // bruzdy: wspólne odcinki kilku tras (jedna bruzda, kilka przewodów) i wspólne zejścia do punktu liczone raz
  const chase = chaseLength(project, routes)
  if (chase.m > 0) materials.push({ group: 'robocizna', name: 'Wykucie bruzdy', unit: 'm', qty: Math.ceil(chase.m - 1e-9), note: `${String(chase.m).replace('.', ',')} m: piony do puszek i trasy w ścianach, wspólne bruzdy liczone raz${chase.partial ? '; bez tras na stronach bez skali' : ''}` })
  if (trayM > 0) materials.push({ group: 'robocizna', name: 'Montaż korytka instalacyjnego', unit: 'm', qty: Math.ceil(trayM - 1e-9), note: '' })
  if (powered) materials.push({ group: 'robocizna', name: 'Podłączenie obwodu w rozdzielnicy', unit: 'szt.', qty: powered, note: '' })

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

/** Nazwy pozycji robocizny za punkty (do dopasowania z biblioteką Wycen po nazwie). */
export const LABOR_NAMES: Partial<Record<CountAs, string>> = {
  outlet: 'Wykonanie punktu elektrycznego – gniazdo',
  switch: 'Wykonanie punktu elektrycznego – łącznik',
  light: 'Wykonanie punktu oświetleniowego',
  device: 'Wykonanie punktu zasilania urządzenia',
  sensor: 'Wykonanie punktu – czujnik, sterowanie',
  lowvoltage: 'Wykonanie punktu teletechnicznego',
  board: 'Montaż rozdzielnicy',
}

/** Wiersz obwodu: punkty, metry przewodu, rozdzielnica, najdalszy punkt, spadek napięcia i ostrzeżenia. */
function circuitRow(project: Project, c: Circuit, symbols: SymbolElement[], routes: LineElement[], routeRows: RouteRow[]): CircuitRow {
  const pts = symbols.filter((s) => s.props.circuitId === c.id && getSymbol(s.symbolId)?.countAs !== 'board')
  const rs = routeRows.filter((r) => r.circuitId === c.id)
  const lines = routes.filter((r) => r.circuitId === c.id)
  const byCategory: Partial<Record<CountAs, number>> = {}
  for (const s of pts) {
    const cat = getSymbol(s.symbolId)?.countAs
    if (cat) byCategory[cat] = (byCategory[cat] ?? 0) + 1
  }
  const acc = rs.reduce<ScaleAccuracy>((a, r) => worst(a, r.accuracy), 'calibrated')
  const len = rs.length === 0 ? 0 : rs.some((r) => r.totalM === null) ? null : round2(rs.reduce((s, r) => s + (r.totalM ?? 0), 0))
  const preset = kindPreset(c.kind)
  const cable = c.cableType ?? ''
  const warnings: string[] = []

  // graf tras obwodu: wierzchołki = punkty, krawędzie = trasy (rzut + piony, bez zapasów)
  const adj = new Map<string, { to: string; m: number }[]>()
  const touched = new Set<string>()
  const boards = new Set<string>()
  for (const l of lines) {
    const row = rs.find((r) => r.id === l.id)
    for (const id of [l.fromElementId, l.toElementId]) {
      const el = id ? project.elements[id] : undefined
      if (el?.type !== 'symbol') continue
      touched.add(el.id)
      if (getSymbol(el.symbolId)?.countAs === 'board') boards.add(el.id)
    }
    if (!l.fromElementId || !l.toElementId || !row || row.lengthM === null) continue
    const m = row.lengthM + row.verticalM
    adj.set(l.fromElementId, [...(adj.get(l.fromElementId) ?? []), { to: l.toElementId, m }])
    adj.set(l.toElementId, [...(adj.get(l.toElementId) ?? []), { to: l.fromElementId, m }])
  }
  // najkrótsza droga od rozdzielnicy do każdego punktu (Dijkstra – grafy są małe)
  const dist = new Map<string, number>()
  for (const b of boards) dist.set(b, 0)
  const open = new Set(boards)
  while (open.size) {
    let cur = ''
    for (const id of open) if (!cur || dist.get(id)! < dist.get(cur)!) cur = id
    open.delete(cur)
    for (const e of adj.get(cur) ?? []) {
      const d = dist.get(cur)! + e.m
      if (d < (dist.get(e.to) ?? Infinity)) {
        dist.set(e.to, d)
        open.add(e.to)
      }
    }
  }
  const reached = pts.filter((p) => dist.has(p.id))
  const farthest = boards.size && reached.length ? round2(Math.max(...reached.map((p) => dist.get(p.id)!))) : null

  const unrouted = pts.filter((p) => !touched.has(p.id)).length
  if (unrouted) warnings.push(`${unrouted} ${unrouted === 1 ? 'punkt nie ma' : 'punktów nie ma'} trasy przewodu – narysuj zasilanie albo mostek.`)
  const electrical = c.kind !== 'lowvoltage' && c.kind !== 'other'
  if (electrical && pts.length && !boards.size && lines.length) warnings.push('obwód nie dochodzi do rozdzielnicy – poprowadź trasę do symbolu rozdzielnicy.')
  else if (boards.size && reached.length < pts.length - unrouted) warnings.push('część punktów nie ma połączenia trasami z rozdzielnicą.')

  // zabezpieczenie a przekrój przewodu
  const spec = parseCable(cable)
  const ps = parseProtection(c.protection)
  const three = isThreePhase(c.kind, c.protection, cable)
  if (spec && ps && electrical) {
    const iz = ampacity(spec, three)
    if (iz !== null && ps.amps > iz)
      warnings.push(`zabezpieczenie ${c.protection} jest za duże dla przewodu ${cable} (obciążalność ok. ${String(iz).replace('.', ',')} A przy ułożeniu w rurce w ścianie).`)
  }
  // spadek napięcia do najdalszego punktu
  let dropPct: number | null = null
  if (c.powerW && spec && farthest !== null) {
    dropPct = Math.round(voltageDropPct(c.powerW, farthest, spec.mm2, three) * 100) / 100
    if (preset.dropLimitPct && dropPct > preset.dropLimitPct)
      warnings.push(`spadek napięcia ${String(dropPct).replace('.', ',')}% przekracza ${preset.dropLimitPct}% – zwiększ przekrój albo skróć obwód.`)
  }
  const boardLabel = [...boards].map((id) => {
    const el = project.elements[id]
    return el?.type === 'symbol' ? (el.number ?? getSymbol(el.symbolId)?.name ?? '') : ''
  }).filter(Boolean).join(', ')

  return {
    id: c.id, label: c.label, name: c.name, points: pts.length, byCategory, routeLengthM: len, accuracy: rs.length ? acc : 'calibrated',
    cables: [...new Set(rs.map((r) => r.cable).filter(Boolean))],
    kind: c.kind ? preset.label : '', cable, protection: c.protection ?? '', board: boardLabel,
    farthestM: farthest, dropPct, dropLimitPct: preset.dropLimitPct, unrouted, warnings,
  }
}
