import { realAreaM2, realLengthMm, scaleOf, type PageScale } from '../geometry/measure'
import type { Project } from '../model/types'

export function pageScale(project: Project, pageKey: string): PageScale {
  return scaleOf(project.pages[pageKey]?.calibration)
}

const nf = (n: number, d: number) => n.toLocaleString('pl-PL', { minimumFractionDigits: d, maximumFractionDigits: d })

/** Długość do wyświetlenia: dokładna (skalibrowana), szacunkowa (≈, skala deklarowana) lub w pt (brak skali). */
export function formatLength(lenPt: number, scale: PageScale): string {
  const mm = realLengthMm(lenPt, scale)
  if (mm === null) return `${nf(lenPt, 1)} pt (brak skali)`
  return `${scale.accuracy === 'declared' ? '≈ ' : ''}${nf(mm / 1000, 2)} m`
}

export function formatArea(areaPt2: number, scale: PageScale): string {
  const m2 = realAreaM2(areaPt2, scale)
  if (m2 === null) return `${nf(areaPt2, 0)} pt² (brak skali)`
  return `${scale.accuracy === 'declared' ? '≈ ' : ''}${nf(m2, 2)} m²`
}

export const ACCURACY_LABEL = {
  calibrated: 'dokładny (kalibracja)',
  declared: 'szacunkowy (skala z opisu)',
  none: 'brak skali',
} as const
