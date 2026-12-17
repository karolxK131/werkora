import { TextInput } from '@mantine/core'
import { useEffect, useRef, useState } from 'react'

/** Pole edytowane w miejscu: zapis po Enter lub opuszczeniu pola (autozapis). */
export function EditableText({
  value,
  onSave,
  numeric = false,
  w,
  placeholder,
  disabled,
  align = 'left',
  size = 'xs',
}: {
  value: string | number | null | undefined
  onSave: (v: string) => unknown
  numeric?: boolean
  w?: number | string
  placeholder?: string
  disabled?: boolean
  align?: 'left' | 'right'
  size?: 'xs' | 'sm'
}) {
  const norm = (v: any) => {
    if (v === null || v === undefined) return ''
    if (numeric) {
      const n = Number(v)
      return isNaN(n) ? String(v) : String(Number(n.toFixed(4))).replace('.', ',')
    }
    return String(v)
  }
  const [v, setV] = useState(norm(value))
  const latest = useRef(value)
  useEffect(() => {
    latest.current = value
  })
  useEffect(() => setV(norm(value)), [value])

  function commit() {
    const out = numeric ? v.replace(/\s/g, '').replace(',', '.') : v
    if (out === (numeric ? norm(value).replace(',', '.') : norm(value))) return
    if (numeric && out !== '' && isNaN(Number(out))) {
      setV(norm(value))
      return
    }
    // po zapisie (także nieudanym/odrzuconym przez serwer) pole pokazuje wartość z serwera, nie odrzuconą wpisaną
    Promise.resolve(onSave(out))
      .catch(() => undefined)
      .finally(() => setV(norm(latest.current)))
  }

  return (
    <TextInput
      size={size}
      w={w}
      value={v}
      placeholder={placeholder}
      disabled={disabled}
      onChange={(e) => setV(e.currentTarget.value)}
      onBlur={commit}
      onKeyDown={(e) => {
        if (e.key === 'Enter') (e.target as HTMLInputElement).blur()
        if (e.key === 'Escape') setV(norm(value))
      }}
      styles={{ input: { textAlign: align, fontVariantNumeric: 'tabular-nums' } }}
    />
  )
}
