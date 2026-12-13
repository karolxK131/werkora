import { useEffect, useState, type ReactNode } from 'react'
import { CACHE_KEY, decide, fetchPlatform, loginUrl, readCache, writeCache, OFFLINE_DAYS, type Access } from './access'
import { roleName, WerkoraHeader } from './WerkoraHeader'
import { ProjectSettingsSection } from '../ui/RoomProps'

/** Ustawienia projektu (zębatka w nagłówku Werkora) – w samodzielnym Planerze są w panelu Właściwości. */
function SettingsDialog({ onClose }: { onClose: () => void }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])
  return (
    <div className="dialog-backdrop" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="dialog dialog-center werkora-settings" role="dialog" aria-label="Ustawienia projektu" data-testid="werkora-settings-dialog">
        <div className="dialog-title">Ustawienia projektu</div>
        <ProjectSettingsSection />
        <div className="dialog-actions">
          <button className="primary" onClick={onClose} autoFocus>
            Gotowe
          </button>
        </div>
      </div>
    </div>
  )
}

/** Tryb nocny wspólny z Wycenami i Czasem pracy: ta sama zapamiętana wartość (Mantine, klucz 'werkora-theme'). */
export const THEME_KEY = 'werkora-theme'

export function readDark(storage: Storage = localStorage): boolean {
  try {
    const v = storage.getItem(THEME_KEY)
    if (v === 'dark') return true
    if (v === 'auto') return window.matchMedia?.('(prefers-color-scheme: dark)').matches ?? false
  } catch {
    /* brak dostępu do pamięci przeglądarki */
  }
  return false
}

function useDarkMode() {
  const [dark, setDark] = useState(readDark)
  useEffect(() => {
    document.documentElement.classList.toggle('dark', dark)
    document.documentElement.style.colorScheme = dark ? 'dark' : 'light'
  }, [dark])
  const toggle = () =>
    setDark((d) => {
      try {
        localStorage.setItem(THEME_KEY, d ? 'light' : 'dark')
      } catch {
        /* tryb i tak się przełączy do końca sesji */
      }
      return !d
    })
  return [dark, toggle] as const
}

async function logoutWerkora() {
  const csrf = document.cookie.split('; ').find((c) => c.startsWith('__Host-wyceny_csrf=') || c.startsWith('wyceny_csrf='))
  try {
    await fetch('/api/auth/logout', {
      method: 'POST',
      credentials: 'same-origin',
      headers: csrf ? { 'X-CSRF-Token': decodeURIComponent(csrf.split('=').slice(1).join('=')) } : {},
    })
  } catch {
    /* bez sieci – i tak przechodzimy na logowanie */
  }
  localStorage.removeItem(CACHE_KEY)
  location.assign('/login')
}

/** Czy Planer działa jako moduł Werkora (build z VITE_WERKORA=1). Bez tego – samodzielny Planer jak dotąd. */
export const WERKORA = import.meta.env.VITE_WERKORA === '1'

/**
 * Moduł Projektowanie w Werkora: sprawdza wspólne logowanie i licencję firmy, pokazuje pasek z przełącznikiem
 * modułów i zielony akcent. Bez sieci wpuszcza na podstawie potwierdzenia sprzed maks. OFFLINE_DAYS dni.
 */
export function WerkoraGate({ children }: { children: ReactNode }) {
  const [access, setAccess] = useState<Access | null>(null)
  const [dark, toggleDark] = useDarkMode()
  const [settings, setSettings] = useState(false)
  const [narrow, setNarrow] = useState(() => window.innerWidth < 720)
  useEffect(() => {
    const on = () => setNarrow(window.innerWidth < 720)
    window.addEventListener('resize', on)
    return () => window.removeEventListener('resize', on)
  }, [])
  useEffect(() => {
    let alive = true
    void fetchPlatform().then((f) => {
      const a = decide(f, readCache(), Date.now())
      writeCache(a)
      if (!alive) return
      if (a.kind === 'login') location.assign(loginUrl())
      setAccess(a)
    })
    return () => {
      alive = false
    }
  }, [])

  if (access === null || access.kind === 'login') return <div className="werkora-wait">Sprawdzanie dostępu…</div>
  if (access.kind === 'no-module')
    return (
      <div className="werkora-block" role="alert">
        <h1>Twoja firma nie ma modułu Projektowanie</h1>
        <p>Poproś właściciela firmy o dostęp albo przejdź do modułu, z którego korzystasz.</p>
        <p>
          {access.modules.map((m) => (
            <a key={m.code} href={m.path} style={{ color: m.color, fontWeight: 600, marginRight: 16 }}>
              {m.name}
            </a>
          ))}
        </p>
      </div>
    )
  if (access.kind === 'offline-expired')
    return (
      <div className="werkora-block" role="alert">
        <h1>Połącz się z internetem</h1>
        <p>Projektowanie działa bez sieci do {OFFLINE_DAYS} dni od ostatniego logowania. Połącz się, żeby potwierdzić dostęp – Twoje projekty są bezpieczne na tym urządzeniu.</p>
        <a href={loginUrl()}>Zaloguj się</a>
      </div>
    )
  return (
    <div className="werkora-shell">
      <div className="werkora-bar">
        <WerkoraHeader
          module="PROJECTS"
          modules={access.modules}
          userName={access.userName}
          userRole={roleName(access.modules.find((m) => m.code === 'PROJECTS')?.role)}
          dark={dark}
          onToggleDark={toggleDark}
          onLogout={() => void logoutWerkora()}
          compact={narrow}
          homeHref="/plan/"
          onSettings={() => setSettings(true)}
          settingsActive={settings}
          extra={
            access.offline ? (
              <span className="werkora-offline" title={`Dostęp potwierdzony ${new Date(access.checkedAt).toLocaleDateString('pl-PL')}`}>
                Tryb offline
              </span>
            ) : undefined
          }
        />
      </div>
      <div className="werkora-body">{children}</div>
      {settings && <SettingsDialog onClose={() => setSettings(false)} />}
    </div>
  )
}
