import { describe, expect, it } from 'vitest'
import { flipAnchor, textUpsideDown } from './upright'

describe('napisy w obróconych symbolach', () => {
  it('odwraca tylko symbole obrócone „do góry nogami”', () => {
    expect([0, 90, 135, 180, 225, 270, 315, -180].map(textUpsideDown)).toEqual([false, false, true, true, true, false, false, true])
  })
  it('zamienia wyrównanie początek/koniec', () => {
    expect([flipAnchor('start'), flipAnchor('end'), flipAnchor(undefined)]).toEqual(['end', 'start', 'middle'])
  })
})
