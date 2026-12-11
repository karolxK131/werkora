import type { FontBytes } from './pdfExport'

let cache: Promise<FontBytes> | null = null

/** Czcionki do eksportu PDF (Liberation Sans, SIL OFL 1.1) – ładowane przy pierwszym eksporcie. */
export function loadFonts(): Promise<FontBytes> {
  if (!cache) {
    const get = async (f: string) => {
      const r = await fetch(new URL(`fonts/${f}`, document.baseURI))
      if (!r.ok) throw new Error(`Nie udało się wczytać czcionki ${f}`)
      return new Uint8Array(await r.arrayBuffer())
    }
    cache = Promise.all([get('LiberationSans-Regular.ttf'), get('LiberationSans-Bold.ttf')]).then(([regular, bold]) => ({ regular, bold }))
    cache.catch(() => (cache = null))
  }
  return cache
}
