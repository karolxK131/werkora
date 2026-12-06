import { Button, Center, Paper, PasswordInput, Stack, Text, TextInput, Title } from '@mantine/core'
import { IconBolt } from '@tabler/icons-react'
import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { clearSession, isLoggedIn, logout } from '../api'
import { MfaLoginStep } from '../components/Mfa'

export default function Login() {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const [mfaStep, setMfaStep] = useState(false)
  const nav = useNavigate()
  const qc = useQueryClient()

  useEffect(() => {
    if (isLoggedIn()) nav('/', { replace: true })
  }, [])

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    setLoading(true)
    setError('')
    try {
      const form = new URLSearchParams({ username: email, password })
      const r = await fetch('/api/auth/login', { method: 'POST', body: form, credentials: 'same-origin' })
      const b = await r.json()
      if (!r.ok) throw new Error(b.detail || 'Błąd logowania')
      if (b.mfa_required) {
        setMfaStep(true) // drugi krok: kod z aplikacji (E7-07)
        return
      }
      // sesja: cookie HttpOnly ustawione przez serwer
      qc.clear()
      nav('/', { replace: true })
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setLoading(false)
    }
  }

  return (
    <Center mih="100vh" p="md">
      <Paper withBorder p="xl" w={380} maw="100%" shadow="sm">
        {mfaStep ? (
          <Stack>
            <Stack gap={4} align="center">
              <IconBolt size={36} color="var(--mantine-color-yellow-6)" />
              <Title order={3}>Logowanie dwuskładnikowe</Title>
            </Stack>
            <MfaLoginStep
              onDone={() => {
                qc.clear()
                nav('/', { replace: true })
              }}
              onCancel={async () => {
                await logout()
                clearSession()
                setMfaStep(false)
                setPassword('')
              }}
            />
          </Stack>
        ) : (
        <form onSubmit={submit}>
          <Stack>
            <Stack gap={4} align="center">
              <IconBolt size={36} color="var(--mantine-color-yellow-6)" />
              <Title order={3}>Wyceny Elektryczne</Title>
              <Text c="dimmed" size="sm">
                Zaloguj się, aby kontynuować
              </Text>
            </Stack>
            <TextInput label="E-mail" value={email} onChange={(e) => setEmail(e.currentTarget.value)} required autoFocus />
            <PasswordInput label="Hasło" value={password} onChange={(e) => setPassword(e.currentTarget.value)} required />
            {error && (
              <Text c="red" size="sm">
                {error}
              </Text>
            )}
            <Button type="submit" loading={loading}>
              Zaloguj
            </Button>
          </Stack>
        </form>
        )}
      </Paper>
    </Center>
  )
}
