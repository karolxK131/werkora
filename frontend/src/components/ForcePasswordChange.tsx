import { Alert, Button, Center, Paper, PasswordInput, Stack, Text, Title } from '@mantine/core'
import { useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api, setToken } from '../api'

// Wymuszona zmiana hasła (E1-05): hasło startowe, znane hasło domyślne lub reset przez administratora.
// Do czasu zmiany serwer odrzuca wszystkie inne operacje (403).
export default function ForcePasswordChange({ email }: { email: string }) {
  const qc = useQueryClient()
  const [f, setF] = useState({ old_password: '', new_password: '', repeat: '' })
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    setError('')
    if (f.new_password !== f.repeat) {
      setError('Nowe hasła nie są takie same')
      return
    }
    setLoading(true)
    try {
      const r = await api<{ access_token: string }>('/auth/change-password', {
        body: { old_password: f.old_password, new_password: f.new_password },
      })
      setToken(r.access_token) // poprzednie sesje są unieważniane po zmianie hasła
      await qc.invalidateQueries()
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setLoading(false)
    }
  }

  return (
    <Center mih="100vh" p="md">
      <Paper withBorder p="xl" radius="md" w={420}>
        <form onSubmit={submit}>
          <Stack>
            <Title order={3}>Ustaw nowe hasło</Title>
            <Text size="sm" c="dimmed">
              Konto {email} używa hasła startowego lub hasła ustawionego przez administratora. Przed dalszą pracą ustaw
              własne hasło: co najmniej 10 znaków, litery i cyfry lub znaki specjalne.
            </Text>
            {error && <Alert color="red">{error}</Alert>}
            <PasswordInput label="Obecne hasło" required value={f.old_password} onChange={(e) => setF({ ...f, old_password: e.currentTarget.value })} />
            <PasswordInput label="Nowe hasło" required value={f.new_password} onChange={(e) => setF({ ...f, new_password: e.currentTarget.value })} />
            <PasswordInput label="Powtórz nowe hasło" required value={f.repeat} onChange={(e) => setF({ ...f, repeat: e.currentTarget.value })} />
            <Button type="submit" loading={loading}>
              Zmień hasło
            </Button>
            <Button
              variant="subtle"
              onClick={() => {
                setToken(null)
                qc.clear()
                window.location.href = '/login'
              }}
            >
              Wyloguj
            </Button>
          </Stack>
        </form>
      </Paper>
    </Center>
  )
}
