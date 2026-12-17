// Pole „godziny” w polskim zapisie: 7,5 / 7.5 / 7:30 / 7h30 / 1:05 → minuty.
// Test 15.12: wpisywane znak po znaku „7:30” dawało 24 h, „7,5” – 75 h.

export const MAX_HOURS_MIN = 24 * 60

/** Tekst → minuty albo null, gdy to nie jest poprawny czas (0 < t ≤ 24 h). */
export function parseHours(raw: string): number | null {
  const t = raw.trim().toLowerCase().replace(/\s/g, '').replace(/h$/, '')
  if (!t) return null
  let minutes: number
  const hm = /^(\d{1,2})[:h](\d{1,2})$/.exec(t)
  if (hm) {
    if (Number(hm[2]) > 59) return null
    minutes = Number(hm[1]) * 60 + Number(hm[2])
  } else if (/^\d+([.,]\d{1,2})?$/.test(t)) {
    minutes = Math.round(Number(t.replace(',', '.')) * 60)
  } else return null
  return minutes > 0 && minutes <= MAX_HOURS_MIN ? minutes : null
}

/** 450 → „7:30”, 480 → „8:00”. */
export function formatHours(minutes: number): string {
  return `${Math.floor(minutes / 60)}:${String(minutes % 60).padStart(2, '0')}`
}

/** Godzina doby „7:30”, „730”, „07.30”, „7” → „07:30” (24 h, bez AM/PM); null, gdy to nie jest godzina. */
export function parseClock(raw: string): string | null {
  const t = raw.trim().replace(/[.\s]/g, ':')
  let h: number
  let m: number
  const hm = /^(\d{1,2}):(\d{1,2})$/.exec(t)
  if (hm) {
    h = Number(hm[1])
    m = Number(hm[2])
  } else if (/^\d{3,4}$/.test(t)) {
    h = Number(t.slice(0, -2))
    m = Number(t.slice(-2))
  } else if (/^\d{1,2}$/.test(t)) {
    h = Number(t)
    m = 0
  } else return null
  if (h > 23 || m > 59) return null
  return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}`
}
