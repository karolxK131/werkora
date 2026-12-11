import { describe, expect, it } from 'vitest'
import { fitImageSize, isImageFile } from './imageImport'

describe('import zdjęć', () => {
  it('rozpoznaje obsługiwane obrazy po nazwie lub typie', () => {
    expect(isImageFile({ name: 'IMG_1234.JPG', type: '' })).toBe(true)
    expect(isImageFile({ name: 'szkic.png', type: 'image/png' })).toBe(true)
    expect(isImageFile({ name: 'plik', type: 'image/webp' })).toBe(true)
    expect(isImageFile({ name: 'rzut.pdf', type: 'application/pdf' })).toBe(false)
    expect(isImageFile({ name: 'zdjecie.heic', type: 'image/heic' })).toBe(false)
  })

  it('zmniejsza duże zdjęcia z zachowaniem proporcji', () => {
    expect(fitImageSize(4000, 3000)).toEqual({ width: 4000, height: 3000, scaled: false })
    expect(fitImageSize(12000, 9000)).toEqual({ width: 6000, height: 4500, scaled: true })
    expect(fitImageSize(3000, 9000, 6000)).toEqual({ width: 2000, height: 6000, scaled: true })
  })
})
