import { Button, Center, Paper, PasswordInput, Stack, Text, TextInput, Title } from '@mantine/core'
import { IconClockHour4 } from '@tabler/icons-react'
import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, isLoggedIn } from '../api'
import { TONE } from '../theme'

export default function Login() {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const nav = useNavigate()
  const qc = useQueryClient()

  useEffect(() => {
    if (isLoggedIn()) nav('/', { replace: true })
  }, [nav])

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    setLoading(true)
    setError('')
    try {
      await api('/auth/login', { body: { email, password } }) // serwer ustawia cookie sesji
      qc.clear()
      nav('/', { replace: true })
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setLoading(false)
    }
  }

  return (
    <Center mih="100dvh" p="md">
      <Paper withBorder p="xl" w={380} maw="100%" shadow="sm">
        <form onSubmit={submit}>
          <Stack>
            <Stack gap={4} align="center">
              <IconClockHour4 size={36} color="var(--mantine-color-amber-6)" aria-hidden />
              <Title order={3}>Kadry i czas pracy</Title>
              <Text c="dimmed" size="sm">
                Zaloguj się, aby kontynuować
              </Text>
            </Stack>
            <TextInput
              label="E-mail"
              type="email"
              autoComplete="username"
              value={email}
              onChange={(e) => setEmail(e.currentTarget.value)}
              required
              autoFocus
            />
            <PasswordInput
              label="Hasło"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.currentTarget.value)}
              required
            />
            {error && (
              <Text c={TONE.danger} size="sm" role="alert">
                {error}
              </Text>
            )}
            <Button type="submit" loading={loading}>
              Zaloguj
            </Button>
          </Stack>
        </form>
      </Paper>
    </Center>
  )
}
