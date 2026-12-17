/**
 * Motyw „grafit z bursztynem” – jedyne miejsce, w którym są wartości kolorów.
 * Komponenty używają nazw palet (np. TONE.warning) albo zmiennych CSS (--app-*), nigdy kodów hex.
 *
 * Kontrast (WCAG 2.1 AA, tekst ≥ 4,5:1, grafika i duży tekst ≥ 3:1) – sprawdza theme.test.ts:
 * - przycisk bursztynowy #D97706 ma ciemny tekst #1C1917 (5,5:1); biały miałby tylko 3,2:1,
 * - tekst i linki w kolorze akcentu używają ciemniejszego odcienia amber-7 #B45309 (4,8:1 na tle),
 * - tekst „przygaszony” (dimmed) to #6B7280 (4,6:1); domyślny szary Mantine #868E96 miał 3,2:1,
 * - nagłówek aplikacji jest grafitowy #374151, logo na nim w amber-5 (4,8:1).
 */
import { onNumberBeforeInput, onNumberPaste } from './numberPaste'
import { createTheme, type CSSVariablesResolver, type MantineColorsTuple } from '@mantine/core'
import { WERKORA } from './werkora/mode'

/** Wartości bazowe palety (podane przez Karola). */
export const PALETTE = {
  accent: '#D97706',
  heading: '#374151',
  background: '#FAFAF9',
  ink: '#1C1917',
  dimmed: '#6B7280',
} as const

/** Bursztyn: odcień 6 = akcent #D97706. */
const amber: MantineColorsTuple = [
  '#FFFBEB', '#FEF3C7', '#FDE68A', '#FCD34D', '#FBBF24', '#F59E0B', '#D97706', '#B45309', '#92400E', '#78350F',
]
/** Grafit: odcień 0 = tło #FAFAF9, odcień 7 = nagłówki #374151. */
const graphite: MantineColorsTuple = [
  '#FAFAF9', '#F3F4F6', '#E5E7EB', '#D1D5DB', '#9CA3AF', '#6B7280', '#4B5563', '#374151', '#1F2937', '#111827',
]
/**
 * Werkora: niebieski akcent modułu Czas pracy (odcień 7 = #1D4ED8, biały tekst 6,7:1; w ciemnym motywie
 * odcień 6 #2563EB, 5,2:1). Używany tylko w buildzie VITE_WERKORA=1 – samodzielny Czas pracy zostaje bursztynowy.
 */
const werkora: MantineColorsTuple = [
  '#EFF6FF', '#DBEAFE', '#BFDBFE', '#93C5FD', '#60A5FA', '#3B82F6', '#2563EB', '#1D4ED8', '#1E40AF', '#1E3A8A',
]
/** Tryb nocny: ten sam grafit co w Wycenach (wspólny wygląd modułów Werkora). */
const dark: MantineColorsTuple = [
  '#E5E7EB', '#D1D5DB', '#A1A1AA', '#71717A', '#52525B', '#3F3F46', '#2F2F35', '#232328', '#1B1B1F', '#121214',
]
/**
 * Pomarańcz ostrzeżeń: wyraźnie czerwieńszy od akcentu (#EA580C zamiast #FD7E14 z Mantine),
 * żeby „uwaga” nie myliła się z przyciskiem głównym.
 */
const orange: MantineColorsTuple = [
  '#FFF7ED', '#FFEDD5', '#FED7AA', '#FDBA74', '#FB923C', '#F97316', '#EA580C', '#C2410C', '#9A3412', '#7C2D12',
]

/**
 * Znaczenie kolorów w całej aplikacji. Statusy (karty, urlopy, zadania, dokumenty) biorą barwę stąd,
 * więc zmiana palety to zmiana w jednym pliku.
 */
export const TONE = {
  accent: WERKORA ? 'werkora' : 'amber',
  success: 'teal',
  info: 'blue',
  warning: 'orange',
  danger: 'red',
  neutral: 'gray',
  review: 'violet',
  locked: 'graphite',
} as const

/** Palety, dla których w trybie jasnym tekst (light badge, c="…", linki) dostaje ciemniejszy odcień. */
export const TEXT_SHADE: Record<string, number> = {
  amber: 8, werkora: 8, graphite: 7, orange: 8, red: 9, teal: 9, blue: 9, violet: 8, gray: 7, green: 9, yellow: 9, cyan: 9, grape: 8,
}

export const theme = createTheme({
  primaryColor: WERKORA ? 'werkora' : 'amber',
  primaryShade: WERKORA ? { light: 7, dark: 6 } : { light: 6, dark: 5 },
  colors: WERKORA ? { amber, graphite, orange, werkora, dark } : { amber, graphite, orange, werkora },
  black: PALETTE.ink,
  // Jasne wypełnienia (bursztyn, morski, pomarańcz) dostają ciemny tekst – patrz kontrast wyżej.
  autoContrast: true,
  luminanceThreshold: 0.25,
  defaultRadius: 'md',
  fontFamily: 'Inter, system-ui, -apple-system, Segoe UI, Roboto, sans-serif',
  headings: { fontWeight: '700' },
  focusRing: 'auto',
  components: {
    // Odznaki statusów domyślnie „light”: czytelny ciemny tekst na jasnym tle zamiast białego na kolorze.
    Badge: { defaultProps: { variant: 'light' } },
    // Liczby po polsku: przecinek dziesiętny, kropka z klawiatury telefonu też działa jako przecinek,
    // wklejone „30.5” / „7:30” zamieniane na „30,5” / „7,5” (test Werkory 15.12: stawka x10, godziny 75 h)
    NumberInput: { defaultProps: { decimalSeparator: ',', allowedDecimalSeparators: ['.', ','], onPaste: onNumberPaste, onBeforeInput: onNumberBeforeInput } },
  },
})

/** Paleta akcentu: bursztyn w samodzielnym Czasie pracy, niebieski modułu w Werkorze. */
const A = WERKORA ? 'werkora' : 'amber'

export const cssVariablesResolver: CSSVariablesResolver = (t) => {
  const light: Record<string, string> = {
    '--app-bg': PALETTE.background,
    '--app-heading': PALETTE.heading,
    '--app-header-bg': 'var(--mantine-color-graphite-7)',
    '--app-header-fg': 'var(--mantine-color-white)',
    '--app-header-accent': `var(--mantine-color-${A}-${WERKORA ? 4 : 5})`,
    '--app-accent-text': `var(--mantine-color-${A}-7)`,
    '--app-today-bg': `var(--mantine-color-${A}-0)`,
    '--app-today-border': `var(--mantine-color-${A}-6)`,
    '--app-weekend-bg': 'var(--mantine-color-graphite-0)',
    '--app-column-bg': 'var(--mantine-color-graphite-1)',
    '--app-drop-bg': `var(--mantine-color-${A}-1)`,
    '--mantine-color-dimmed': PALETTE.dimmed,
    '--mantine-color-anchor': `var(--mantine-color-${A}-7)`,
    '--mantine-color-placeholder': 'var(--mantine-color-graphite-5)',
  }
  for (const [name, shade] of Object.entries(TEXT_SHADE)) {
    if (!t.colors[name]) continue
    light[`--mantine-color-${name}-light-color`] = `var(--mantine-color-${name}-${shade})`
    light[`--mantine-color-${name}-text`] = `var(--mantine-color-${name}-${shade})`
  }
  return {
    variables: {},
    light,
    dark: {
      '--app-bg': 'var(--mantine-color-dark-8)',
      '--app-heading': 'var(--mantine-color-dark-0)',
      '--app-header-bg': 'var(--mantine-color-dark-7)',
      '--app-header-fg': 'var(--mantine-color-dark-0)',
      '--app-header-accent': `var(--mantine-color-${A}-4)`,
      '--app-accent-text': `var(--mantine-color-${A}-4)`,
      '--app-today-bg': WERKORA ? 'rgba(37, 99, 235, 0.18)' : 'rgba(217, 119, 6, 0.18)',
      '--app-today-border': `var(--mantine-color-${A}-5)`,
      '--app-weekend-bg': 'var(--mantine-color-dark-7)',
      '--app-column-bg': 'var(--mantine-color-dark-7)',
      '--app-drop-bg': WERKORA ? 'rgba(37, 99, 235, 0.22)' : 'rgba(217, 119, 6, 0.22)',
    },
  }
}
