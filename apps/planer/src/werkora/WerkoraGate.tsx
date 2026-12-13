import { useEffect, useState, type ReactNode } from 'react'
import { decide, fetchPlatform, loginUrl, readCache, writeCache, OFFLINE_DAYS, type Access } from './access'
import { ModuleSwitcher } from './ModuleSwitcher'
import { startPlanSync } from './planSync'

/** Czy Planer działa jako moduł Werkora (build z VITE_WERKORA=1). Bez tego – samodzielny Planer jak dotąd. */
export const WERKORA = import.meta.env.VITE_WERKORA === '1'

/**
 * Moduł Projektowanie w Werkora: sprawdza wspólne logowanie i licencję firmy, pokazuje pasek z przełącznikiem
 * modułów i zielony akcent. Bez sieci wpuszcza na podstawie potwierdzenia sprzed maks. OFFLINE_DAYS dni.
 */
export function WerkoraGate({ children }: { children: ReactNode }) {
  const [access, setAccess] = useState<Access | null>(null)
  useEffect(() => {
    let alive = true
    void fetchPlatform().then((f) => {
      const a = decide(f, readCache(), Date.now())
      writeCache(a)
      if (!alive) return
      if (a.kind === 'login') location.assign(loginUrl())
      if (a.kind === 'granted') startPlanSync()  // faza 5: zaległe zapisy idą na serwer po powrocie sieci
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
        <a className="werkora-brand" href="/" aria-label="Werkora – start">
          <span className="werkora-mark">W</span>Werkora
        </a>
        <ModuleSwitcher modules={access.modules} current="PROJECTS" compact={window.innerWidth < 720} />
        <span className="werkora-spacer" />
        {access.offline && (
          <span className="werkora-offline" title={`Dostęp potwierdzony ${new Date(access.checkedAt).toLocaleDateString('pl-PL')}`}>
            Tryb offline
          </span>
        )}
        {access.tenantName && <span className="werkora-tenant">{access.tenantName}</span>}
      </div>
      <div className="werkora-body">{children}</div>
    </div>
  )
}
