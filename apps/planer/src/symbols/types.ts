/** Prymityw rysunku symbolu. Współrzędne w mm (na wydruku, przy skali elementu 1), oś Y w dół. */
export type Primitive =
  | { k: 'path'; d: string; fill?: 'none' | 'solid'; w?: number }
  | { k: 'text'; x: number; y: number; text: string; size: number; anchor?: 'start' | 'middle' | 'end'; bold?: boolean }

export type CountAs = 'outlet' | 'switch' | 'light' | 'board' | 'sensor' | 'device' | 'lowvoltage' | 'other'

export interface ParamDefault {
  mountingHeightCm?: number
  modules?: number
  supply?: string
}

export interface SymbolDef {
  id: string
  trade: 'electrical'
  category: string
  name: string
  keywords: string[]
  countAs: CountAs
  /** prymitywy względem punktu wstawienia (0,0) */
  body: Primitive[]
  /** prostokąt obejmujący [x0, y0, x1, y1] w mm – do zaznaczania */
  bounds: [number, number, number, number]
  /** punkt przyłączenia przewodów w mm (domyślnie środek bounds) */
  port?: [number, number]
  /** czy symbol montowany na ścianie (punkt wstawienia = lico ściany) */
  wall: boolean
  defaults: ParamDefault
  /** opis do legendy, jeśli inny niż nazwa */
  legend?: string
}

export interface SymbolCategory {
  id: string
  name: string
  trade: 'electrical'
}
