import { apply, compose, rotate as rotM, translate, type Point } from './matrix'
import { MM_TO_PT, getSymbol } from '../symbols/library'
import type { SymbolElement } from '../model/types'

/** Macierz lokalne mm symbolu -> przestrzeń strony. */
export function symbolMatrix(el: Pick<SymbolElement, 'x' | 'y' | 'rotation' | 'scale'>) {
  const s = el.scale * MM_TO_PT
  return compose(translate(el.x, el.y), rotM(el.rotation), [s, 0, 0, s, 0, 0])
}

/** Środek obrysu symbolu w przestrzeni strony (dla symboli ściennych leży po stronie pomieszczenia). */
export function symbolBodyCenter(el: SymbolElement): Point {
  const def = getSymbol(el.symbolId)
  const [x0, y0, x1, y1] = def?.bounds ?? [0, 0, 0, 0]
  return apply(symbolMatrix(el), { x: (x0 + x1) / 2, y: (y0 + y1) / 2 })
}
