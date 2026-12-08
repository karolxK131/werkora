import { Alert, Button, PasswordInput, Stack } from '@mantine/core'
import { useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api } from '../api'
import { TONE } from '../theme'

/** Zmiana hasła. Serwer kończy wszystkie sesje konta i ustawia tej przeglądarce nową (cookie). */
export default function PasswordChangeForm({ onDone }: { onDone?: () => void }) {
  const qc = useQueryClient()
  const [f, setF] = useState({ current: '', next: '', repeat: '' })
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    setError('')
    if (f.next !== f.repeat) {
      setError('Nowe hasła nie są takie same')
      return
    }
    setLoading(true)
    try {
      await api('/auth/change-password', { body: { current_password: f.current, new_password: f.next } })
      setF({ current: '', next: '', repeat: '' })
      await qc.invalidateQueries()
      onDone?.()
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setLoading(false)
    }
  }

  return (
    <form onSubmit={submit}>
      <Stack>
        {error && <Alert color={TONE.danger}>{error}</Alert>}
        <PasswordInput
          label="Obecne hasło"
          autoComplete="current-password"
          required
          value={f.current}
          onChange={(e) => setF({ ...f, current: e.currentTarget.value })}
        />
        <PasswordInput
          label="Nowe hasło"
          description="Co najmniej 12 znaków, litery i cyfry lub znaki specjalne"
          autoComplete="new-password"
          required
          value={f.next}
          onChange={(e) => setF({ ...f, next: e.currentTarget.value })}
        />
        <PasswordInput
          label="Powtórz nowe hasło"
          autoComplete="new-password"
          required
          value={f.repeat}
          onChange={(e) => setF({ ...f, repeat: e.currentTarget.value })}
        />
        <Button type="submit" loading={loading}>
          Zmień hasło
        </Button>
      </Stack>
    </form>
  )
}
