import { TextInput } from '@mantine/core'
import { useState } from 'react'
import { parseClock } from '../hours'

/**
 * Godzina w zapisie 24 h jako zwykłe pole tekstowe. Natywne pole „time” w 12-godzinnych ustawieniach telefonu
 * pokazywało ucięte „08:00 A” / „:30 AM” (test 15.12, iPhone 13 i Pixel 7).
 */
export default function ClockInput({ value, onChange, label, compact, disabled }: {
  value: string | null
  onChange: (v: string | null) => void
  label: string
  compact?: boolean // w tabeli: bez widocznej etykiety (zostaje aria-label)
  disabled?: boolean
}) {
  const [text, setText] = useState(value ?? '')
  const [bad, setBad] = useState(false)
  const [seen, setSeen] = useState(value)
  if (seen !== value) {
    setSeen(value)
    if (parseClock(text) !== value) setText(value ?? '')
    setBad(false)
  }
  return (
    <TextInput size={compact ? 'xs' : 'sm'} label={compact ? undefined : label} disabled={disabled} value={text} inputMode="numeric" placeholder="gg:mm" maxLength={5}
               error={bad ? 'np. 07:30' : undefined} aria-label={label} miw={0}
               onChange={(e) => {
                 const v = e.currentTarget.value
                 setText(v)
                 const c = parseClock(v)
                 setBad(false)
                 if (v.trim() === '') onChange(null)
                 else if (c && /^\d{1,2}:\d{2}$/.test(v.trim())) onChange(c)
               }}
               onBlur={() => {
                 if (text.trim() === '') return setBad(false)
                 const c = parseClock(text)
                 if (c === null) return setBad(true)
                 setBad(false)
                 setText(c)
                 if (c !== value) onChange(c)
               }} />
  )
}
