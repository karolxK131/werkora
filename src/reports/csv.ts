import type { Report } from './summary'
import { CATEGORY_LABELS } from './summary'
import type { CountAs } from '../symbols/types'

const SEP = ';'
const num = (n: number | null | undefined) => (n === null || n === undefined ? '' : String(n).replace('.', ','))
const ACC = { calibrated: 'dokładny', declared: 'szacunkowy', none: 'brak skali' } as const

function cell(v: string | number | null | undefined): string {
  const s = typeof v === 'number' ? num(v) : (v ?? '')
  return /[;"\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s
}

/** CSV zgodny z polskim Excelem: UTF-8 z BOM, separator „;”, przecinek dziesiętny. */
export function reportToCsv(r: Report, projectName: string): string {
  const rows: (string | number | null | undefined)[][] = []
  rows.push(['Zestawienie', projectName], ['Zakres', r.scopeLabel], ['Liczba punktów', r.totalPoints], [])
  rows.push(['ZESTAWIENIE WG KATEGORII'], ['Kategoria', 'Punkty', 'Moduły/gniazda'])
  for (const c of r.categories) rows.push([c.label, c.points, c.modules])
  rows.push([], ['ZESTAWIENIE WG TYPÓW'], ['Kategoria', 'Typ', 'Liczba', 'Moduły'])
  for (const t of r.types) rows.push([CATEGORY_LABELS[t.category], t.name, t.count, t.modules])
  const cats = Object.keys(CATEGORY_LABELS) as CountAs[]
  rows.push([], ['ZESTAWIENIE WG POMIESZCZEŃ'], ['Pomieszczenie', ...cats.map((c) => CATEGORY_LABELS[c]), 'Razem'])
  for (const room of r.rooms) rows.push([room.room, ...cats.map((c) => room.counts[c] ?? 0), room.total])
  rows.push([], ['ZESTAWIENIE OBWODÓW'], ['Obwód', 'Nazwa', 'Punkty', 'Długość tras [m]', 'Dokładność', 'Przewody'])
  for (const c of r.circuits) rows.push([c.label, c.name, c.points, c.routeLengthM, ACC[c.accuracy], c.cables.join(', ')])
  rows.push([], ['TRASY'], ['Obwód', 'Przewód', 'Od', 'Do', 'Długość [m]', 'Zapas [m]', 'Razem [m]', 'Dokładność'])
  for (const t of r.routes) rows.push([t.circuit, t.cable, t.from, t.to, t.lengthM, t.reserveM, t.totalM, ACC[t.accuracy]])
  rows.push([], ['PRZEWODY'], ['Przewód', 'Liczba tras', 'Długość razem [m]', 'Dokładność'])
  for (const c of r.cables) rows.push([c.cable, c.routes, c.totalM, ACC[c.accuracy]])
  if (r.warnings.length) rows.push([], ['UWAGI'], ...r.warnings.map((w) => [w]))
  return '﻿' + rows.map((row) => row.map(cell).join(SEP)).join('\r\n') + '\r\n'
}
