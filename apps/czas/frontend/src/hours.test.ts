import { describe, expect, it } from 'vitest'
import { formatHours, parseClock, parseHours } from './hours'

describe('parseHours', () => {
  it('rozumie przecinek, kropkę i dwukropek', () => {
    expect(parseHours('7,5')).toBe(450)
    expect(parseHours('7.5')).toBe(450)
    expect(parseHours('7:30')).toBe(450)
    expect(parseHours('7h30')).toBe(450)
    expect(parseHours('8')).toBe(480)
    expect(parseHours('0:45')).toBe(45)
    expect(parseHours('1,25 h')).toBe(75)
  })
  it('odrzuca nonsens i przekroczenie doby', () => {
    expect(parseHours('')).toBeNull()
    expect(parseHours('730')).toBeNull()
    expect(parseHours('7:75')).toBeNull()
    expect(parseHours('abc')).toBeNull()
    expect(parseHours('0')).toBeNull()
    expect(parseHours('24')).toBe(1440)
    expect(parseHours('24:01')).toBeNull()
  })
  it('formatuje', () => {
    expect(formatHours(450)).toBe('7:30')
    expect(formatHours(480)).toBe('8:00')
  })
})

describe('parseClock', () => {
  it('normalizuje godzinę doby do 24 h', () => {
    expect(parseClock('7:30')).toBe('07:30')
    expect(parseClock('730')).toBe('07:30')
    expect(parseClock('15.45')).toBe('15:45')
    expect(parseClock('8')).toBe('08:00')
    expect(parseClock('24:00')).toBeNull()
    expect(parseClock('12:60')).toBeNull()
    expect(parseClock('abc')).toBeNull()
  })
})
