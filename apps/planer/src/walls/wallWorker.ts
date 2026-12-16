/// <reference lib="webworker" />
import { detectWallSegments, rgbaToGray } from './rasterWalls'

/** Wykrywanie ścian z obrazu strony poza wątkiem interfejsu. */
self.onmessage = (e: MessageEvent<{ rgba: ArrayBuffer; w: number; h: number; minLen: number; maxThickness?: number }>) => {
  const { rgba, w, h, minLen, maxThickness } = e.data
  const gray = rgbaToGray(new Uint8ClampedArray(rgba), w, h)
  const r = detectWallSegments(gray, w, h, { minLen, maxThickness })
  ;(self as unknown as Worker).postMessage(r)
}
