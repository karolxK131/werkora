import { useEffect, useRef, useState } from 'react'

/** Pole liczbowe zatwierdzane Enterem/utratą fokusu (nie zapisuje stanów pośrednich typu „-” czy „1,”). */
export function NumField({ value, onCommit, step = 1, min, max, suffix, testId, disabled, placeholder }: {
  value: number | undefined
  onCommit: (v: number | undefined) => void
  step?: number
  min?: number
  max?: number
  suffix?: string
  testId?: string
  disabled?: boolean
  placeholder?: string
}) {
  const fmt = (v: number | undefined) => (v === undefined || Number.isNaN(v) ? '' : String(+v.toFixed(4)))
  const [text, setText] = useState(fmt(value))
  const done = useRef(false)
  useEffect(() => setText(fmt(value)), [value])
  const commit = () => {
    if (done.current) {
      done.current = false
      return
    }
    const t = text.trim().replace(',', '.')
    if (t === '') return onCommit(undefined)
    let n = Number(t)
    if (!Number.isFinite(n)) return setText(fmt(value))
    if (min !== undefined) n = Math.max(min, n)
    if (max !== undefined) n = Math.min(max, n)
    if (n !== value) onCommit(n)
    else setText(fmt(value))
  }
  return (
    <span className="num-field">
      <input
        inputMode="decimal"
        value={text}
        disabled={disabled}
        placeholder={placeholder}
        data-testid={testId}
        onChange={(e) => setText(e.target.value)}
        onBlur={commit}
        onKeyDown={(e) => {
          if (e.key === 'Enter') {
            commit()
            done.current = true
            ;(e.target as HTMLInputElement).blur()
          } else if (e.key === 'Escape') {
            setText(fmt(value))
            done.current = true
            ;(e.target as HTMLInputElement).blur()
          } else if (e.key === 'ArrowUp' || e.key === 'ArrowDown') {
            e.preventDefault()
            const n = (value ?? 0) + (e.key === 'ArrowUp' ? step : -step) * (e.shiftKey ? 10 : 1)
            onCommit(+n.toFixed(6))
          }
        }}
      />
      {suffix ? <span className="suffix">{suffix}</span> : null}
    </span>
  )
}

/** Pole tekstowe zatwierdzane Enterem lub utratą fokusu. */
export function TextField({ value, onCommit, testId, placeholder, list, multiline }: { value: string | undefined; onCommit: (v: string) => void; testId?: string; placeholder?: string; list?: string; multiline?: boolean }) {
  const [text, setText] = useState(value ?? '')
  const done = useRef(false)
  useEffect(() => setText(value ?? ''), [value])
  const commit = () => {
    if (done.current) {
      done.current = false
      return
    }
    if (text !== (value ?? '')) onCommit(text)
  }
  if (multiline)
    return <textarea rows={2} value={text} placeholder={placeholder} data-testid={testId} onChange={(e) => setText(e.target.value)} onBlur={commit} />
  return (
    <input
      value={text}
      list={list}
      placeholder={placeholder}
      data-testid={testId}
      onChange={(e) => setText(e.target.value)}
      onBlur={commit}
      onKeyDown={(e) => {
        if (e.key === 'Enter') {
          commit()
          done.current = true
          ;(e.target as HTMLInputElement).blur()
        } else if (e.key === 'Escape') {
          setText(value ?? '')
          done.current = true
          ;(e.target as HTMLInputElement).blur()
        }
      }}
    />
  )
}

export function Row({ label, children, hint }: { label: string; children: React.ReactNode; hint?: string }) {
  return (
    <label className="prop-row" title={hint}>
      <span className="prop-label">{label}</span>
      <span className="prop-value">{children}</span>
    </label>
  )
}
