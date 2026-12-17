import { Alert, Badge, Button, Center, Code, Group, Image, Paper, PasswordInput, PinInput, SimpleGrid, Stack, Switch, Table, Text, TextInput, Title } from '@mantine/core'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api, fmtDateTime, logout, notifyError, notifyOk } from '../api'

// Logowanie dwuskładnikowe (etap 7a, E7-07). Serwer wymusza MFA dla Właściciela i Administratora
// (oraz wszystkich w firmie z włączonym wymogiem) – ten plik to tylko interfejs.

function downloadText(name: string, text: string) {
  const url = URL.createObjectURL(new Blob([text], { type: 'text/plain;charset=utf-8' }))
  const a = document.createElement('a')
  a.href = url
  a.download = name
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 2000)
}

export function RecoveryCodes({ codes }: { codes: string[] }) {
  return (
    <Stack gap="xs">
      <Alert color="yellow" title="Zapisz kody zapasowe">
        Każdy kod działa jeden raz – gdy zgubisz telefon. Pokazujemy je tylko teraz. Zapisz je w menedżerze haseł albo
        wydrukuj i schowaj.
      </Alert>
      <SimpleGrid cols={2} spacing={4} data-testid="recovery-codes">
        {codes.map((c) => (
          <Code key={c} fz="md">
            {c}
          </Code>
        ))}
      </SimpleGrid>
      <Group>
        <Button variant="light" size="xs" onClick={() => downloadText('wyceny-kody-zapasowe.txt', codes.join('\n') + '\n')}>
          Pobierz jako plik
        </Button>
        <Button variant="light" size="xs" onClick={() => navigator.clipboard?.writeText(codes.join('\n')).then(() => notifyOk('Skopiowano'))}>
          Kopiuj
        </Button>
      </Group>
    </Stack>
  )
}

/** Kreator: hasło → kod QR z aplikacji → kody zapasowe. */
export function MfaSetupWizard({ onDone }: { onDone: () => void }) {
  const [password, setPassword] = useState('')
  const [setup, setSetup] = useState<{ secret: string; qr: string } | null>(null)
  const [code, setCode] = useState('')
  const [codes, setCodes] = useState<string[] | null>(null)
  const [loading, setLoading] = useState(false)

  async function start() {
    setLoading(true)
    try {
      setSetup(await api('/auth/mfa/setup', { body: { password } }))
      setPassword('')
    } catch (e) {
      notifyError(e)
    } finally {
      setLoading(false)
    }
  }
  async function confirm() {
    setLoading(true)
    try {
      const r = await api('/auth/mfa/enable', { body: { code } })
      setCodes(r.recovery_codes)
    } catch (e) {
      notifyError(e)
      setCode('')
    } finally {
      setLoading(false)
    }
  }

  if (codes)
    return (
      <Stack>
        <RecoveryCodes codes={codes} />
        <Button onClick={onDone}>Zapisałem kody – gotowe</Button>
      </Stack>
    )
  if (setup)
    return (
      <Stack>
        <Text size="sm">
          1. Zainstaluj w telefonie aplikację do kodów (np. Google Authenticator, Microsoft Authenticator, Aegis) i zeskanuj kod:
        </Text>
        <Center>
          <Image src={setup.qr} w={200} h={200} alt="Kod QR do aplikacji uwierzytelniającej" />
        </Center>
        <Text size="xs" c="dimmed">
          Nie możesz zeskanować? Wpisz ręcznie klucz: <Code>{setup.secret.match(/.{1,4}/g)?.join(' ')}</Code>
        </Text>
        <Text size="sm">2. Wpisz 6-cyfrowy kod pokazany w aplikacji:</Text>
        <Group>
          <PinInput length={6} type="number" oneTimeCode value={code} onChange={setCode} aria-label="Kod z aplikacji" />
          <Button onClick={confirm} loading={loading} disabled={code.length !== 6}>
            Włącz
          </Button>
        </Group>
      </Stack>
    )
  return (
    <Stack maw={420}>
      <PasswordInput label="Potwierdź hasłem" value={password} onChange={(e) => setPassword(e.currentTarget.value)} />
      <Button w="fit-content" onClick={start} loading={loading} disabled={!password}>
        Rozpocznij konfigurację
      </Button>
    </Stack>
  )
}

/** Pełny ekran: rola wymaga MFA, a konto go nie ma – serwer odrzuca wszystko inne. */
export function ForceMfaSetup() {
  const qc = useQueryClient()
  return (
    <Center mih="100vh" p="md">
      <Paper withBorder p="xl" radius="md" w={520} maw="100%">
        <Stack>
          <Title order={3}>Włącz logowanie dwuskładnikowe</Title>
          <Text size="sm" c="dimmed">
            Twoja rola w firmie (lub ustawienie firmy) wymaga, aby oprócz hasła podawać kod z aplikacji w telefonie. To
            chroni dane firmy i klientów, gdy hasło wycieknie.
          </Text>
          <MfaSetupWizard onDone={() => qc.invalidateQueries()} />
          <Button
            variant="subtle"
            onClick={async () => {
              await logout()
              qc.clear()
              window.location.href = '/login'
            }}
          >
            Wyloguj
          </Button>
        </Stack>
      </Paper>
    </Center>
  )
}

/** Drugi krok logowania (po haśle). */
export function MfaLoginStep({ onDone, onCancel }: { onDone: () => void; onCancel: () => void }) {
  const [code, setCode] = useState('')
  const [recovery, setRecovery] = useState<string | null>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  async function submit(e?: React.FormEvent) {
    e?.preventDefault()
    setLoading(true)
    setError('')
    try {
      const r = await api('/auth/mfa/verify', { body: recovery !== null ? { recovery_code: recovery } : { code } })
      if (r.recovery_codes_left !== undefined && recovery !== null)
        notifyOk(`Użyto kodu zapasowego. Pozostało: ${r.recovery_codes_left}. Wygeneruj nowe w „Moje konto”.`)
      onDone()
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
      setCode('')
    } finally {
      setLoading(false)
    }
  }

  return (
    <form onSubmit={submit}>
      <Stack>
        <Text size="sm">{recovery !== null ? 'Wpisz jeden z kodów zapasowych:' : 'Wpisz 6-cyfrowy kod z aplikacji w telefonie:'}</Text>
        {recovery !== null ? (
          <TextInput value={recovery} onChange={(e) => setRecovery(e.currentTarget.value)} placeholder="xxxxx-xxxxx" autoFocus aria-label="Kod zapasowy" />
        ) : (
          <Center>
            <PinInput length={6} type="number" oneTimeCode autoFocus value={code} onChange={setCode} onComplete={() => undefined} aria-label="Kod z aplikacji" />
          </Center>
        )}
        {error && (
          <Text c="red" size="sm">
            {error}
          </Text>
        )}
        <Button type="submit" loading={loading} disabled={recovery !== null ? !recovery.trim() : code.length !== 6}>
          Potwierdź
        </Button>
        <Group justify="space-between">
          <Button variant="subtle" size="xs" onClick={() => setRecovery(recovery === null ? '' : null)}>
            {recovery === null ? 'Nie mam telefonu – użyj kodu zapasowego' : 'Użyj kodu z aplikacji'}
          </Button>
          <Button variant="subtle" size="xs" color="gray" onClick={onCancel}>
            Anuluj
          </Button>
        </Group>
      </Stack>
    </form>
  )
}

const ACTION: Record<string, string> = {
  login: 'Zalogowanie',
  login_failed: 'Nieudane logowanie (hasło)',
  login_password_ok: 'Hasło poprawne, oczekiwanie na kod',
  mfa_failed: 'Błędny kod drugiego składnika',
  mfa_enabled: 'Włączenie logowania dwuskładnikowego',
  mfa_disabled: 'Wyłączenie logowania dwuskładnikowego',
  mfa_reset: 'Reset logowania dwuskładnikowego',
  mfa_recovery_code_used: 'Użycie kodu zapasowego',
  change_password: 'Zmiana hasła',
  logout_all: 'Wylogowanie ze wszystkich urządzeń',
}

/** Sekcja „Moje konto”: stan MFA, włączenie/wyłączenie, nowe kody, ostatnie logowania. */
export function MfaPanel() {
  const qc = useQueryClient()
  const st = useQuery({ queryKey: ['mfa'], queryFn: () => api('/auth/mfa') })
  const logins = useQuery({ queryKey: ['logins'], queryFn: () => api('/auth/logins') })
  const [wizard, setWizard] = useState(false)
  const [f, setF] = useState({ password: '', code: '' })
  const [codes, setCodes] = useState<string[] | null>(null)
  const refresh = () => qc.invalidateQueries({ queryKey: ['mfa'] })
  const s = st.data
  return (
    <Stack>
      <Title order={5} mt="lg">
        Logowanie dwuskładnikowe{' '}
        {s && (s.enabled ? <Badge color="teal">włączone</Badge> : <Badge color="gray">wyłączone</Badge>)}{' '}
        {s?.required && <Badge color="amber">wymagane dla Twojej roli</Badge>}
      </Title>
      {s && !s.enabled && !wizard && (
        <>
          <Text size="sm" c="dimmed">
            Oprócz hasła logowanie będzie wymagać kodu z aplikacji w telefonie.
          </Text>
          <Button w="fit-content" onClick={() => setWizard(true)}>
            Włącz
          </Button>
        </>
      )}
      {wizard && (
        <MfaSetupWizard
          onDone={() => {
            setWizard(false)
            refresh()
          }}
        />
      )}
      {s?.enabled && (
        <Stack maw={420} gap="xs">
          <Text size="sm">Pozostało kodów zapasowych: {s.recovery_codes_left}</Text>
          <TextInput label="Kod z aplikacji" value={f.code} onChange={(e) => setF({ ...f, code: e.currentTarget.value })} />
          <Group>
            <Button
              variant="light"
              disabled={!f.code}
              onClick={async () => {
                try {
                  const r = await api('/auth/mfa/recovery-codes', { body: { code: f.code } })
                  setCodes(r.recovery_codes)
                  setF({ password: '', code: '' })
                  refresh()
                } catch (e) {
                  notifyError(e)
                }
              }}
            >
              Nowe kody zapasowe
            </Button>
          </Group>
          {codes && <RecoveryCodes codes={codes} />}
          {!s.required && (
            <>
              <PasswordInput label="Hasło (do wyłączenia)" value={f.password} onChange={(e) => setF({ ...f, password: e.currentTarget.value })} />
              <Button
                w="fit-content"
                color="red"
                variant="light"
                disabled={!f.code || !f.password}
                onClick={async () => {
                  try {
                    await api('/auth/mfa/disable', { body: f })
                    notifyOk('Logowanie dwuskładnikowe wyłączone')
                    setF({ password: '', code: '' })
                    refresh()
                  } catch (e) {
                    notifyError(e)
                  }
                }}
              >
                Wyłącz
              </Button>
            </>
          )}
        </Stack>
      )}
      <Title order={5} mt="lg">
        Ostatnie logowania
      </Title>
      <Text size="sm" c="dimmed">
        Jeśli widzisz logowanie, którego nie rozpoznajesz – zmień hasło i użyj „Wyloguj wszędzie”.
      </Text>
      <div className="table-scroll">
        <Table fz="sm">
          <Table.Thead>
            <Table.Tr>
              <Table.Th>Kiedy</Table.Th>
              <Table.Th>Zdarzenie</Table.Th>
              <Table.Th>Adres IP</Table.Th>
              <Table.Th>Przeglądarka</Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {(logins.data ?? []).map((e: any, i: number) => (
              <Table.Tr key={i}>
                <Table.Td>{fmtDateTime(e.ts)}</Table.Td>
                <Table.Td>{ACTION[e.action] ?? e.action}</Table.Td>
                <Table.Td>{e.ip || '–'}</Table.Td>
                <Table.Td>
                  <Text size="xs" lineClamp={1} maw={320}>
                    {e.user_agent || '–'}
                  </Text>
                </Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      </div>
    </Stack>
  )
}

/** Właściciel: wymóg MFA dla całej firmy i reset dla członków (zgubiony telefon). */
export function TenantSecurity() {
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ['tenant-security'], queryFn: () => api('/tenant/security') })
  const ROLE: Record<string, string> = { owner: 'Właściciel', admin: 'Administrator', estimator: 'Kosztorysant', employee: 'Pracownik', monter: 'Monter' }
  if (!q.data) return null
  return (
    <Stack>
      <Title order={5}>Logowanie dwuskładnikowe w firmie</Title>
      <Text size="sm" c="dimmed">
        Właściciel i Administrator zawsze logują się z kodem z telefonu. Możesz wymagać tego od wszystkich osób w firmie.
      </Text>
      <Switch
        label="Wymagaj od wszystkich członków firmy"
        checked={q.data.require_mfa}
        onChange={async (e) => {
          try {
            await api('/tenant/security', { method: 'PUT', body: { require_mfa: e.currentTarget.checked } })
            qc.invalidateQueries({ queryKey: ['tenant-security'] })
          } catch (err) {
            notifyError(err)
          }
        }}
      />
      <Table fz="sm" maw={640}>
        <Table.Thead>
          <Table.Tr>
            <Table.Th>Osoba</Table.Th>
            <Table.Th>Rola</Table.Th>
            <Table.Th>Logowanie dwuskładnikowe</Table.Th>
            <Table.Th />
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {q.data.members.map((m: any) => (
            <Table.Tr key={m.user_id}>
              <Table.Td>{m.name}</Table.Td>
              <Table.Td>{ROLE[m.role] ?? m.role}</Table.Td>
              <Table.Td>{m.mfa_enabled ? <Badge color="teal">włączone</Badge> : <Badge color="gray">wyłączone</Badge>}</Table.Td>
              <Table.Td>
                {m.mfa_enabled && m.role !== 'owner' && (
                  <Button
                    size="xs"
                    variant="subtle"
                    color="red"
                    onClick={async () => {
                      if (!window.confirm(`Zresetować logowanie dwuskładnikowe osoby ${m.name}? Sprawdź najpierw jej tożsamość (np. telefonicznie).`)) return
                      try {
                        await api(`/tenant/members/${m.user_id}/mfa-reset`, { method: 'POST' })
                        notifyOk('Zresetowano – osoba skonfiguruje kod przy następnym logowaniu')
                        qc.invalidateQueries({ queryKey: ['tenant-security'] })
                      } catch (err) {
                        notifyError(err)
                      }
                    }}
                  >
                    Resetuj (zgubiony telefon)
                  </Button>
                )}
              </Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </Stack>
  )
}

/** Aktywne sesje własnego konta (etap 7a, ASVS 7.5.2): zakończenie wybranej po podaniu hasła. */
export function ActiveSessions() {
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ['sessions'], queryFn: () => api('/auth/sessions') })
  const [ending, setEnding] = useState<number | null>(null)
  const [password, setPassword] = useState('')
  const end = async () => {
    try {
      await api(`/auth/sessions/${ending}/end`, { method: 'POST', body: JSON.stringify({ password }) })
      notifyOk('Sesja zakończona')
      setEnding(null)
      setPassword('')
      qc.invalidateQueries({ queryKey: ['sessions'] })
    } catch (e) {
      notifyError(e)
    }
  }
  return (
    <Paper withBorder p="md">
      <Title order={5}>Aktywne sesje</Title>
      <Text size="sm" c="dimmed" mb="xs">
        Urządzenia, na których jesteś zalogowany. Sesja wygasa po 12 godzinach albo po 2 godzinach bezczynności.
      </Text>
      <div className="table-scroll">
        <Table fz="sm">
          <Table.Thead>
            <Table.Tr>
              <Table.Th>Od</Table.Th>
              <Table.Th>Ostatnio aktywna</Table.Th>
              <Table.Th>Przeglądarka</Table.Th>
              <Table.Th />
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {(q.data ?? []).map((s: any) => (
              <Table.Tr key={s.id}>
                <Table.Td>{fmtDateTime(s.created_at)}</Table.Td>
                <Table.Td>{fmtDateTime(s.last_seen_at)}</Table.Td>
                <Table.Td>
                  <Text size="xs" lineClamp={1} maw={320}>
                    {s.user_agent || '–'}
                  </Text>
                </Table.Td>
                <Table.Td>
                  {s.current ? (
                    <Badge variant="light">ta przeglądarka</Badge>
                  ) : (
                    <Button size="xs" variant="subtle" color="red" onClick={() => setEnding(s.id)}>
                      Zakończ
                    </Button>
                  )}
                </Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      </div>
      {ending !== null && (
        <Group mt="sm" align="end">
          <PasswordInput label="Potwierdź hasłem" value={password} onChange={(e) => setPassword(e.currentTarget.value)} w={260} />
          <Button color="red" onClick={end} disabled={!password}>
            Zakończ sesję
          </Button>
          <Button variant="default" onClick={() => setEnding(null)}>
            Anuluj
          </Button>
        </Group>
      )}
    </Paper>
  )
}
