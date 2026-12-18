import type { Point } from '../geometry/matrix'

export const SCHEMA_VERSION = 2

export type Id = string
/** `${sourceId}:${pageIndex}` */
export type PageKey = string

export interface SourceDocument {
  id: Id
  fileName: string
  sha256: string
  byteLength: number
  pageCount: number
}

export interface Calibration {
  p1: Point
  p2: Point
  /** rzeczywista długość odcinka p1-p2 w mm */
  realLengthMm: number
  /** mm rzeczywistości na 1 pt strony */
  mmPerPt: number
  method: 'two-point' | 'declared-scale'
  /** dla declared-scale: mianownik skali, np. 50 dla 1:50 */
  scaleDenominator?: number
}

export interface PageData {
  key: PageKey
  sourceId: Id
  index: number
  width: number
  height: number
  rotate: number
  box: [number, number, number, number]
  label?: string
  calibration?: Calibration
}

export interface Layer {
  id: Id
  name: string
  visible: boolean
  locked: boolean
}

export interface LineStyle {
  color: string
  /** grubość w pt */
  width: number
  dash: 'solid' | 'dashed' | 'dotted' | 'dashdot'
}

export interface ElementBase {
  id: Id
  page: PageKey
  layerId: Id
  locked?: boolean
}

export interface SymbolProps {
  mountingHeightCm?: number
  modules?: number
  supply?: string
  circuitId?: Id
  roomId?: Id
  /** pomieszczenie wybrane ręcznie – automatyczne przypisanie z obrysów go nie zmienia */
  roomManual?: boolean
  notes?: string
  parameterSetId?: Id
  custom: Record<string, string | number | boolean>
}

export interface SymbolElement extends ElementBase {
  type: 'symbol'
  symbolId: string
  x: number
  y: number
  /** stopnie, zgodnie z ruchem wskazówek zegara */
  rotation: number
  scale: number
  number?: string
  numberManual: boolean
  props: SymbolProps
}

export type LineKind = 'auxiliary' | 'connection' | 'route'

/** Sposób ułożenia trasy: pod tynkiem w bruździe, w peszlu w bruździe, w stropie/posadzce w peszlu, natynkowo w korytku. */
export type RouteMethod = 'plaster' | 'conduit' | 'ceiling' | 'surface'

export interface LineElement extends ElementBase {
  type: 'line'
  kind: LineKind
  points: Point[]
  style: LineStyle
  fromElementId?: Id
  toElementId?: Id
  circuitId?: Id
  cableType?: string
  label?: string
  /** dodatkowy zapas przewodu w mm (ponad zapas na końcach z ustawień projektu) */
  reserveMm?: number
  /** wysokość prowadzenia trasy w cm (pusta = z ustawień projektu) */
  routeHeightCm?: number
  /** sposób ułożenia (pusty = z ustawień projektu) */
  method?: RouteMethod
}

export interface TextElement extends ElementBase {
  type: 'text'
  x: number
  y: number
  rotation: number
  text: string
  /** pt */
  size: number
  color: string
}

export interface MeasureElement extends ElementBase {
  type: 'measure'
  kind: 'distance' | 'area'
  points: Point[]
}

/** Legenda – blok opisujący użyte symbole i rodzaje linii; treść generowana automatycznie. */
export interface LegendElement extends ElementBase {
  type: 'legend'
  x: number
  y: number
  rotation: number
  scale: number
  title: string
  /** symbole z tej strony czy z całego projektu */
  scope: 'page' | 'project'
}

/** Obrys pomieszczenia na rzucie; dane pomieszczenia (nazwa, wysokość) w Project.rooms. */
export interface RoomElement extends ElementBase {
  type: 'room'
  roomId: Id
  points: Point[]
}

export type Element = SymbolElement | LineElement | TextElement | MeasureElement | LegendElement | RoomElement
export type PointElement = SymbolElement | TextElement | LegendElement

export function isPointElement(el: Element): el is PointElement {
  return el.type === 'symbol' || el.type === 'text' || el.type === 'legend'
}

/** Rodzaj obwodu – podpowiada przewód, zabezpieczenie i limit spadku napięcia. */
export type CircuitKind = 'lighting' | 'sockets' | 'power1' | 'power3' | 'lowvoltage' | 'other'

export interface Circuit {
  id: Id
  label: string
  name: string
  /** zabezpieczenie, np. „B16” albo „B16 3P” */
  protection?: string
  color: string
  kind?: CircuitKind
  /** przewód obwodu – trasy obwodu bez własnego typu przewodu liczą się jako ten przewód */
  cableType?: string
  /** moc obwodu w W (do spadku napięcia i bilansu faz; puste = bez sprawdzania spadku, w bilansie moc zakładana) */
  powerW?: number
  /** faza obwodu 1-fazowego (obwody 3-fazowe obciążają wszystkie fazy) */
  phase?: Phase
  /** grupa wyłącznika różnicowoprądowego, np. „RCD1” (pusta = bez różnicówki) */
  rcd?: string
}

export type Phase = 'L1' | 'L2' | 'L3'

export interface Room {
  id: Id
  name: string
  /** wysokość pomieszczenia w cm (informacyjnie) */
  heightCm?: number
}

/** Ustawienia projektu wpływające na zestawienia i nowe elementy. */
export interface ProjectSettings {
  /** domyślna wysokość prowadzenia tras w cm (np. 250 = pod stropem, 0 = w posadzce) */
  routeHeightCm: number
  /** zapas przewodu na każdym podłączonym końcu trasy, w cm */
  endReserveCm: number
  /** zapas przewodu przy rozdzielnicy (koniec trasy na rozdzielnicy), w cm; brak = jak na pozostałych końcach */
  boardReserveCm?: number
  /** rozdzielnica: rozłącznik główny, ogranicznik przepięć, typ różnicówki (pusty tekst = brak aparatu) */
  boardMainSwitch?: string
  boardSpd?: string
  boardRcdType?: string
  /** automatyczne opisy tras na planie i w PDF (obwód, przewód, długość); brak = włączone */
  routeLabels?: boolean
  /** domyślny sposób ułożenia tras */
  routeMethod?: RouteMethod
  /** naddatek na odpad przy zamawianiu przewodów, w % */
  cableWastePercent: number
  /** skala nowych symboli (1 = rozmiar z biblioteki) */
  symbolScale: number
}

export interface ParameterField {
  key: string
  label: string
  kind: 'text' | 'number' | 'boolean' | 'select'
  options?: string[]
  unit?: string
}

export interface ParameterSet {
  id: Id
  name: string
  fields: ParameterField[]
}

export interface NumberingRule {
  /** kategoria liczenia, np. 'outlet', 'switch', 'light' */
  countAs: string
  pattern: string
}

export interface NumberingSettings {
  rules: NumberingRule[]
  /** numeracja osobno na każdej stronie czy w całym projekcie */
  scope: 'project' | 'page'
  auto: boolean
}

export interface VersionMeta {
  id: Id
  name: string
  createdAt: string
  note?: string
}

export interface Project {
  schemaVersion: number
  id: Id
  name: string
  createdAt: string
  updatedAt: string
  sources: SourceDocument[]
  pages: Record<PageKey, PageData>
  pageOrder: PageKey[]
  layers: Layer[]
  elements: Record<Id, Element>
  order: Id[]
  circuits: Circuit[]
  rooms: Room[]
  parameterSets: ParameterSet[]
  numbering: NumberingSettings
  settings: ProjectSettings
  versions: VersionMeta[]
}
