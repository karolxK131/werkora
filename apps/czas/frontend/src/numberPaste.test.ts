import { describe, expect, it } from 'vitest'
import { normalizeNumberText } from './numberPaste'

describe('normalizeNumberText', () => {
  it('kropka dziesiętna to przecinek, nie mnożnik x10', () => {
    expect(normalizeNumberText('30.5')).toBe('30,5')
    expect(normalizeNumberText('7.5')).toBe('7,5')
  })
  it('zapis z separatorem tysięcy', () => {
    expect(normalizeNumberText('1.234,56')).toBe('1234,56')
    expect(normalizeNumberText('1 234,56')).toBe('1234,56')
    expect(normalizeNumberText('1,234.56')).toBe('1234,56')
  })
  it('godziny i minuty', () => {
    expect(normalizeNumberText('7:30')).toBe('7,5')
    expect(normalizeNumberText('8:00')).toBe('8')
  })
  it('zwykłe liczby i nie-liczby', () => {
    expect(normalizeNumberText('30,5')).toBe('30,5')
    expect(normalizeNumberText('40')).toBe('40')
    expect(normalizeNumberText('abc')).toBeNull()
  })
})
