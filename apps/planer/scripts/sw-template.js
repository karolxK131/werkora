/* Service worker Planera Instalacji – generowany przy budowaniu (scripts/pwa-plugin.mjs).
 * Wszystkie pliki programu są zapisywane w pamięci podręcznej przy instalacji, więc program
 * uruchamia się i działa bez internetu. Projekty użytkownika nie przechodzą przez service worker
 * (są w IndexedDB i w plikach na dysku). */
const VERSION = '__VERSION__'
const CACHE = `planer-${VERSION}`
const PRECACHE = __PRECACHE__

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(CACHE).then((c) => c.addAll(PRECACHE)))
})

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k.startsWith('planer-') && k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  )
})

// nowa wersja czeka, aż użytkownik kliknie „Odśwież” (żeby nie podmieniać programu w trakcie pracy)
self.addEventListener('message', (event) => {
  if (event.data === 'skip-waiting') self.skipWaiting()
})

self.addEventListener('fetch', (event) => {
  const req = event.request
  if (req.method !== 'GET') return
  const url = new URL(req.url)
  if (url.origin !== self.location.origin) return
  if (req.mode === 'navigate') {
    // strona startowa (także przy otwieraniu plików z systemu) zawsze z pamięci podręcznej
    event.respondWith(caches.match('./index.html', { cacheName: CACHE, ignoreVary: true }).then((r) => r || fetch(req)))
    return
  }
  event.respondWith(caches.match(req, { cacheName: CACHE, ignoreSearch: true, ignoreVary: true }).then((r) => r || fetch(req)))
})
