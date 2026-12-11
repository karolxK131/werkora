import type { Draft } from 'immer'
import { newId } from '../model/factory'
import type { Id, Project } from '../model/types'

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
