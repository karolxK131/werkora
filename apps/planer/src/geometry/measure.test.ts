import { describe, expect, it } from 'vitest'
import { isSelfIntersecting, calibrationFromPoints, calibrationFromScale, equivalentScale, polygonArea, polylineLength, realAreaM2, realLengthMm, scaleOf } from './measure'
import { formatLength } from '../ui/units'

describe('pomiary i kalibracja', () => {
  it('długość polilinii i pole wielokąta', () => {
    expect(polylineLength([{ x: 0, y: 0 }, { x: 3, y: 4 }, { x: 3, y: 10 }])).toBe(11)
    expect(polygonArea([{ x: 0, y: 0 }, { x: 10, y: 0 }, { x: 10, y: 5 }, { x: 0, y: 5 }])).toBe(50)
  })

  it('kalibracja dwupunktowa: odcinek 5 m narysowany w 1:50 (100 mm na papierze)', () => {
    const paper = (100 * 72) / 25.4
    const cal = calibrationFromPoints({ x: 10, y: 10 }, { x: 10 + paper, y: 10 }, 5000)
    const sc = scaleOf(cal)
    expect(sc.accuracy).toBe('calibrated')
    expect(realLengthMm(paper * 2, sc)).toBeCloseTo(10000, 6)
    expect(equivalentScale(cal.mmPerPt)).toBeCloseTo(50, 9)
    expect(realAreaM2(paper * paper, sc)).toBeCloseTo(25, 6)
  })

  it('skala deklarowana daje wynik oznaczony jako szacunkowy', () => {
    const sc = scaleOf(calibrationFromScale(100))
    expect(sc.accuracy).toBe('declared')
    expect(formatLength(72, sc)).toBe('≈ 2,54 m')
  })

  it('brak skali – długość w punktach', () => {
    expect(formatLength(100, scaleOf(undefined))).toContain('brak skali')
  })

  it('odrzuca błędne dane kalibracji', () => {
    expect(() => calibrationFromPoints({ x: 1, y: 1 }, { x: 1, y: 1 }, 100)).toThrow()
    expect(() => calibrationFromPoints({ x: 0, y: 0 }, { x: 1, y: 1 }, 0)).toThrow()
  })
})

describe('walidacja skali i obrysów', () => {
  it('odrzuca absurdalną skalę (kalibracja i skala z opisu)', () => {
    expect(() => calibrationFromPoints({ x: 0, y: 0 }, { x: 100, y: 0 }, 1e12)).toThrow(/skal/i)
    expect(() => calibrationFromPoints({ x: 0, y: 0 }, { x: 100, y: 0 }, 1e-4)).toThrow(/skal/i)
    expect(() => calibrationFromScale(0)).toThrow()
    expect(() => calibrationFromScale(-5)).toThrow()
    expect(() => calibrationFromScale(1e12)).toThrow()
    expect(calibrationFromScale(50).scaleDenominator).toBe(50)
  })

  it('wykrywa obrys samoprzecinający się („kokardka”)', () => {
    const bow = [{ x: 0, y: 0 }, { x: 10, y: 10 }, { x: 10, y: 0 }, { x: 0, y: 10 }]
    expect(isSelfIntersecting(bow)).toBe(true)
    expect(isSelfIntersecting([{ x: 0, y: 0 }, { x: 10, y: 0 }, { x: 10, y: 10 }, { x: 0, y: 10 }])).toBe(false)
    expect(isSelfIntersecting([{ x: 0, y: 0 }, { x: 10, y: 0 }, { x: 5, y: 8 }])).toBe(false)
  })
})
