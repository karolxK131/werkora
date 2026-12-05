import { describe, expect, it } from 'vitest'
import { DEFAULT_CONFIG, languageOptions, marketOptions, withCurrent } from './appConfig'

describe('appConfig (E1-07)', () => {
  it('domyślnie tylko rynek PL i PLN', () => {
    expect(DEFAULT_CONFIG.enabled_markets).toEqual(['PL'])
    expect(DEFAULT_CONFIG.currencies).toEqual(['PLN'])
  })

  it('bieżąca wartość rekordu z wyłączonego rynku pozostaje widoczna', () => {
    expect(withCurrent(['PLN'], 'EUR')).toEqual(['PLN', 'EUR'])
    expect(withCurrent(['PLN'], 'PLN')).toEqual(['PLN'])
    expect(withCurrent(['PLN'], null)).toEqual(['PLN'])
  })

  it('opcje rynków i języków mają polskie etykiety', () => {
    expect(marketOptions(DEFAULT_CONFIG)).toEqual([{ value: 'PL', label: 'Polska PLN' }])
    expect(marketOptions(DEFAULT_CONFIG, 'DE').map((o) => o.value)).toEqual(['PL', 'DE'])
    expect(languageOptions(DEFAULT_CONFIG)).toEqual([{ value: 'pl', label: 'Polski' }])
  })
})
