import { TextInput } from '@mantine/core'
import { useState } from 'react'
import { formatHours, parseHours } from '../hours'

/**
 * Pole godzin jako tekst: wpisywanie „7:30”, „7,5” albo „7.5” znak po znaku niczego nie zmienia w trakcie,
 * wartość jest sprawdzana po wyjściu z pola (albo Enter). Błędny wpis zostaje podświetlony, nie jest zamieniany na 24 h.
 */
export default function HoursInput({ minutes, onChange, ...rest }: {
  minutes: number
  onChange: (minutes: number) => void
  'aria-label'?: string
  w?: number
}) {
  const [text, setText] = useState(formatHours(minutes))
  const [bad, setBad] = useState(false)
  const [seen, setSeen] = useState(minutes)
  if (seen !== minutes) {
    // wartość zmieniła się z zewnątrz (nie przez to pole) – odśwież tekst
    setSeen(minutes)
    if (parseHours(text) !== minutes) setText(formatHours(minutes))
    setBad(false)
  }

  const commit = () => {
    const m = parseHours(text)
    if (m === null) {
      setBad(true)
      return
    }
    setBad(false)
    setText(formatHours(m))
    if (m !== minutes) onChange(m)
  }
  return (
    <TextInput size="xs" inputMode="text" value={text} error={bad ? 'np. 7:30 lub 7,5 (maks. 24 h)' : undefined}
               aria-invalid={bad || undefined} placeholder="g:mm" styles={{ error: { fontSize: 10 } }}
               onChange={(e) => {
                 setText(e.currentTarget.value)
                 const m = parseHours(e.currentTarget.value)
                 setBad(false)
                 if (m !== null && m !== minutes && !/[.,:h]$/.test(e.currentTarget.value.trim())) onChange(m)
               }}
               onBlur={commit} onKeyDown={(e) => e.key === 'Enter' && commit()} {...rest} />
  )
}
