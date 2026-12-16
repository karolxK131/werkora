// Werkora – wspólny nagłówek wszystkich modułów (Czas pracy · Wyceny · Projektowanie).
// ŹRÓDŁO: packages/werkora-ui/WerkoraHeader.tsx. Kopie w aplikacjach (src/werkora/) tworzy
// `node scripts/sync-werkora-ui.mjs`; CI sprawdza, że są identyczne (`--check`).
//
// Układ jest taki sam w każdym module, różni się tylko kolor akcentu:
//   lewy górny róg  – znak „W”, napis „Werkora”, pod nim nazwa uruchomionego modułu,
//   prawy górny róg – menu rozwijane modułów, ustawienia modułu, tryb nocny, nazwa i rola użytkownika, wylogowanie.
// Bez zależności poza Reactem (Mantine w Wycenach i Czasie pracy, własne style w Projektowaniu).
import { useEffect, useId, useRef, useState, type CSSProperties, type ReactNode } from 'react'
import { MODULE_COLORS, MODULE_COLORS_ON_DARK, ModuleIcon, type WerkoraModule } from './ModuleSwitcher'

type Code = WerkoraModule['code']

export const MODULE_NAMES: Record<Code, string> = {
  TIME: 'Czas pracy',
  ESTIMATE: 'Wyceny',
  PROJECTS: 'Projektowanie',
}

/** Nazwy ról z platformy (firma i moduły) po polsku. */
export const ROLE_NAMES: Record<string, string> = {
  owner: 'Właściciel',
  admin: 'Administrator',
  estimator: 'Kosztorysant',
  employee: 'Pracownik',
  monter: 'Monter',
  manager: 'Kierownik',
  accountant: 'Księgowość',
  designer: 'Projektant',
  viewer: 'Podgląd',
  member: 'Członek firmy',
}

export function roleName(role?: string | null): string {
  if (!role) return ''
  return ROLE_NAMES[role] ?? ROLE_NAMES[role.toLowerCase()] ?? role
}

/** Wysokość nagłówka – ta sama we wszystkich modułach. */
export const WERKORA_HEADER_HEIGHT = 60

/** Kolory nagłówka (jasny / nocny). Kontrast tekstu ≥ 4,5:1 w obu motywach. */
function palette(dark: boolean) {
  return dark
    ? { bg: '#1B1B1F', fg: '#F3F4F6', muted: '#A1A1AA', line: '#3F3F46', hover: 'rgba(255,255,255,0.08)', menu: '#232328' }
    : { bg: '#FFFFFF', fg: '#1F2937', muted: '#6B7280', line: '#E5E7EB', hover: '#F3F4F6', menu: '#FFFFFF' }
}

function Icon({ d, size = 18 }: { d: ReactNode; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2}
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {d}
    </svg>
  )
}
const MOON = <path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9z" />
const SUN = (
  <>
    <circle cx="12" cy="12" r="4" />
    <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
  </>
)
const LOGOUT = (
  <>
    <path d="M14 8V6a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h7a2 2 0 0 0 2-2v-2" />
    <path d="M9 12h12l-3-3M18 15l3-3" />
  </>
)
const GRID = (
  <>
    <rect x="4" y="4" width="6" height="6" rx="1" />
    <rect x="14" y="4" width="6" height="6" rx="1" />
    <rect x="4" y="14" width="6" height="6" rx="1" />
    <rect x="14" y="14" width="6" height="6" rx="1" />
  </>
)
const GEAR = (
  <>
    <path d="M10.3 4.3c.4-1.8 3-1.8 3.4 0a1.7 1.7 0 0 0 2.6 1.1c1.5-.9 3.3.8 2.4 2.4a1.7 1.7 0 0 0 1 2.5c1.8.5 1.8 3 0 3.5a1.7 1.7 0 0 0-1 2.5c.9 1.6-.9 3.3-2.4 2.4a1.7 1.7 0 0 0-2.6 1.1c-.4 1.8-3 1.8-3.4 0a1.7 1.7 0 0 0-2.6-1.1c-1.5.9-3.3-.8-2.4-2.4a1.7 1.7 0 0 0-1-2.5c-1.8-.5-1.8-3 0-3.5a1.7 1.7 0 0 0 1-2.5c-.9-1.6.9-3.3 2.4-2.4a1.7 1.7 0 0 0 2.6-1.1z" />
    <circle cx="12" cy="12" r="3" />
  </>
)
const CHEVRON = <path d="M6 9l6 6 6-6" />
const CHECK = <path d="M5 12l5 5L20 7" />

/**
 * Menu rozwijane modułów (prawy górny róg). Przy jednym module (np. monter z samym Czasem pracy) nic nie rysuje.
 * Klawiatura: Enter/Spacja/strzałka w dół otwiera, strzałki przechodzą po modułach, Escape zamyka.
 */
export function ModuleMenu({
  modules,
  current,
  dark = false,
  compact = false,
}: {
  modules: WerkoraModule[]
  current: Code | null
  dark?: boolean
  compact?: boolean
}) {
  const [open, setOpen] = useState(false)
  const root = useRef<HTMLDivElement>(null)
  const items = useRef<(HTMLAnchorElement | null)[]>([])
  const id = useId()
  const p = palette(dark)

  useEffect(() => {
    if (!open) return
    const onDown = (e: MouseEvent) => {
      if (root.current && !root.current.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('mousedown', onDown)
    const i = Math.max(0, modules.findIndex((m) => m.code === current))
    items.current[i]?.focus()
    return () => document.removeEventListener('mousedown', onDown)
  }, [open, modules, current])

  if (modules.length < 2) return null
  const btn: CSSProperties = {
    display: 'inline-flex', alignItems: 'center', gap: 6, minHeight: 36, padding: compact ? '0 8px' : '0 10px',
    borderRadius: 8, border: `1px solid ${p.line}`, background: open ? p.hover : 'transparent', color: p.fg,
    font: 'inherit', fontSize: 14, fontWeight: 600, cursor: 'pointer', whiteSpace: 'nowrap',
  }
  return (
    <div ref={root} style={{ position: 'relative' }}
      onKeyDown={(e) => {
        if (e.key === 'Escape' && open) {
          setOpen(false)
          root.current?.querySelector('button')?.focus()
        }
        if (!open || (e.key !== 'ArrowDown' && e.key !== 'ArrowUp')) return
        e.preventDefault()
        const list = items.current.filter(Boolean) as HTMLAnchorElement[]
        const at = list.indexOf(document.activeElement as HTMLAnchorElement)
        const next = (at + (e.key === 'ArrowDown' ? 1 : -1) + list.length) % list.length
        list[next]?.focus()
      }}
    >
      <button type="button" style={btn} aria-haspopup="menu" aria-expanded={open} aria-controls={id}
        title="Przełącz moduł" onClick={() => setOpen((o) => !o)}
        onKeyDown={(e) => {
          if (e.key === 'ArrowDown' && !open) {
            e.preventDefault()
            setOpen(true)
          }
        }}
      >
        <Icon d={GRID} />
        {compact ? <span style={visuallyHidden}>Moduły</span> : <span>Moduły</span>}
        <Icon d={CHEVRON} size={16} />
      </button>
      {open && (
        <div id={id} role="menu" aria-label="Moduły Werkora"
          style={{
            position: 'absolute', right: 0, top: 'calc(100% + 6px)', minWidth: 240, padding: 6, zIndex: 1000,
            background: p.menu, color: p.fg, border: `1px solid ${p.line}`, borderRadius: 10,
            boxShadow: '0 10px 30px rgba(0,0,0,0.18)',
          }}
        >
          {modules.map((m, i) => {
            const on = m.code === current
            const color = (dark ? MODULE_COLORS_ON_DARK : MODULE_COLORS)[m.code] ?? m.color
            return (
              <a key={m.code} ref={(el) => { items.current[i] = el }} role="menuitem" href={m.path}
                aria-current={on ? 'page' : undefined} data-module={m.code}
                onClick={(e) => {
                  if (on) {
                    e.preventDefault()
                    setOpen(false)
                  }
                }}
                style={{
                  display: 'flex', alignItems: 'center', gap: 10, padding: '8px 10px', borderRadius: 8,
                  textDecoration: 'none', color: p.fg, background: on ? p.hover : 'transparent',
                  boxShadow: on ? `inset 3px 0 0 ${color}` : undefined, outlineOffset: -2,
                }}
                onMouseEnter={(e) => (e.currentTarget.style.background = p.hover)}
                onMouseLeave={(e) => (e.currentTarget.style.background = on ? p.hover : 'transparent')}
              >
                <span style={{ display: 'grid', placeItems: 'center', width: 30, height: 30, borderRadius: 8, background: MODULE_COLORS[m.code], color: '#FFFFFF', flex: 'none' }}>
                  <ModuleIcon code={m.code} />
                </span>
                <span style={{ display: 'flex', flexDirection: 'column', lineHeight: 1.25, flex: 1 }}>
                  <span style={{ fontSize: 14, fontWeight: 600 }}>{m.name}</span>
                  {m.role && <span style={{ fontSize: 12, color: p.muted }}>{roleName(m.role)}</span>}
                </span>
                {on && <span style={{ color }}><Icon d={CHECK} size={16} /></span>}
              </a>
            )
          })}
        </div>
      )}
    </div>
  )
}

const visuallyHidden: CSSProperties = {
  position: 'absolute', width: 1, height: 1, overflow: 'hidden', clip: 'rect(0 0 0 0)', whiteSpace: 'nowrap',
}

/**
 * Nagłówek modułu Werkora. Rysuje się na całej szerokości; aplikacja wstawia go do swojego paska
 * (AppShell.Header w Mantine albo własny element w Projektowaniu).
 * `start` – np. przycisk menu na telefonie (przed logo), `extra` – dodatki przed menu modułów (wybór firmy, „offline”).
 * `settingsHref` / `onSettings` – ikona ustawień modułu (zębatka); `settingsActive` – ustawienia są właśnie otwarte.
 * Ustawień nie ma w menu bocznym modułów – tylko tutaj.
 */
/** Wspólne ustawienia Werkora (jedna strona dla wszystkich modułów, w aplikacji platformy pod /ustawienia). */
export const SETTINGS_PATH = '/ustawienia'
/** Kolor wspólnych ustawień – grafit, bo nie należą do żadnego modułu. */
export const SETTINGS_COLOR = '#374151'
export const SETTINGS_COLOR_ON_DARK = '#D1D5DB'

export function WerkoraHeader({
  module,
  modules,
  userName,
  userRole,
  dark,
  onToggleDark,
  onLogout,
  compact = false,
  start,
  extra,
  homeHref,
  settingsHref,
  onSettings,
  settingsActive = false,
}: {
  /** null = wspólne ustawienia (napis „Ustawienia”, grafitowy akcent) */
  module: Code | null
  modules: WerkoraModule[]
  userName?: string | null
  userRole?: string | null
  dark: boolean
  onToggleDark: () => void
  onLogout?: () => void
  compact?: boolean
  start?: ReactNode
  extra?: ReactNode
  homeHref?: string
  settingsHref?: string
  onSettings?: () => void
  settingsActive?: boolean
}) {
  const p = palette(dark)
  const accent = module ? MODULE_COLORS[module] : SETTINGS_COLOR
  const accentText = module ? (dark ? MODULE_COLORS_ON_DARK : MODULE_COLORS)[module] : dark ? SETTINGS_COLOR_ON_DARK : SETTINGS_COLOR
  const label = module ? MODULE_NAMES[module] : 'Ustawienia'
  const iconBtn: CSSProperties = {
    display: 'grid', placeItems: 'center', width: 36, height: 36, borderRadius: 8, border: `1px solid ${p.line}`,
    background: 'transparent', color: p.fg, cursor: 'pointer', padding: 0, flex: 'none',
  }
  return (
    <div className="werkora-header" data-module={module ?? 'SETTINGS'}
      style={{
        display: 'flex', alignItems: 'center', gap: 12, height: '100%', minHeight: WERKORA_HEADER_HEIGHT - 3,
        padding: '0 16px', background: p.bg, color: p.fg, boxSizing: 'border-box',
        borderBottom: `3px solid ${accent}`, fontFamily: 'Inter, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif',
      }}
    >
      {start}
      <a href={homeHref ?? modules.find((m) => m.code === module)?.path ?? '/'}
        aria-label={`Werkora – ${label}`}
        style={{ display: 'flex', alignItems: 'center', gap: 10, textDecoration: 'none', color: p.fg, minWidth: 0 }}
      >
        <span aria-hidden="true" style={{ display: 'grid', placeItems: 'center', width: 34, height: 34, borderRadius: 9, background: accent, color: '#FFFFFF', fontWeight: 800, fontSize: 17, flex: 'none' }}>
          W
        </span>
        <span style={{ display: 'flex', flexDirection: 'column', lineHeight: 1.15, minWidth: 0 }}>
          <span style={{ fontSize: 17, fontWeight: 800, letterSpacing: '-0.01em' }}>Werkora</span>
          <span data-testid="werkora-module-name" style={{ fontSize: 12.5, fontWeight: 600, color: accentText, whiteSpace: 'nowrap' }}>
            {label}
          </span>
        </span>
      </a>
      <span style={{ flex: 1 }} />
      {extra}
      <ModuleMenu modules={modules} current={module} dark={dark} compact={compact} />
      {(settingsHref || onSettings) && (
        <a href={settingsHref ?? '#'} aria-label="Ustawienia" title="Ustawienia" aria-current={settingsActive ? 'page' : undefined}
          data-testid="werkora-settings"
          onClick={(e) => {
            if (!onSettings) return
            e.preventDefault()
            onSettings()
          }}
          style={{ ...iconBtn, textDecoration: 'none', boxSizing: 'border-box',
            ...(settingsActive ? { borderColor: accent, color: accentText, boxShadow: `inset 0 0 0 1px ${accent}` } : {}) }}
        >
          <Icon d={GEAR} />
        </a>
      )}
      <button type="button" style={iconBtn} onClick={onToggleDark}
        aria-label={dark ? 'Tryb dzienny' : 'Tryb nocny'} title={dark ? 'Tryb dzienny' : 'Tryb nocny'}
      >
        <Icon d={dark ? SUN : MOON} />
      </button>
      {userName && (
        <span style={{ display: compact ? 'none' : 'flex', flexDirection: 'column', alignItems: 'flex-end', lineHeight: 1.2, maxWidth: 220 }}
          data-testid="werkora-user"
        >
          <span style={{ fontSize: 14, fontWeight: 600, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis', maxWidth: '100%' }}>
            {userName}
          </span>
          {userRole && <span style={{ fontSize: 12, color: p.muted, whiteSpace: 'nowrap' }}>{userRole}</span>}
        </span>
      )}
      {onLogout && (
        <button type="button" style={iconBtn} onClick={onLogout} aria-label="Wyloguj" title="Wyloguj">
          <Icon d={LOGOUT} />
        </button>
      )}
    </div>
  )
}
