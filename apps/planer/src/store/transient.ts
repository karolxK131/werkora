import { create } from 'zustand'
import type { Point } from '../geometry/matrix'
import type { Rect } from '../geometry/hit'
import type { Project } from '../model/types'
import { DEFAULT_SNAP, type SnapSettings } from '../geometry/snap'

/** Stan przejściowy interakcji – nie trafia do historii ani do pliku. */
export interface TransientState {
  /** podgląd projektu w trakcie przeciągania (przesuwanie/obrót/skala) */
  preview: Project | null
  /** ramka zaznaczania w przestrzeni strony; crossing = zaznaczanie przecinające (od prawej do lewej) */
  marquee: (Rect & { crossing: boolean }) | null
  /** podgląd wstawianego symbolu */
  ghost: { symbolId: string; x: number; y: number; rotation: number } | null
  /** rysowana linia / pomiar */
  draft: { points: Point[]; cursor: Point | null } | null
  /** punkt przyciągnięcia do podświetlenia */
  snapPoint: Point | null
  /** lico ściany, do którego przyklejono symbol (podświetlenie) */
  snapWall: { a: Point; b: Point } | null
  /** odcinek kalibracji czekający na podanie długości */
  calibration: { p1: Point; p2: Point } | null
  placeRotation: number
  snap: SnapSettings
  /** obwód podświetlony (najechanie w panelu Obwody) */
  hoverCircuit: string | null
  /** wyróżnienie aktywnego obwodu – pozostałe elementy przygaszone */
  circuitFocus: boolean
  set(p: Partial<Omit<TransientState, 'set'>>): void
}

export const useTransient = create<TransientState>()((set) => ({
  preview: null,
  marquee: null,
  ghost: null,
  draft: null,
  snapPoint: null,
  snapWall: null,
  calibration: null,
  placeRotation: 0,
  snap: DEFAULT_SNAP,
  hoverCircuit: null,
  circuitFocus: true,
  set: (p) => set(p),
}))

export const transient = () => useTransient.getState()
