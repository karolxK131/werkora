// @vitest-environment node
import { describe, expect, it } from 'vitest'
import { readFileSync } from 'node:fs'
import { PDFDocument, degrees } from '@cantoo/pdf-lib'
import * as pdfjs from 'pdfjs-dist/legacy/build/pdf.mjs'
import { displaySize, pageToPdfUser } from './pdfSpace'

async function pdfWith(rotate: number, crop: [number, number, number, number]) {
  const doc = await PDFDocument.create()
  const p = doc.addPage([700, 500])
  p.setCropBox(crop[0], crop[1], crop[2] - crop[0], crop[3] - crop[1])
  p.setRotation(degrees(rotate))
  return doc.save()
}

describe('przestrzeń strony -> przestrzeń użytkownika PDF (zgodność z pdf.js)', () => {
  const crop: [number, number, number, number] = [50, 30, 600, 420]
  for (const rotate of [0, 90, 180, 270])
    it(`/Rotate ${rotate} z przesuniętym CropBox`, async () => {
      const bytes = await pdfWith(rotate, crop)
      const task = pdfjs.getDocument({ data: bytes })
      const doc = await task.promise
      const page = await doc.getPage(1)
      const vp = page.getViewport({ scale: 1 })
      const size = displaySize(crop, rotate)
      expect(vp.width).toBeCloseTo(size.width, 6)
      expect(vp.height).toBeCloseTo(size.height, 6)
      for (const [u, v] of [[0, 0], [10, 20], [size.width, size.height], [123.4, 56.7]] as const) {
        const [ex, ey] = vp.convertToPdfPoint(u, v) as [number, number]
        const got = pageToPdfUser(crop, rotate, { x: u, y: v })
        expect(got.x).toBeCloseTo(ex, 6)
        expect(got.y).toBeCloseTo(ey, 6)
      }
      await task.destroy()
    })

  it('fixture rotated.pdf: znacznik w (150,100) użytkownika PDF', async () => {
    const data = new Uint8Array(readFileSync('e2e/fixtures/rotated.pdf'))
    const task = pdfjs.getDocument({ data })
    const doc = await task.promise
    const page = await doc.getPage(1)
    expect(page.rotate).toBe(90)
    const vp = page.getViewport({ scale: 1 })
    const [u, v] = vp.convertToViewportPoint(150, 100) as [number, number]
    const back = pageToPdfUser(page.view as [number, number, number, number], 90, { x: u, y: v })
    expect(back.x).toBeCloseTo(150, 6)
    expect(back.y).toBeCloseTo(100, 6)
    await task.destroy()
  })
})
