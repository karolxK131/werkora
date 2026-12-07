import { apply, compose, invert, rotate, scale, translate, type Matrix, type Point } from './matrix'

export type ViewRotation = 0 | 90 | 180 | 270

export interface ViewState {
  /** 1 = 1 pt strony na 1 px CSS */
  zoom: number
  rotation: ViewRotation
  /** przesunięcie (px CSS) lewego górnego rogu obróconej strony względem obszaru roboczego */
  panX: number
  panY: number
}

export interface Size {
  width: number
  height: number
}

export const MIN_ZOOM = 0.05
export const MAX_ZOOM = 64

export function clampZoom(z: number): number {
  return Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, z))
}

/** Rozmiar strony po obrocie widoku (w pt). */
export function rotatedSize(page: Size, rotation: ViewRotation): Size {
  return rotation === 90 || rotation === 270 ? { width: page.height, height: page.width } : page
}

/** Obrót strony o wielokrotność 90° z zachowaniem lewego górnego rogu w (0,0). */
export function rotationMatrix(page: Size, rotation: ViewRotation): Matrix {
  switch (rotation) {
    case 0:
      return [1, 0, 0, 1, 0, 0]
    case 90:
      return compose(translate(page.height, 0), rotate(90))
    case 180:
      return compose(translate(page.width, page.height), rotate(180))
    case 270:
      return compose(translate(0, page.width), rotate(270))
  }
}

/** Macierz przestrzeń strony (pt) -> przestrzeń widoku (px CSS). */
export function viewMatrix(view: ViewState, page: Size): Matrix {
  return compose(translate(view.panX, view.panY), scale(view.zoom), rotationMatrix(page, view.rotation))
}

export function pageToView(view: ViewState, page: Size, p: Point): Point {
  return apply(viewMatrix(view, page), p)
}

export function viewToPage(view: ViewState, page: Size, p: Point): Point {
  return apply(invert(viewMatrix(view, page)), p)
}

/** Widok dopasowany do okna (cała strona widoczna, wyśrodkowana). */
export function fitView(page: Size, viewport: Size, rotation: ViewRotation, mode: 'page' | 'width' = 'page', margin = 16): ViewState {
  const r = rotatedSize(page, rotation)
  const availW = Math.max(1, viewport.width - 2 * margin)
  const availH = Math.max(1, viewport.height - 2 * margin)
  const zoom = clampZoom(mode === 'width' ? availW / r.width : Math.min(availW / r.width, availH / r.height))
  const panX = (viewport.width - r.width * zoom) / 2
  const panY = mode === 'width' ? margin : (viewport.height - r.height * zoom) / 2
  return { zoom, rotation, panX, panY }
}

/** Zmiana zoomu z zachowaniem punktu pod kursorem (anchor w px widoku). */
export function zoomAt(view: ViewState, page: Size, newZoom: number, anchor: Point): ViewState {
  const z = clampZoom(newZoom)
  const pagePt = viewToPage(view, page, anchor)
  const next: ViewState = { ...view, zoom: z }
  const moved = pageToView(next, page, pagePt)
  return { ...next, panX: view.panX + anchor.x - moved.x, panY: view.panY + anchor.y - moved.y }
}

/** Obrót widoku o +90° wokół środka obszaru roboczego. */
export function rotateViewBy(view: ViewState, page: Size, viewport: Size, delta: 90 | -90): ViewState {
  const center = { x: viewport.width / 2, y: viewport.height / 2 }
  const pagePt = viewToPage(view, page, center)
  const rotation = (((view.rotation + delta) % 360) + 360) % 360 as ViewRotation
  const next: ViewState = { ...view, rotation }
  const moved = pageToView(next, page, pagePt)
  return { ...next, panX: view.panX + center.x - moved.x, panY: view.panY + center.y - moved.y }
}

/** Prostokąt strony (pt) widoczny w obszarze roboczym, przycięty do strony. */
export function visiblePageRect(view: ViewState, page: Size, viewport: Size): { x: number; y: number; width: number; height: number } | null {
  const inv = invert(viewMatrix(view, page))
  const corners = [
    { x: 0, y: 0 },
    { x: viewport.width, y: 0 },
    { x: 0, y: viewport.height },
    { x: viewport.width, y: viewport.height },
  ].map((p) => apply(inv, p))
  const x0 = Math.max(0, Math.min(...corners.map((c) => c.x)))
  const y0 = Math.max(0, Math.min(...corners.map((c) => c.y)))
  const x1 = Math.min(page.width, Math.max(...corners.map((c) => c.x)))
  const y1 = Math.min(page.height, Math.max(...corners.map((c) => c.y)))
  if (x1 <= x0 || y1 <= y0) return null
  return { x: x0, y: y0, width: x1 - x0, height: y1 - y0 }
}
