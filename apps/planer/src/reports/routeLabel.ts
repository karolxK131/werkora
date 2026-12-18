import { polylineLength, realLengthMm, scaleOf } from '../geometry/measure'
import type { LineElement, Project } from '../model/types'

/** Opis trasy na planie: własny opis albo (gdy „Opisy tras” włączone) „O3 · YDYp 3×2,5 · 4,2 m”. */
export function routeLabel(el: LineElement, project: Project): string {
  if (el.label) return el.label
  if (el.kind !== 'route' || project.settings.routeLabels === false) return ''
  const c = el.circuitId ? project.circuits.find((x) => x.id === el.circuitId) : undefined
  const cable = el.cableType || c?.cableType || ''
  const mm = realLengthMm(polylineLength(el.points), scaleOf(project.pages[el.page]?.calibration))
  const len = mm === null ? '' : `${(mm / 1000).toLocaleString('pl-PL', { maximumFractionDigits: 1 })} m`
  return [c?.label, cable, len].filter(Boolean).join(' · ')
}
