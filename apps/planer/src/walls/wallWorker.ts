/// <reference lib="webworker" />
import { detectWallSegments, rgbaToGray, type RasterWallOptions } from './rasterWalls'

/** Wykrywanie ścian z obrazu strony poza wątkiem interfejsu. */
self.onmessage = (e: MessageEvent<{ rgba: ArrayBuffer; w: number; h: number; opt: RasterWallOptions }>) => {
  const { rgba, w, h, opt } = e.data
  const gray = rgbaToGray(new Uint8ClampedArray(rgba), w, h)
  const r = detectWallSegments(gray, w, h, opt)
  ;(self as unknown as Worker).postMessage(r)
}
