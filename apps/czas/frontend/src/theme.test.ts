import { DEFAULT_THEME, mergeMantineTheme } from '@mantine/core'
import { describe, expect, it } from 'vitest'
import { PALETTE, TEXT_SHADE, TONE, theme } from './theme'

// Kontrast WCAG 2.1 liczony z wartości motywu – zmiana palety, która go psuje, zatrzyma testy.
const full = mergeMantineTheme(DEFAULT_THEME, theme)
const rgb = (hex: string) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16))
const lum = (hex: string) => {
  const [r, g, b] = rgb(hex).map((v) => {
    const c = v / 255
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
  })
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}
const ratio = (a: string, b: string) => {
  const [hi, lo] = [lum(a), lum(b)].sort((x, y) => y - x)
  return (hi + 0.05) / (lo + 0.05)
}
/** Kolor nałożony z przezroczystością na tło (tak jak tło odznaki „light” w Mantine: 10%). */
const over = (hex: string, alpha: number, bg: string) => {
  const [a, b] = [rgb(hex), rgb(bg)]
  return '#' + a.map((v, i) => Math.round(v * alpha + b[i] * (1 - alpha)).toString(16).padStart(2, '0')).join('')
}
const c = (name: string, shade: number) => full.colors[name][shade].toUpperCase()

describe('paleta grafit-bursztyn', () => {
  it('ma wartości podane przez Karola', () => {
    expect(c('amber', 6)).toBe('#D97706')
    expect(c('graphite', 7)).toBe('#374151')
    expect(c('graphite', 0)).toBe('#FAFAF9')
    expect(full.primaryColor).toBe('amber')
  })

  it('przycisk w kolorze akcentu ma czytelny (ciemny) tekst', () => {
    expect(ratio(PALETTE.ink, c('amber', 6))).toBeGreaterThanOrEqual(4.5)
    expect(ratio('#FFFFFF', c('amber', 6))).toBeLessThan(4.5) // dlatego nie biały
    expect(lum(c('amber', 6))).toBeGreaterThan(full.luminanceThreshold) // autoContrast wybiera ciemny
  })

  it('tekst, linki, nagłówki i przygaszony tekst na tle', () => {
    for (const bg of [PALETTE.background, '#FFFFFF']) {
      expect(ratio(PALETTE.ink, bg)).toBeGreaterThanOrEqual(4.5)
      expect(ratio(PALETTE.heading, bg)).toBeGreaterThanOrEqual(4.5)
      expect(ratio(PALETTE.dimmed, bg)).toBeGreaterThanOrEqual(4.5)
      expect(ratio(c('amber', 7), bg)).toBeGreaterThanOrEqual(4.5) // linki
    }
  })

  it('grafitowy pasek górny', () => {
    expect(ratio('#FFFFFF', c('graphite', 7))).toBeGreaterThanOrEqual(4.5)
    expect(ratio(c('amber', 5), c('graphite', 7))).toBeGreaterThanOrEqual(3) // logo – grafika
  })

  it.each(Object.entries(TONE))('statusy (%s): tekst i odznaki „light” ≥ 4,5:1', (_, name) => {
    const text = c(name, TEXT_SHADE[name])
    expect(ratio(text, '#FFFFFF')).toBeGreaterThanOrEqual(4.5)
    expect(ratio(text, PALETTE.background)).toBeGreaterThanOrEqual(4.5)
    expect(ratio(text, over(c(name, 6), 0.1, '#FFFFFF'))).toBeGreaterThanOrEqual(4.5)
  })

  it('ostrzeżenie odróżnia się od akcentu', () => {
    expect(c(TONE.warning, 6)).not.toBe(c(TONE.accent, 6))
  })
})

describe('Werkora: niebieski akcent Czasu pracy', () => {
  it('przyciski (biały tekst) w obu motywach i tekst akcentu', () => {
    expect(c('werkora', 7)).toBe('#1D4ED8')
    expect(ratio('#FFFFFF', c('werkora', 7))).toBeGreaterThanOrEqual(4.5) // jasny motyw
    expect(ratio('#FFFFFF', c('werkora', 6))).toBeGreaterThanOrEqual(4.5) // ciemny motyw
    expect(lum(c('werkora', 7))).toBeLessThan(full.luminanceThreshold) // autoContrast wybiera biały
    expect(lum(c('werkora', 6))).toBeLessThan(full.luminanceThreshold)
    for (const bg of [PALETTE.background, '#FFFFFF']) expect(ratio(c('werkora', 7), bg)).toBeGreaterThanOrEqual(4.5)
  })

  it('ikona na grafitowym pasku', () => {
    expect(ratio(c('werkora', 4), c('graphite', 7))).toBeGreaterThanOrEqual(3)
  })
})
