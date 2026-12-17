import { Alert, Button, Center, Divider, Paper, PasswordInput, Stack, Text, TextInput, Title } from '@mantine/core'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api, clearSession, download, fmtDateTime, logout, notifyError, notifyOk } from '../api'

// Dane firmy i konta (etap 7a, E7-04c/d). Decyzje (karencja, uprawnienia) – na serwerze.

/** Właściciel: pełny eksport i wniosek o usunięcie firmy (30 dni karencji). */
export function TenantDataPanel({ tenantName }: { tenantName: string }) {
  const [f, setF] = useState({ confirm_name: '', password: '' })
  const [open, setOpen] = useState(false)
  return (
    <Stack mt="xl">
      <Divider />
      <Title order={5}>Dane firmy</Title>
      <Text size="sm" c="dimmed">
        Pełny eksport: wszystkie dane firmy (JSON) i wszystkie wystawione dokumenty (PDF) w jednym pliku ZIP.
      </Text>
      <Button w="fit-content" variant="light" onClick={() => download('/tenant/export').catch(notifyError)}>
        Pobierz pełny eksport firmy
      </Button>
      <Button w="fit-content" variant="subtle" color="red" onClick={() => setOpen(!open)}>
        Usuń firmę…
      </Button>
      {open && (
        <Alert color="red" title="Usunięcie firmy">
          <Text size="sm">
            Po złożeniu wniosku wszyscy członkowie firmy od razu tracą dostęp. Przez 30 dni możesz wniosek cofnąć (zaloguj się
            ponownie). Potem wszystkie dane firmy – projekty, oferty, dokumenty, ustawienia, historia – zostaną trwale
            usunięte. Kopie zapasowe bazy wygasają w ciągu kolejnych 14 dni. Pobierz najpierw pełny eksport.
          </Text>
          <TextInput mt="xs" label={`Wpisz nazwę firmy: ${tenantName}`} value={f.confirm_name} onChange={(e) => setF({ ...f, confirm_name: e.currentTarget.value })} />
          <PasswordInput mt="xs" label="Twoje hasło" value={f.password} onChange={(e) => setF({ ...f, password: e.currentTarget.value })} />
          <Button
            mt="xs"
            color="red"
            disabled={f.confirm_name.trim() !== tenantName.trim() || !f.password}
            onClick={async () => {
              try {
                const r = await api('/tenant/deletion', { body: f })
                notifyOk(`Wniosek złożony. Dane zostaną usunięte po ${fmtDateTime(r.delete_after)}.`)
                clearSession()
                window.location.href = '/login'
              } catch (e) {
                notifyError(e)
              }
            }}
          >
            Złóż wniosek o usunięcie firmy
          </Button>
        </Alert>
      )}
    </Stack>
  )
}

/** Moje konto: usunięcie własnego konta. */
export function DeleteAccount() {
  const [password, setPassword] = useState('')
  const [open, setOpen] = useState(false)
  return (
    <Stack mt="lg" maw={420}>
      <Title order={5}>Usunięcie konta</Title>
      {!open ? (
        <Button w="fit-content" variant="subtle" color="red" onClick={() => setOpen(true)}>
          Usuń moje konto…
        </Button>
      ) : (
        <Alert color="red">
          <Text size="sm">
            Stracisz dostęp do wszystkich firm. Twoje imię i e-mail zostaną usunięte; w historii zmian pozostanie „Usunięty
            użytkownik”. Właściciel firmy musi ją najpierw przekazać innej osobie.
          </Text>
          <PasswordInput mt="xs" label="Hasło" value={password} onChange={(e) => setPassword(e.currentTarget.value)} />
          <Button
            mt="xs"
            color="red"
            disabled={!password}
            onClick={async () => {
              try {
                await api('/auth/account/delete', { body: { password } })
                clearSession()
                window.location.href = '/login'
              } catch (e) {
                notifyError(e)
              }
            }}
          >
            Usuń konto na stałe
          </Button>
        </Alert>
      )}
    </Stack>
  )
}

/** Konto bez aktywnej firmy (np. firma czeka na usunięcie): cofnięcie wniosku albo wylogowanie. */
export function NoTenant() {
  const qc = useQueryClient()
  const pending = useQuery({ queryKey: ['tenant-deletions'], queryFn: () => api('/tenant/deletions') })
  return (
    <Center mih="100vh" p="md">
      <Paper withBorder p="xl" radius="md" w={520} maw="100%">
        <Stack>
          <Title order={3}>Brak aktywnej firmy</Title>
          {(pending.data ?? []).length === 0 ? (
            <Text size="sm" c="dimmed">
              Twoje konto nie ma teraz dostępu do żadnej firmy – mogło zostać wyłączone przez właściciela lub administratora. Poproś ich o włączenie dostępu (Ustawienia → Użytkownicy i dostęp).
            </Text>
          ) : (
            (pending.data ?? []).map((t: any) => (
              <Alert key={t.tenant_id} color="red" title={t.name}>
                <Text size="sm">Firma czeka na usunięcie. Dane zostaną trwale usunięte po {fmtDateTime(t.delete_after)}.</Text>
                <Button
                  mt="xs"
                  onClick={async () => {
                    try {
                      await api('/tenant/deletion/cancel', { body: { tenant_id: t.tenant_id } })
                      notifyOk('Wniosek cofnięty – zaloguj się ponownie')
                      await logout()
                      qc.clear()
                      window.location.href = '/login'
                    } catch (e) {
                      notifyError(e)
                    }
                  }}
                >
                  Cofnij wniosek o usunięcie
                </Button>
              </Alert>
            ))
          )}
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
