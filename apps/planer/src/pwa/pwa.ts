import { create } from 'zustand'
import { openFiles } from '../ui/files'

/**
 * Aplikacja instalowalna (PWA): rejestracja service workera (praca offline), przycisk „Zainstaluj”,
 * powiadomienie o nowej wersji i otwieranie plików .planer/.pdf/zdjęć z systemu (po instalacji).
 */

interface InstallPromptEvent extends Event {
  prompt(): Promise<void>
  userChoice: Promise<{ outcome: 'accepted' | 'dismissed' }>
}

interface PwaState {
  /** przeglądarka pozwala zainstalować program (Chrome, Edge) */
  canInstall: boolean
  /** program działa jako zainstalowana aplikacja (własne okno) */
  installed: boolean
  /** pobrano nową wersję programu – czeka na odświeżenie */
  updateReady: boolean
  /** pliki programu są w pamięci urządzenia – działa bez internetu */
  offlineReady: boolean
}

export const usePwa = create<PwaState>(() => ({
  canInstall: false,
  installed: typeof matchMedia === 'function' && matchMedia('(display-mode: standalone)').matches,
  updateReady: false,
  offlineReady: false,
}))

let installEvent: InstallPromptEvent | null = null
let waiting: ServiceWorker | null = null

export async function promptInstall(): Promise<boolean> {
  if (!installEvent) return false
  await installEvent.prompt()
  const { outcome } = await installEvent.userChoice
  installEvent = null
  usePwa.setState({ canInstall: false })
  return outcome === 'accepted'
}

export function applyUpdate(): void {
  if (!waiting) return location.reload()
  navigator.serviceWorker.addEventListener('controllerchange', () => location.reload(), { once: true })
  waiting.postMessage('skip-waiting')
}

export function startPwa(): void {
  window.addEventListener('beforeinstallprompt', (e) => {
    e.preventDefault()
    installEvent = e as InstallPromptEvent
    usePwa.setState({ canInstall: true })
  })
  window.addEventListener('appinstalled', () => usePwa.setState({ canInstall: false, installed: true }))

  // pliki otwarte z systemu („Otwórz za pomocą → Planer Instalacji”, dwuklik na .planer)
  const lq = (window as unknown as { launchQueue?: { setConsumer(cb: (p: { files: FileSystemFileHandle[] }) => void): void } }).launchQueue
  lq?.setConsumer(async (params) => {
    if (!params.files?.length) return
    const files = await Promise.all(params.files.map((h) => h.getFile()))
    await openFiles(files)
  })

  if (!import.meta.env.PROD || !('serviceWorker' in navigator)) return
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('./sw.js').then((reg) => {
      const track = (sw: ServiceWorker | null) => {
        if (!sw) return
        const check = () => {
          if (sw.state !== 'installed') return
          if (navigator.serviceWorker.controller) {
            waiting = sw
            usePwa.setState({ updateReady: true })
          } else usePwa.setState({ offlineReady: true })
        }
        sw.addEventListener('statechange', check)
        check()
      }
      if (reg.waiting && navigator.serviceWorker.controller) track(reg.waiting)
      if (reg.active && !reg.installing) usePwa.setState({ offlineReady: true })
      reg.addEventListener('updatefound', () => track(reg.installing))
      // zainstalowana aplikacja bywa otwarta całymi dniami – sprawdzaj aktualizacje co godzinę
      setInterval(() => void reg.update().catch(() => {}), 60 * 60 * 1000)
    }, (e) => console.warn('Service worker:', e))
  })
}
