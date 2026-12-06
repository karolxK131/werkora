import { getSymbol } from '../symbols/library'
import type { Project, SymbolElement } from '../model/types'

/** Zamienia wzorzec na numer: {n} – kolejny numer, {o} – oznaczenie obwodu (lub pusty). */
export function formatNumber(pattern: string, n: number, circuitLabel = ''): string {
  return pattern.replace('{n}', String(n)).replace('{o}', circuitLabel)
}

function patternFor(project: Project, countAs: string): string | undefined {
  return project.numbering.rules.find((r) => r.countAs === countAs)?.pattern
}

/** Wyciąga liczbę z numeru zgodnego ze wzorcem (np. 'G12' dla 'G{n}' -> 12). */
export function parseNumber(pattern: string, value: string): number | null {
  const esc = pattern.replace(/[.*+?^${}()|[\]\\]/g, '\\$&').replace('\\{n\\}', '(\\d+)').replace('\\{o\\}', '.*?')
  const m = new RegExp(`^${esc}$`).exec(value)
  return m ? Number(m[1]) : null
}

function scopeKey(project: Project, el: SymbolElement): string {
  return project.numbering.scope === 'page' ? el.page : '*'
}

/** Najmniejszy wolny numer dla kategorii elementu (z uwzględnieniem numerów ręcznych). */
export function nextNumber(project: Project, el: SymbolElement): string | undefined {
  const def = getSymbol(el.symbolId)
  if (!def) return undefined
  const pattern = patternFor(project, def.countAs)
  if (!pattern) return undefined
  const used = new Set<number>()
  const scope = scopeKey(project, el)
  for (const other of Object.values(project.elements)) {
    if (other.type !== 'symbol' || other.id === el.id || !other.number) continue
    if (getSymbol(other.symbolId)?.countAs !== def.countAs || scopeKey(project, other) !== scope) continue
    const n = parseNumber(pattern, other.number)
    if (n !== null) used.add(n)
  }
  let n = 1
  while (used.has(n)) n++
  const circuit = project.circuits.find((c) => c.id === el.props.circuitId)
  return formatNumber(pattern, n, circuit?.label)
}

/**
 * Przenumerowanie automatyczne: elementy bez ręcznego numeru dostają kolejne numery
 * w kolejności stron, a na stronie – od lewej do prawej, z góry na dół (wierszami co ~1/20 wysokości).
 * Numery ręczne nie są zmieniane i są pomijane przy nadawaniu.
 */
export function renumber(project: Project): Record<string, string> {
  const result: Record<string, string> = {}
  const pageIdx = new Map(project.pageOrder.map((k, i) => [k, i]))
  const els = Object.values(project.elements).filter((e): e is SymbolElement => e.type === 'symbol')
  const groups = new Map<string, SymbolElement[]>()
  for (const e of els) {
    const def = getSymbol(e.symbolId)
    if (!def || !patternFor(project, def.countAs)) continue
    const k = `${def.countAs}|${scopeKey(project, e)}`
    groups.set(k, [...(groups.get(k) ?? []), e])
  }
  for (const [k, list] of groups) {
    const countAs = k.split('|')[0]!
    const pattern = patternFor(project, countAs)!
    const used = new Set<number>()
    for (const e of list) if (e.numberManual && e.number) {
      const n = parseNumber(pattern, e.number)
      if (n !== null) used.add(n)
    }
    const auto = list.filter((e) => !e.numberManual)
    auto.sort((a, b) => {
      const pa = pageIdx.get(a.page) ?? 0
      const pb = pageIdx.get(b.page) ?? 0
      if (pa !== pb) return pa - pb
      const h = project.pages[a.page]?.height ?? 1000
      const band = h / 20
      const ra = Math.floor(a.y / band)
      const rb = Math.floor(b.y / band)
      return ra !== rb ? ra - rb : a.x - b.x
    })
    let n = 1
    for (const e of auto) {
      while (used.has(n)) n++
      const circuit = project.circuits.find((c) => c.id === e.props.circuitId)
      result[e.id] = formatNumber(pattern, n, circuit?.label)
      n++
    }
  }
  return result
}
