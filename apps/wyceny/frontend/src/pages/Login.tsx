import { Button, Center, Paper, PasswordInput, Stack, Text, TextInput, Title } from '@mantine/core'
import { IconBolt } from '@tabler/icons-react'
import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { acceptSessionChange, clearSession, isLoggedIn, logout } from '../api'
import { MfaLoginStep } from '../components/Mfa'

/** Werkora: po zalogowaniu wraca tam, skąd przyszedł użytkownik (?next=/czas/…, /plan/… albo ekran Wycen).
 *  Tylko ścieżki modułów Werkora na tej samej domenie – bez otwartego przekierowania. */
export function nextModulePath(search: string): string | null {
  const next = new URLSearchParams(search).get('next')
  if (!next || !/^\/[\w\-./%?=&]*$/.test(next) || next.includes('..') || next.includes('//') || next.startsWith('/login') || next.startsWith('/api/')) return null
  return next
}

export default function Login() {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [notice] = useState(() => {
    try {
      const m = sessionStorage.getItem('werkora_login_msg')
      sessionStorage.removeItem('werkora_login_msg')
      return m ?? ''
    } catch {
      return ''
    }
  })
  const [loading, setLoading] = useState(false)
  const [mfaStep, setMfaStep] = useState(false)
  const nav = useNavigate()
  const qc = useQueryClient()
  const done = () => {
    const next = nextModulePath(location.search)
    if (next) location.assign(next)
    else nav('/', { replace: true })
  }

  // Ciasteczko CSRF bywa po martwej sesji (np. baza założona od nowa): najpierw pytamy serwer, czy sesja żyje –
  // bez tego strona logowania odsyłała do programu, a program z powrotem tu (pętla).
  useEffect(() => {
    if (!isLoggedIn()) return
    let alive = true
    fetch('/api/auth/me', { credentials: 'same-origin', headers: { Accept: 'application/json' } })
      .then((r) => {
        if (!alive) return
        if (r.ok) done()
        else if (r.status === 401) clearSession()
      })
      .catch(() => undefined) // bez sieci zostajemy na logowaniu
    return () => {
      alive = false
    }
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
      acceptSessionChange()
      done()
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
              <IconBolt size={36} color="var(--mantine-color-amber-6)" />
              <Title order={3}>Logowanie dwuskładnikowe</Title>
            </Stack>
            <MfaLoginStep
              onDone={() => {
                qc.clear()
                acceptSessionChange()
                done()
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
              <IconBolt size={36} color="var(--mantine-color-amber-6)" />
              <Title order={3}>Werkora</Title>
              <Text c="dimmed" size="sm" ta="center">
                Zaloguj się – jedno konto do Czasu pracy, Wycen i Projektowania
              </Text>
            </Stack>
            <TextInput label="E-mail" value={email} onChange={(e) => setEmail(e.currentTarget.value)} required autoFocus />
            <PasswordInput label="Hasło" value={password} onChange={(e) => setPassword(e.currentTarget.value)} required />
            {notice && !error && (
              <Text c="orange" size="sm">
                {notice}
              </Text>
            )}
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
