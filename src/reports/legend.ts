import { getSymbol } from '../symbols/library'
import type { LegendElement, LineElement, Project } from '../model/types'

export type LegendEntry =
  | { kind: 'symbol'; symbolId: string; label: string; count: number }
  | { kind: 'line'; lineKind: LineElement['kind']; label: string; style: LineElement['style'] }
  | { kind: 'circuit'; label: string; color: string }

const LINE_LABELS: Record<LineElement['kind'], string> = {
  auxiliary: 'Linia pomocnicza',
  connection: 'Połączenie',
  route: 'Trasa przewodu',
}

/** Pozycje legendy: użyte symbole (w kolejności biblioteki), rodzaje linii i obwody. */
export function legendEntries(project: Project, legend: Pick<LegendElement, 'page' | 'scope'>): LegendEntry[] {
  const els = Object.values(project.elements).filter((e) => legend.scope === 'project' || e.page === legend.page)
  const counts = new Map<string, number>()
  const lineKinds = new Map<LineElement['kind'], LineElement['style']>()
  const circuits = new Set<string>()
  for (const e of els) {
    if (e.type === 'symbol') {
      counts.set(e.symbolId, (counts.get(e.symbolId) ?? 0) + 1)
      if (e.props.circuitId) circuits.add(e.props.circuitId)
    } else if (e.type === 'line') {
      if (!lineKinds.has(e.kind)) lineKinds.set(e.kind, e.style)
      if (e.circuitId) circuits.add(e.circuitId)
    }
  }
  const out: LegendEntry[] = []
  const ids = [...counts.keys()].sort((a, b) => a.localeCompare(b))
  for (const id of ids) {
    const def = getSymbol(id)
    out.push({ kind: 'symbol', symbolId: id, label: def?.legend ?? def?.name ?? id, count: counts.get(id)! })
  }
  for (const k of ['route', 'connection', 'auxiliary'] as const) {
    const style = lineKinds.get(k)
    if (style) out.push({ kind: 'line', lineKind: k, label: LINE_LABELS[k], style })
  }
  for (const c of project.circuits) if (circuits.has(c.id)) out.push({ kind: 'circuit', label: `Obwód ${c.label}${c.name ? ` – ${c.name}` : ''}`, color: c.color })
  return out
}

/** Wymiary legendy w pt przy skali 1. */
export const LEGEND = { width: 190, header: 14, row: 11, pad: 5, icon: 16 }

export function legendSize(entries: LegendEntry[], scale: number) {
  return { width: LEGEND.width * scale, height: (LEGEND.header + LEGEND.pad * 2 + Math.max(1, entries.length) * LEGEND.row) * scale }
}
