import { type CSSVariablesResolver, type MantineColorsTuple, createTheme } from '@mantine/core'

/**
 * Paleta „Grafit z bursztynem”.
 *
 * Jeden kolor akcentu (bursztyn) na przyciski, linki i zaznaczenia. Czerwień, zieleń, żółć i pomarańcz
 * tylko dla statusów (błąd, zapisano, uwaga). Kontrast tekstu ≥ 4,5:1 (WCAG AA):
 *  - #D97706 z białym tekstem ma tylko 3,2:1, dlatego wypełnione przyciski w trybie jasnym używają
 *    odcienia 7 (#B45309, 5,0:1 z białym, 4,8:1 jako tekst na tle #FAFAF9); #D97706 zostaje akcentem
 *    graficznym (ikony, pasek aktywnej pozycji menu, obwódka fokusu);
 *  - w trybie ciemnym przyciski mają odcień 5 (#F59E0B) z ciemnym tekstem (8,1:1).
 */
export const amber: MantineColorsTuple = [
  '#FFFBEB',
  '#FEF3C7',
  '#FDE68A',
  '#FCD34D',
  '#FBBF24',
  '#F59E0B',
  '#D97706',
  '#B45309',
  '#92400E',
  '#78350F',
]

/** Szarości chłodne (tekst #1F2937, nagłówki #374151). */
const gray: MantineColorsTuple = [
  '#F9FAFB',
  '#F3F4F6',
  '#E5E7EB',
  '#D1D5DB',
  '#9CA3AF',
  '#6B7280',
  '#4B5563',
  '#374151',
  '#1F2937',
  '#111827',
]

/** Grafit dla trybu ciemnego (0 = tekst, 2 = tekst przygaszony 6,5:1 na tle 7). */
const dark: MantineColorsTuple = [
  '#E5E7EB',
  '#D1D5DB',
  '#A1A1AA',
  '#71717A',
  '#52525B',
  '#3F3F46',
  '#2F2F35',
  '#232328',
  '#1B1B1F',
  '#121214',
]

export const COLORS = {
  accent: '#D97706',
  bg: '#FAFAF9',
  text: '#1F2937',
  heading: '#374151',
  dimmed: '#6B7280', // 4,6:1 na #FAFAF9
}

export const theme = createTheme({
  primaryColor: 'amber',
  primaryShade: { light: 7, dark: 5 },
  autoContrast: true,
  colors: { amber, gray, dark },
  black: COLORS.text,
  defaultRadius: 'md',
  fontFamily: '"Inter Variable", Inter, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif',
  headings: {
    fontFamily: '"Inter Variable", Inter, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif',
    fontWeight: '650',
  },
  focusRing: 'auto',
  components: {
    // Odznaki bez koloru są neutralne – kolor mają tylko statusy i oznaczenia (DEMO, brak ceny)
    Badge: { defaultProps: { color: 'gray', variant: 'light' } },
    Table: { defaultProps: { highlightOnHover: true, verticalSpacing: 6, fz: 'sm' } },
    Card: { defaultProps: { radius: 'md' } },
    Tooltip: { defaultProps: { openDelay: 300 } },
  },
})

export const cssVariablesResolver: CSSVariablesResolver = () => ({
  variables: {},
  light: {
    '--mantine-color-dimmed': COLORS.dimmed,
    '--app-bg': COLORS.bg,
    '--app-heading': COLORS.heading,
    '--app-border': '#E7E5E4',
    '--app-row-hover': 'rgba(217, 119, 6, 0.06)',
    '--app-nav-bg': '#1F2937',
  },
  dark: {
    '--mantine-color-dimmed': 'var(--mantine-color-dark-2)',
    '--app-bg': 'var(--mantine-color-dark-8)',
    '--app-heading': 'var(--mantine-color-dark-0)',
    '--app-border': 'var(--mantine-color-dark-5)',
    '--app-row-hover': 'rgba(245, 158, 11, 0.08)',
    '--app-nav-bg': 'var(--mantine-color-dark-9)',
  },
})
