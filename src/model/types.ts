import type { Point } from '../geometry/matrix'

export const SCHEMA_VERSION = 1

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
  /** zapas przewodu w mm (do przyszłych zestawień) */
  reserveMm?: number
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

export type Element = SymbolElement | LineElement | TextElement | MeasureElement | LegendElement
export type PointElement = SymbolElement | TextElement | LegendElement

export function isPointElement(el: Element): el is PointElement {
  return el.type === 'symbol' || el.type === 'text' || el.type === 'legend'
}

export interface Circuit {
  id: Id
  label: string
  name: string
  protection?: string
  color: string
}

export interface Room {
  id: Id
  name: string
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
  versions: VersionMeta[]
}
