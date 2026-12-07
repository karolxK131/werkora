import { useSyncExternalStore } from 'react'
import type { Point } from '../geometry/matrix'

// Pozycja kursora w przestrzeni strony – poza głównym store, żeby ruch myszy nie przerysowywał całej aplikacji.
let current: Point | null = null
const listeners = new Set<() => void>()

export function setCursor(p: Point | null) {
  current = p
  listeners.forEach((l) => l())
}

export function useCursor(): Point | null {
  return useSyncExternalStore(
    (l) => {
      listeners.add(l)
      return () => listeners.delete(l)
    },
    () => current,
  )
}
