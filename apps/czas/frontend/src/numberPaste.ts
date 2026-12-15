import type { ClipboardEvent, FormEvent } from 'react'

/**
 * Pola liczbowe w polskim zapisie (przecinek). Wklejona albo wpisana „30.5” nie może stać się 305
 * (test Werkory 15.12: stawka 10 razy za wysoka), a „7:30” w godzinach to 7,5 h.
 * Zwraca tekst w zapisie z przecinkiem albo null, gdy to nie jest liczba.
 */
export function normalizeNumberText(raw: string): string | null {
  const t = raw.replace(/[\s ]/g, '')
  const hm = /^(\d{1,2}):([0-5]\d)$/.exec(t)
  if (hm) {
    const v = Number(hm[1]) + Number(hm[2]) / 60
    return String(Math.round(v * 100) / 100).replace('.', ',')
  }
  if (/^-?\d+(\.\d{3})*,\d+$/.test(t)) return t.replace(/\./g, '') // 1.234,56
  if (/^-?\d+(,\d{3})+\.\d+$/.test(t)) return t.replace(/,/g, '').replace('.', ',') // 1,234.56
  if (/^-?\d+\.\d+$/.test(t)) return t.replace('.', ',') // 30.5
  if (/^-?\d+(,\d+)?$/.test(t)) return t
  return null
}

/** Domyślny onPaste dla NumberInput (theme.ts): wkleja liczbę po normalizacji zapisu. */
export function onNumberPaste(e: ClipboardEvent<HTMLInputElement>) {
  const text = e.clipboardData?.getData('text') ?? ''
  const norm = normalizeNumberText(text)
  if (norm === null || norm === text) return
  e.preventDefault()
  // insertText przechodzi przez zwykłą obsługę wpisywania pola (react-number-format), więc stan formularza się zgadza
  document.execCommand('insertText', false, norm)
}

/** Tekst wstawiony naraz (autouzupełnianie, klawiatura telefonu, narzędzia) – ta sama normalizacja co przy wklejaniu. */
export function onNumberBeforeInput(e: FormEvent<HTMLInputElement>) {
  const data = (e.nativeEvent as InputEvent).data
  if (!data || data.length < 2) return // pojedyncze znaki obsługuje allowedDecimalSeparators
  const norm = normalizeNumberText(data)
  if (norm === null || norm === data) return
  e.preventDefault()
  document.execCommand('insertText', false, norm)
}
