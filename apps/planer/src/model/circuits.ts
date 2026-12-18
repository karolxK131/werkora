// Obwody: katalog przewodów, rodzaje obwodów z podpowiedziami, sprawdzenie zabezpieczenia i spadku napięcia.
// Wartości domyślne to praktyka instalacji mieszkaniowych w Polsce – elektryk może je zmienić w każdym obwodzie.
import type { CircuitKind } from './types'

export interface CablePreset { name: string; group: string }

/** Typowe przewody (lista podpowiedzi – można wpisać dowolny inny). */
export const CABLE_CATALOG: CablePreset[] = [
  { name: 'YDYp 3×1,5', group: 'Podtynkowe płaskie' },
  { name: 'YDYp 3×2,5', group: 'Podtynkowe płaskie' },
  { name: 'YDYp 4×1,5', group: 'Podtynkowe płaskie' },
  { name: 'YDYp 5×1,5', group: 'Podtynkowe płaskie' },
  { name: 'YDYp 5×2,5', group: 'Podtynkowe płaskie' },
  { name: 'YDYp 5×4', group: 'Podtynkowe płaskie' },
  { name: 'YDYp 5×6', group: 'Podtynkowe płaskie' },
  { name: 'YDY 3×1,5', group: 'Okrągłe' },
  { name: 'YDY 3×2,5', group: 'Okrągłe' },
  { name: 'YDY 5×2,5', group: 'Okrągłe' },
  { name: 'YDY 5×4', group: 'Okrągłe' },
  { name: 'YDY 5×6', group: 'Okrągłe' },
  { name: 'YDY 5×10', group: 'Okrągłe' },
  { name: 'N2XH 3×1,5', group: 'Bezhalogenowe' },
  { name: 'N2XH 3×2,5', group: 'Bezhalogenowe' },
  { name: 'N2XH 5×2,5', group: 'Bezhalogenowe' },
  { name: 'YKY 5×10', group: 'Kable (WLZ, ziemia)' },
  { name: 'YKY 5×16', group: 'Kable (WLZ, ziemia)' },
  { name: 'H07V-K 1×6', group: 'Linki (połączenia, uziemienia)' },
  { name: 'H07V-K 1×10', group: 'Linki (połączenia, uziemienia)' },
  { name: 'UTP kat. 6', group: 'Teletechnika' },
  { name: 'FTP kat. 6', group: 'Teletechnika' },
  { name: 'RG6', group: 'Teletechnika' },
  { name: 'YTDY 4×0,5', group: 'Teletechnika' },
  { name: 'YTDY 8×0,5', group: 'Teletechnika' },
  { name: 'LIYY 2×0,75', group: 'Teletechnika' },
]

export const PROTECTIONS = ['B6', 'B10', 'B13', 'B16', 'B20', 'B25', 'B32', 'B16 3P', 'B20 3P', 'B25 3P', 'B32 3P', 'C10', 'C16', 'C20', 'C16 3P', 'C20 3P']

export interface KindPreset { kind: CircuitKind; label: string; cable: string; protection: string; dropLimitPct: number }

/** Rodzaje obwodów: podpowiedź przewodu i zabezpieczenia oraz limit spadku napięcia
 *  (PN-HD 60364-5-52, zał. G: 3% oświetlenie, 5% pozostałe odbiorniki). */
export const KIND_PRESETS: KindPreset[] = [
  { kind: 'lighting', label: 'Oświetlenie', cable: 'YDYp 3×1,5', protection: 'B10', dropLimitPct: 3 },
  { kind: 'sockets', label: 'Gniazda', cable: 'YDYp 3×2,5', protection: 'B16', dropLimitPct: 5 },
  { kind: 'power1', label: 'Urządzenie 1-fazowe', cable: 'YDYp 3×2,5', protection: 'B16', dropLimitPct: 5 },
  { kind: 'power3', label: 'Siła 3-fazowa (płyta, pompa)', cable: 'YDYp 5×2,5', protection: 'B16 3P', dropLimitPct: 5 },
  { kind: 'lowvoltage', label: 'Teletechnika', cable: 'UTP kat. 6', protection: '', dropLimitPct: 0 },
  { kind: 'other', label: 'Inny', cable: '', protection: '', dropLimitPct: 5 },
]

export const kindPreset = (k?: CircuitKind): KindPreset => KIND_PRESETS.find((p) => p.kind === k) ?? KIND_PRESETS[KIND_PRESETS.length - 1]!

export interface CableSpec { cores: number; mm2: number }

/** Liczba żył i przekrój z nazwy przewodu: „YDYp 3×2,5” → 3 × 2,5 mm². Teletechnika i nazwy bez przekroju → null. */
export function parseCable(name?: string): CableSpec | null {
  if (!name) return null
  const m = /(\d+)\s*[×xX*]\s*(\d+(?:[.,]\d+)?)/.exec(name)
  if (!m) return null
  const cores = Number(m[1])
  const mm2 = Number(m[2]!.replace(',', '.'))
  if (!(cores > 0) || !(mm2 > 0) || mm2 < 0.75) return null  // 0,5 mm² = przewody sygnałowe, bez sprawdzania
  return { cores, mm2 }
}

export interface ProtectionSpec { amps: number; poles: 1 | 3 }

/** „B16” → 16 A, 1 biegun; „C20 3P” → 20 A, 3 bieguny. */
export function parseProtection(p?: string): ProtectionSpec | null {
  if (!p) return null
  const m = /[BCD]?\s*(\d+(?:[.,]\d+)?)\s*A?/i.exec(p)
  if (!m) return null
  const amps = Number(m[1]!.replace(',', '.'))
  if (!(amps > 0)) return null
  return { amps, poles: /3\s*P|3F|3-?faz/i.test(p) ? 3 : 1 }
}

/** Obciążalność długotrwała Iz [A] przewodów Cu w izolacji PVC, sposób ułożenia B2 (przewód w rurce w ścianie),
 *  2 lub 3 żyły obciążone, 30 °C – PN-HD 60364-5-52, tab. B.52.2/B.52.4. Ostrożne założenie dla tynku i peszla. */
const IZ_B2: Record<number, [number, number]> = { 1: [13, 11.5], 1.5: [16.5, 15], 2.5: [23, 20], 4: [30, 27], 6: [38, 34], 10: [52, 46], 16: [69, 62] }

export function ampacity(spec: CableSpec, threePhase: boolean): number | null {
  const row = IZ_B2[spec.mm2]
  return row ? row[threePhase ? 1 : 0] : null
}

/** Spadek napięcia w % przy mocy P [W] na długości L [m] (jednostronnie), Cu γ = 56 m/(Ω·mm²), cos φ ≈ 1.
 *  1-fazowo: ΔU% = 200·P·L / (γ·S·230²); 3-fazowo: ΔU% = 100·P·L / (γ·S·400²). */
export function voltageDropPct(powerW: number, lengthM: number, mm2: number, threePhase: boolean): number {
  const U = threePhase ? 400 : 230
  return ((threePhase ? 100 : 200) * powerW * lengthM) / (56 * mm2 * U * U)
}

export const isThreePhase = (kind?: CircuitKind, protection?: string, cable?: string) =>
  kind === 'power3' || parseProtection(protection)?.poles === 3 || (kind !== 'lowvoltage' && parseCable(cable)?.cores === 5)

/** Kolejne wolne oznaczenie obwodu: O1, O2, … */
export function nextCircuitLabel(labels: string[]): string {
  const used = new Set(labels.map((l) => l.toLocaleLowerCase('pl')))
  for (let n = 1; ; n++) if (!used.has(`o${n}`)) return `O${n}`
}

export const ROUTE_METHODS: { id: import('./types').RouteMethod; label: string }[] = [
  { id: 'plaster', label: 'Pod tynkiem (bruzda)' },
  { id: 'conduit', label: 'W peszlu pod tynkiem' },
  { id: 'ceiling', label: 'W stropie / posadzce (peszel)' },
  { id: 'surface', label: 'Natynkowo (korytko)' },
]

/** Średnica rury karbowanej dla przewodu (jeden przewód w rurze). */
export function conduitSize(cable?: string): number {
  const c = parseCable(cable)
  if (!c) return 20
  if (c.mm2 >= 4) return 32
  if (c.cores >= 4) return 25
  return 20
}

/** Moc zakładana, gdy obwód nie ma wpisanej mocy (tylko do bilansu faz – orientacyjnie). */
const ASSUMED_W: Record<CircuitKind, number> = { lighting: 300, sockets: 1500, power1: 2000, power3: 6000, lowvoltage: 0, other: 500 }

type CircuitLike = { id: string; label: string; kind?: CircuitKind; powerW?: number; protection?: string; cableType?: string; phase?: 'L1' | 'L2' | 'L3' }

export function circuitLoad(c: CircuitLike): { w: number; assumed: boolean } {
  return c.powerW ? { w: c.powerW, assumed: false } : { w: ASSUMED_W[c.kind ?? 'other'], assumed: true }
}

export const PHASES = ['L1', 'L2', 'L3'] as const

export const isThreePhaseCircuit = (c: CircuitLike) => c.kind !== 'lowvoltage' && isThreePhase(c.kind, c.protection, c.cableType)

/** Obciążenie faz [W]: obwody 3-fazowe po 1/3 na każdą fazę, 1-fazowe na swoją fazę (bez fazy – nieprzypisane). */
export function phaseLoads(circuits: CircuitLike[]) {
  const out = { L1: 0, L2: 0, L3: 0, unassigned: 0, assumed: false }
  for (const c of circuits) {
    if (c.kind === 'lowvoltage') continue
    const { w, assumed } = circuitLoad(c)
    if (!w) continue
    out.assumed ||= assumed
    if (isThreePhaseCircuit(c)) for (const p of PHASES) out[p] += w / 3
    else if (c.phase) out[c.phase] += w
    else out.unassigned += w
  }
  return out
}

/** Asymetria obciążenia faz w % (największa − najmniejsza względem największej). */
export function phaseAsymmetryPct(l: { L1: number; L2: number; L3: number }): number {
  const v = [l.L1, l.L2, l.L3]
  const max = Math.max(...v)
  return max > 0 ? Math.round(((max - Math.min(...v)) / max) * 100) : 0
}

/** Rozkład obwodów 1-fazowych na fazy: od największej mocy do najlżej obciążonej fazy (zachłannie). */
export function balancePhases(circuits: CircuitLike[]): Record<string, 'L1' | 'L2' | 'L3'> {
  const load = { L1: 0, L2: 0, L3: 0 }
  for (const c of circuits) if (isThreePhaseCircuit(c)) for (const p of PHASES) load[p] += circuitLoad(c).w / 3
  const single = circuits.filter((c) => c.kind !== 'lowvoltage' && !isThreePhaseCircuit(c))
    .sort((a, b) => circuitLoad(b).w - circuitLoad(a).w || a.label.localeCompare(b.label, 'pl', { numeric: true }))
  const out: Record<string, 'L1' | 'L2' | 'L3'> = {}
  for (const c of single) {
    const p = PHASES.reduce((best, x) => (load[x] < load[best] ? x : best), 'L1' as 'L1' | 'L2' | 'L3')
    out[c.id] = p
    load[p] += circuitLoad(c).w
  }
  return out
}
