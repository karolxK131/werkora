// Schemat jednokreskowy rozdzielnicy generowany z obwodów projektu: zasilanie → rozłącznik główny → szyna,
// ogranicznik przepięć, grupy różnicówek z obwodami, pod każdym wyłącznik nadprądowy i opis obwodu.
// Geometria (prymitywy w pt) jest wspólna dla podglądu SVG i dla PDF.
import type { Circuit, Project, ProjectSettings } from '../model/types'
import { isThreePhaseCircuit, parseProtection } from '../model/circuits'

export type Prim =
  | { k: 'line'; x1: number; y1: number; x2: number; y2: number; w?: number; dash?: boolean }
  | { k: 'rect'; x: number; y: number; w: number; h: number; fill?: boolean }
  | { k: 'text'; x: number; y: number; t: string; size: number; anchor?: 'start' | 'middle' | 'end'; bold?: boolean }

export interface BoardDiagram { width: number; height: number; prims: Prim[]; modules: number; columns: Column[] }

export interface Column { circuit: Circuit; rcd: string | null; threePhase: boolean }

export const DEFAULT_BOARD = { mainSwitch: 'FR 3P 63A', spd: 'SPD T1+T2', rcdType: '4P 40A 30mA typ A' }

type BoardSettings = Pick<ProjectSettings, 'boardMainSwitch' | 'boardSpd' | 'boardRcdType'>

export function boardSettings(s: BoardSettings) {
  return {
    mainSwitch: s.boardMainSwitch ?? DEFAULT_BOARD.mainSwitch,
    spd: s.boardSpd ?? DEFAULT_BOARD.spd,
    rcdType: s.boardRcdType ?? DEFAULT_BOARD.rcdType,
  }
}

const byLabel = (a: Circuit, b: Circuit) => a.label.localeCompare(b.label, 'pl', { numeric: true })

/** Obwody zasilane z rozdzielnicy (bez teletechniki), w kolejności: grupy różnicówek (wg nazwy), potem bez różnicówki. */
export function boardColumns(circuits: Circuit[]): Column[] {
  const power = circuits.filter((c) => c.kind !== 'lowvoltage')
  const groups = [...new Set(power.map((c) => c.rcd).filter((r): r is string => !!r))].sort((a, b) => a.localeCompare(b, 'pl', { numeric: true }))
  const cols: Column[] = []
  for (const g of groups) for (const c of power.filter((x) => x.rcd === g).sort(byLabel)) cols.push({ circuit: c, rcd: g, threePhase: isThreePhaseCircuit(c) })
  for (const c of power.filter((x) => !x.rcd).sort(byLabel)) cols.push({ circuit: c, rcd: null, threePhase: isThreePhaseCircuit(c) })
  return cols
}

/** Liczba modułów (szerokość 18 mm) aparatów: MCB 1P = 1, 3P = 3; różnicówka 4P = 4, 2P = 2; rozłącznik 3P = 3, 4P = 4; SPD = 4. */
export function boardModules(cols: Column[], s: ReturnType<typeof boardSettings>): number {
  let n = 0
  for (const c of cols) if (c.circuit.protection) n += parseProtection(c.circuit.protection)?.poles === 3 || c.threePhase ? 3 : 1
  const rcds = new Set(cols.map((c) => c.rcd).filter(Boolean)).size
  n += rcds * (/2P/i.test(s.rcdType) ? 2 : 4)
  if (s.mainSwitch) n += /4P/i.test(s.mainSwitch) ? 4 : 3
  if (s.spd) n += 4
  return n
}

/** Proponowana obudowa: rzędy po 12 modułów z ~20% rezerwy. */
export function boardEnclosure(modules: number): { rows: number; modules: number } {
  const rows = Math.max(1, Math.ceil((modules * 1.2) / 12))
  return { rows, modules: rows * 12 }
}

/** Automatyczne grupy różnicówek: obwody gniazd i urządzeń po maks. `perRcd` na różnicówkę; oświetlenie bez różnicówki. */
export function autoRcdGroups(circuits: Circuit[], perRcd = 5): Record<string, string | undefined> {
  const out: Record<string, string | undefined> = {}
  const guarded = circuits.filter((c) => c.kind !== 'lowvoltage' && c.kind !== 'lighting').sort(byLabel)
  guarded.forEach((c, i) => (out[c.id] = `RCD${Math.floor(i / perRcd) + 1}`))
  for (const c of circuits) if (c.kind === 'lighting') out[c.id] = undefined
  return out
}

const COL = 66
const X0 = 150

export function buildBoardDiagram(project: Project): BoardDiagram {
  const s = boardSettings(project.settings)
  const cols = boardColumns(project.circuits)
  const P: Prim[] = []
  const line = (x1: number, y1: number, x2: number, y2: number, w = 1, dash = false) => P.push({ k: 'line', x1, y1, x2, y2, w, dash })
  const text = (x: number, y: number, t: string, size = 8, anchor: 'start' | 'middle' | 'end' = 'middle', bold = false) => t && P.push({ k: 'text', x, y, t, size, anchor, bold })
  const box = (x: number, y: number, w: number, h: number) => P.push({ k: 'rect', x, y, w, h })

  const yBus = 110
  const width = Math.max(X0 + Math.max(cols.length, 1) * COL + 20, 420)
  // zasilanie i rozłącznik główny
  text(20, 24, 'Zasilanie 3/N/PE ~400 V', 9, 'start', true)
  text(20, 36, `Rozdzielnica: ${project.name}`, 8, 'start')
  line(60, 44, 60, 58)
  if (s.mainSwitch) {
    box(44, 58, 32, 30)
    line(52, 82, 68, 64, 1)  // styk rozłącznika
    text(84, 76, s.mainSwitch, 8, 'start', true)
  } else line(60, 58, 60, 88)
  line(60, 88, 60, yBus)
  // szyna L1/L2/L3/N
  line(60, yBus, width - 20, yBus, 2.5)
  text(width - 20, yBus - 6, 'L1, L2, L3, N, PE', 7, 'end')
  // ogranicznik przepięć
  if (s.spd) {
    line(110, yBus, 110, yBus + 20)
    box(98, yBus + 20, 24, 26)
    line(103, yBus + 40, 117, yBus + 26)
    line(110, yBus + 46, 110, yBus + 58)
    line(102, yBus + 58, 118, yBus + 58)  // uziemienie
    line(105, yBus + 62, 115, yBus + 62)
    line(108, yBus + 66, 112, yBus + 66)
    text(110, yBus + 80, s.spd, 7)
  }
  const yRcd = yBus + 28
  const yMcb = yBus + 96
  const yTxt = yMcb + 50
  // grupy różnicówek
  let i = 0
  while (i < cols.length) {
    const g = cols[i]!.rcd
    let j = i
    while (j < cols.length && cols[j]!.rcd === g) j++
    const xa = X0 + i * COL + COL / 2
    const xb = X0 + (j - 1) * COL + COL / 2
    if (g) {
      const xm = (xa + xb) / 2
      line(xm, yBus, xm, yRcd)
      box(Math.min(xa, xm - 26) - 4, yRcd, Math.max(xb - xa, 52) + 8, 30)
      text(xm, yRcd + 13, g, 8, 'middle', true)
      text(xm, yRcd + 24, s.rcdType, 6.5)
      line(xa, yRcd + 46, xb, yRcd + 46, 1.5)
      line(xm, yRcd + 30, xm, yRcd + 46)
    }
    for (let k = i; k < j; k++) {
      const c = cols[k]!
      const x = X0 + k * COL + COL / 2
      line(x, g ? yRcd + 46 : yBus, x, yMcb)
      // wyłącznik nadprądowy
      box(x - 11, yMcb, 22, 28)
      line(x - 6, yMcb + 22, x + 6, yMcb + 8)
      text(x + 14, yMcb + 17, c.circuit.protection ?? '—', 7.5, 'start', true)
      line(x, yMcb + 28, x, yTxt - 10)
      // opis obwodu
      const phase = c.threePhase ? 'L1L2L3' : (c.circuit.phase ?? '')
      text(x, yTxt, c.circuit.label, 9, 'middle', true)
      text(x, yTxt + 11, phase, 7)
      text(x, yTxt + 22, c.circuit.cableType ?? '', 6.5)
      for (const [n, part] of wrap(c.circuit.name, 14).slice(0, 2).entries()) text(x, yTxt + 33 + n * 9, part, 6.5)
      if (c.circuit.powerW) text(x, yTxt + 53, `${(c.circuit.powerW / 1000).toLocaleString('pl-PL', { maximumFractionDigits: 2 })} kW`, 6.5)
    }
    i = j
  }
  if (!cols.length) text(X0 + 120, yMcb, 'Brak obwodów – dodaj obwody w zakładce Obwody', 9)
  const modules = boardModules(cols, s)
  const enc = boardEnclosure(modules)
  text(20, yTxt + 80, `Aparaty: ${modules} modułów · proponowana obudowa: ${enc.rows} × 12 = ${enc.modules} modułów (z rezerwą)`, 8, 'start')
  return { width, height: yTxt + 92, prims: P, modules, columns: cols }
}

function wrap(t: string, n: number): string[] {
  const out: string[] = []
  let cur = ''
  for (const w of t.split(/\s+/).filter(Boolean)) {
    if (cur && (cur + ' ' + w).length > n) {
      out.push(cur)
      cur = w
    } else cur = cur ? `${cur} ${w}` : w
  }
  if (cur) out.push(cur)
  return out
}
