// Sprawdza kontrast WCAG 2.2 par kolorów palety „Grafit z bursztynem” (src/ui/app.css).
// Uruchom: node scripts/check-contrast.mjs  – kod wyjścia 1, gdy któraś para nie spełnia progu.
import { readFileSync } from 'node:fs'

const css = readFileSync(new URL('../src/ui/app.css', import.meta.url), 'utf8')
const v = (name) => {
  const m = css.match(new RegExp(`--${name}:\\s*(#[0-9a-fA-F]{6})`))
  if (!m) throw new Error(`brak zmiennej --${name}`)
  return m[1]
}
const lum = (hex) => {
  const c = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((x) => (x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4))
  return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
}
const ratio = (a, b) => {
  const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p)
  return (x + 0.05) / (y + 0.05)
}
// [opis, tekst/element, tło, próg] – 4.5 tekst, 3 elementy nietekstowe (obramowania, fokus, ikony)
const pairs = [
  ['tekst na tle', v('text'), v('bg'), 4.5],
  ['tekst w polach', v('text'), v('surface'), 4.5],
  ['nagłówki na tle', v('heading'), v('bg'), 4.5],
  ['tekst pomocniczy na tle', v('muted'), v('bg'), 4.5],
  ['tekst pomocniczy przy najechaniu', v('muted'), v('bg-3'), 4.5],
  ['biały na przycisku głównym', '#FFFFFF', v('accent-strong'), 4.5],
  ['biały na przycisku głównym (najechanie)', '#FFFFFF', v('accent-hover'), 4.5],
  ['tekst stanu aktywnego', v('accent-ink'), v('accent-soft'), 4.5],
  ['akcent (fokus, podkreślenie) na tle', v('accent'), v('bg'), 3],
  ['akcent na polu', v('accent'), v('surface'), 3],
  ['ostrzeżenie', v('warn'), v('surface'), 4.5],
  ['błąd', v('danger'), v('surface'), 4.5],
  ['OK', v('ok'), v('surface'), 4.5],
  // Werkora (src/werkora/werkora.css, ModuleSwitcher): zielony akcent Projektowania i kolory modułów
  ['Werkora: biały na przycisku głównym', '#FFFFFF', '#166534', 4.5],
  ['Werkora: biały na przycisku (najechanie)', '#FFFFFF', '#14532D', 4.5],
  ['Werkora: tekst stanu aktywnego', '#14532D', '#DCFCE7', 4.5],
  ['Werkora: akcent na tle', '#16A34A', v('bg'), 3],
  ['Werkora: akcent na polu', '#16A34A', v('surface'), 3],
  ['Werkora: Czas pracy – biały na aktywnym', '#FFFFFF', '#1D4ED8', 4.5],
  ['Werkora: Czas pracy – tekst na polu', '#1D4ED8', v('surface'), 4.5],
  ['Werkora: Wyceny – biały na aktywnym', '#FFFFFF', '#B45309', 4.5],
  ['Werkora: Wyceny – tekst na polu', '#B45309', v('surface'), 4.5],
  ['Werkora: Projektowanie – tekst na polu', '#166534', v('surface'), 4.5],
  ['Werkora: tryb offline', '#14532D', '#DCFCE7', 4.5],
  // przełącznik na ciemnym nagłówku (grafit #374151 w Czasie pracy, ciemny motyw Mantine #242424)
  ...['#374151', '#242424'].flatMap((bg) => [
    [`Werkora: Czas pracy na ciemnym ${bg}`, '#93C5FD', bg, 4.5],
    [`Werkora: Wyceny na ciemnym ${bg}`, '#FCD34D', bg, 4.5],
    [`Werkora: Projektowanie na ciemnym ${bg}`, '#86EFAC', bg, 4.5],
  ]),
]
let bad = 0
for (const [label, fg, bg, min] of pairs) {
  const r = ratio(fg, bg)
  const ok = r >= min
  if (!ok) bad++
  console.log(`${ok ? '✔' : '✘'} ${r.toFixed(2).padStart(5)}:1 (≥ ${min})  ${label}  ${fg} / ${bg}`)
}
process.exit(bad ? 1 : 0)
