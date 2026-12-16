import type { Segment } from '../geometry/walls'
import type { PdfDocumentHandle } from '../pdf/types'
import { detectWallSegments, rgbaToGray, type RasterWallResult } from './rasterWalls'

/** największy bok obrazu analizowanej strony w px (pamięć na tablecie) */
export const RASTER_MAX_PX = 4096
/** rozdzielczość analizy: px na pt (2,5 ≈ 180 dpi – kreska 0,5 mm ma ok. 3,5 px) */
export const RASTER_SCALE = 2.5

function runInWorker(rgba: Uint8ClampedArray, w: number, h: number, minLen: number, maxThickness?: number): Promise<RasterWallResult> {
  if (typeof Worker === 'undefined') return Promise.resolve(detectWallSegments(rgbaToGray(rgba, w, h), w, h, { minLen, maxThickness }))
  return new Promise((resolve, reject) => {
    const worker = new Worker(new URL('./wallWorker.ts', import.meta.url), { type: 'module' })
    worker.onmessage = (e: MessageEvent<RasterWallResult>) => {
      worker.terminate()
      resolve(e.data)
    }
    worker.onerror = (e) => {
      worker.terminate()
      reject(new Error(e.message))
    }
    worker.postMessage({ rgba: rgba.buffer, w, h, minLen, maxThickness }, [rgba.buffer])
  })
}

/** kreska tej grubości (pt) na rysunku wektorowym jest zawsze kandydatem na ścianę (0,4 mm) */
export const WALL_STROKE_PT = 1.15

/**
 * Renderuje stronę (PDF, skan, zdjęcie) i wykrywa na obrazie lica ścian; wynik w przestrzeni strony (pt).
 * `vector`: strona ma rysunek wektorowy – rozdzielczość w pt jest znana, więc próg grubości ograniczony fizycznie.
 */
export async function detectRasterWalls(pdf: PdfDocumentHandle, pageIndex: number, size: { width: number; height: number }, vector = false): Promise<Segment[]> {
  const s = Math.min(RASTER_SCALE, RASTER_MAX_PX / Math.max(size.width, size.height))
  const canvas = document.createElement('canvas')
  await pdf.render(pageIndex, canvas, s).promise
  const ctx = canvas.getContext('2d', { willReadFrequently: true })
  if (!ctx) return []
  const { width: w, height: h } = canvas
  const img = ctx.getImageData(0, 0, w, h)
  canvas.width = canvas.height = 0
  const r = await runInWorker(img.data, w, h, Math.max(12, 8 * s), vector ? Math.ceil(WALL_STROKE_PT * s) : undefined)
  return r.segments.map((q) => ({ a: { x: q.a.x / s, y: q.a.y / s }, b: { x: q.b.x / s, y: q.b.y / s } }))
}
