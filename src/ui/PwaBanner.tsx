import { applyUpdate, promptInstall, usePwa } from '../pwa/pwa'
import { Icon } from './icons'

/** Przycisk „Zainstaluj” w nagłówku (gdy przeglądarka na to pozwala). */
export function InstallButton() {
  const canInstall = usePwa((s) => s.canInstall)
  if (!canInstall) return null
  return (
    <button className="install-btn" onClick={() => void promptInstall()} title="Zainstaluj Planer jako aplikację – ikona na pulpicie, własne okno, praca bez internetu" data-testid="btn-install">
      <Icon name="upload" size={16} /> Zainstaluj
    </button>
  )
}

/** Informacja o nowej wersji programu. */
export function UpdateBanner() {
  const updateReady = usePwa((s) => s.updateReady)
  if (!updateReady) return null
  return (
    <div className="banner banner-bottom" role="status" data-testid="update-banner">
      Dostępna jest nowa wersja programu. Projekt jest zapisywany automatycznie.
      <button className="primary" onClick={applyUpdate} data-testid="update-apply">Odśwież</button>
      <button onClick={() => usePwa.setState({ updateReady: false })}>Później</button>
    </div>
  )
}
