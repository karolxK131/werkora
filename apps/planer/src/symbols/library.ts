import { ELECTRICAL_CATEGORIES, ELECTRICAL_SYMBOLS } from './electrical'
import { PNEN_CATEGORIES, PNEN_SYMBOLS } from './pnen60617'
import type { SymbolCategory, SymbolDef } from './types'

/** Rejestr symboli – nowe branże dodaje się przez registerSymbols bez zmian w edytorze. */
const symbols = new Map<string, SymbolDef>()
const categories: SymbolCategory[] = []

export function registerSymbols(cats: SymbolCategory[], defs: SymbolDef[]) {
  for (const c of cats) if (!categories.some((x) => x.id === c.id)) categories.push(c)
  for (const d of defs) {
    if (symbols.has(d.id)) throw new Error(`Zduplikowany symbol: ${d.id}`)
    symbols.set(d.id, d)
  }
}

registerSymbols(ELECTRICAL_CATEGORIES, ELECTRICAL_SYMBOLS)
registerSymbols(PNEN_CATEGORIES, PNEN_SYMBOLS)

export const MM_TO_PT = 72 / 25.4

export function getSymbol(id: string): SymbolDef | undefined {
  return symbols.get(id)
}

export function allSymbols(): SymbolDef[] {
  return [...symbols.values()]
}

export function allCategories(): SymbolCategory[] {
  return categories
}

const norm = (s: string) => s.toLocaleLowerCase('pl').normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/ł/g, 'l')

/** Wyszukiwanie po nazwie i słowach kluczowych, bez polskich znaków, wszystkie słowa muszą pasować. */
export function searchSymbols(query: string): SymbolDef[] {
  const words = norm(query).split(/\s+/).filter(Boolean)
  if (!words.length) return allSymbols()
  return allSymbols().filter((s) => {
    const hay = norm([s.name, ...s.keywords, s.category].join(' '))
    return words.every((w) => hay.includes(w))
  })
}

/** Punkt przyłączenia symbolu w mm (lokalnie). */
export function symbolPort(def: SymbolDef): [number, number] {
  if (def.port) return def.port
  const [x0, y0, x1, y1] = def.bounds
  return [(x0 + x1) / 2, (y0 + y1) / 2]
}
