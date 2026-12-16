// Werkora – wspólny przełącznik modułów (Czas pracy · Wyceny · Projektowanie).
// ŹRÓDŁO: packages/werkora-ui/ModuleSwitcher.tsx. Kopie w aplikacjach (src/werkora/ModuleSwitcher.tsx) tworzy
// `node scripts/sync-werkora-ui.mjs`; CI sprawdza, że są identyczne (`--check`). Bez zależności poza Reactem,
// żeby działał w każdej aplikacji (Mantine w Wycenach i Czasie pracy, własne style w Projektowaniu).

export type WerkoraModule = {
  code: 'TIME' | 'ESTIMATE' | 'PROJECTS'
  name: string
  path: string
  color: string
  role?: string
}

/** Kolory akcentu modułów: każdy o innej jasności (rozróżnialne także przy daltonizmie), kontrast z bielą ≥ 4,5:1. */
export const MODULE_COLORS: Record<WerkoraModule['code'], string> = {
  TIME: '#1D4ED8',
  ESTIMATE: '#B45309',
  PROJECTS: '#166534',
}

/** Jaśniejsze odcienie dla nieaktywnych modułów na ciemnym nagłówku (kontrast z #374151 i ciemnym motywem ≥ 4,5:1). */
export const MODULE_COLORS_ON_DARK: Record<WerkoraModule['code'], string> = {
  TIME: '#93C5FD',
  ESTIMATE: '#FCD34D',
  PROJECTS: '#86EFAC',
}

export function ModuleIcon({ code }: { code: WerkoraModule['code'] }) {
  const common = {
    width: 18,
    height: 18,
    viewBox: '0 0 24 24',
    fill: 'none',
    stroke: 'currentColor',
    strokeWidth: 2,
    strokeLinecap: 'round' as const,
    strokeLinejoin: 'round' as const,
    'aria-hidden': true,
  }
  if (code === 'TIME')
    return (
      <svg {...common}>
        <circle cx="12" cy="12" r="9" />
        <path d="M12 7v5l3 2" />
      </svg>
    )
  if (code === 'ESTIMATE')
    return (
      <svg {...common}>
        <rect x="5" y="3" width="14" height="18" rx="2" />
        <path d="M9 7h6M9 11h6M9 15h3" />
      </svg>
    )
  return (
    <svg {...common}>
      <path d="M3 6l6-3 6 3 6-3v15l-6 3-6-3-6 3z" />
      <path d="M9 3v15M15 6v15" />
    </svg>
  )
}

/**
 * Przełącznik modułów u góry ekranu: ikona i nazwa każdego modułu, do którego użytkownik ma dostęp.
 * Przy jednym module (np. monter z samym Czasem pracy) nic nie rysuje.
 * `compact` – same ikony z podpisem dostępnym dla czytników (wąskie ekrany).
 * `onDark` – nagłówek ciemny (grafitowy albo ciemny motyw): nieaktywne moduły w jaśniejszych odcieniach.
 */
export function ModuleSwitcher({
  modules,
  current,
  compact = false,
  onDark = false,
}: {
  modules: WerkoraModule[]
  current: WerkoraModule['code']
  compact?: boolean
  onDark?: boolean
}) {
  if (modules.length < 2) return null
  return (
    <nav aria-label="Moduły Werkora" style={{ display: 'flex', gap: 4, alignItems: 'center' }}>
      {modules.map((m) => {
        const on = m.code === current
        const color = MODULE_COLORS[m.code] ?? m.color
        return (
          <a
            key={m.code}
            href={m.path}
            aria-current={on ? 'page' : undefined}
            aria-label={compact ? m.name : undefined}
            title={compact ? m.name : undefined}
            data-module={m.code}
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: 6,
              minHeight: 36,
              padding: compact ? '0 10px' : '0 12px',
              borderRadius: 8,
              border: `1px solid ${on ? color : 'transparent'}`,
              background: on ? color : 'transparent',
              color: on ? '#FFFFFF' : onDark ? MODULE_COLORS_ON_DARK[m.code] : color,
              fontSize: 14,
              fontWeight: 600,
              textDecoration: 'none',
              whiteSpace: 'nowrap',
            }}
          >
            <ModuleIcon code={m.code} />
            {!compact && <span>{m.name}</span>}
          </a>
        )
      })}
    </nav>
  )
}

/** Pasek w kolorze modułu pod nagłówkiem – od razu widać, w którym module jesteś. */
export function ModuleAccent({ code }: { code: WerkoraModule['code'] }) {
  return <div aria-hidden="true" style={{ height: 3, background: MODULE_COLORS[code] }} />
}
