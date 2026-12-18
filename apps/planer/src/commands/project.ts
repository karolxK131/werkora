import type { Draft } from 'immer'
import { newId } from '../model/factory'
import type { Circuit, CircuitKind, Id, Project } from '../model/types'
import { PHASES, isThreePhaseCircuit, kindPreset, nextCircuitLabel, phaseLoads } from '../model/circuits'
import { getSymbol } from '../symbols/library'

type D = Draft<Project>

const CIRCUIT_COLORS = ['#c00000', '#0050c8', '#008a3e', '#b05f00', '#7a2db8', '#00838f', '#c2185b', '#5d6b00', '#4e342e', '#37474f']

/** Zwraca id pomieszczenia o tej nazwie, tworząc je w razie potrzeby. Pusta nazwa = brak. */
export function ensureRoom(d: D, name: string): Id | undefined {
  const n = name.trim()
  if (!n) return undefined
  const ex = d.rooms.find((r) => r.name.toLocaleLowerCase('pl') === n.toLocaleLowerCase('pl'))
  if (ex) return ex.id
  const id = newId('room')
  d.rooms.push({ id, name: n })
  return id
}

/** Zwraca id obwodu o tym oznaczeniu, tworząc go w razie potrzeby (z kolejnym kolorem). */
export function ensureCircuit(d: D, label: string): Id | undefined {
  const n = label.trim()
  if (!n) return undefined
  const ex = d.circuits.find((c) => c.label.toLocaleLowerCase('pl') === n.toLocaleLowerCase('pl'))
  if (ex) return ex.id
  const id = newId('obw')
  d.circuits.push({ id, label: n, name: '', color: CIRCUIT_COLORS[d.circuits.length % CIRCUIT_COLORS.length]! })
  return id
}

/** Nowy obwód z podpowiedziami dla rodzaju (przewód, zabezpieczenie); zwraca id. */
export function addCircuit(d: D, kind: CircuitKind = 'sockets', label?: string): Id {
  const p = kindPreset(kind)
  const id = newId('obw')
  d.circuits.push({
    id, label: label?.trim() || nextCircuitLabel(d.circuits.map((c) => c.label)), name: p.label, kind,
    color: CIRCUIT_COLORS[d.circuits.length % CIRCUIT_COLORS.length]!,
    ...(p.cable ? { cableType: p.cable } : {}), ...(p.protection ? { protection: p.protection } : {}),
  })
  // obwód 1-fazowy trafia na najmniej obciążoną fazę
  const c = d.circuits[d.circuits.length - 1]!
  if (kind !== 'lowvoltage' && !isThreePhaseCircuit(c)) {
    const l = phaseLoads(d.circuits.filter((x) => x.id !== id))
    c.phase = PHASES.reduce((best, x) => (l[x] < l[best] ? x : best), 'L1' as (typeof PHASES)[number])
  }
  return id
}

export function updateCircuit(d: D, id: Id, patch: Partial<Omit<Circuit, 'id'>>) {
  const c = d.circuits.find((x) => x.id === id)
  if (!c) return
  for (const [k, v] of Object.entries(patch)) {
    if (v === undefined || v === '') delete (c as Record<string, unknown>)[k]
    else (c as Record<string, unknown>)[k] = v
  }
}

/** Usuwa obwód; punkty i trasy zostają, tylko bez obwodu. */
export function deleteCircuit(d: D, id: Id) {
  d.circuits = d.circuits.filter((c) => c.id !== id)
  for (const el of Object.values(d.elements)) {
    if (el.type === 'symbol' && el.props.circuitId === id) delete el.props.circuitId
    if (el.type === 'line' && el.circuitId === id) delete el.circuitId
  }
}

/** Trasa należy do obwodu: jej końce-punkty bez obwodu też do niego trafiają (zasilanie, mostek). Rozdzielnice pomijane. */
export function attachEndsToCircuit(d: D, lineId: Id) {
  const l = d.elements[lineId]
  if (l?.type !== 'line' || !l.circuitId) return
  for (const id of [l.fromElementId, l.toElementId]) {
    const el = id ? d.elements[id] : undefined
    if (el?.type !== 'symbol' || el.props.circuitId) continue
    if (getSymbol(el.symbolId)?.countAs === 'board') continue
    el.props.circuitId = l.circuitId
  }
}
