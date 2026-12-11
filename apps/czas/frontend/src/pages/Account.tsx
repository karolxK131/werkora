import { Button, Card, Stack, Text, Title } from '@mantine/core'
import { useQueryClient } from '@tanstack/react-query'
import { api, clearSession, notifyError, ROLE_LABELS } from '../api'
import { MyDocuments } from '../components/Documents'
import PasswordChangeForm from '../components/PasswordChangeForm'
import { useMe } from '../useMe'
import { TONE } from '../theme'

export default function Account() {
  const { data: me } = useMe()
  const qc = useQueryClient()
  if (!me) return null
  return (
    <Stack maw={480}>
      <Title order={2}>Moje konto</Title>
      <Card withBorder>
        <Text fw={500}>{me.name}</Text>
        <Text size="sm" c="dimmed">
          {me.email} · {ROLE_LABELS[me.role]}
        </Text>
      </Card>
      {me.employee_id && <MyDocuments />}
      {me.werkora ? (
        <Card withBorder>
          <Title order={4} mb="xs">
            Konto Werkora
          </Title>
          <Text size="sm">
            Logujesz się wspólnym kontem Werkora (Czas pracy, Wyceny, Projektowanie). Hasło i weryfikację dwuetapową
            ustawia się w koncie Werkora, nie w module Czas pracy.
          </Text>
        </Card>
      ) : (
        <Card withBorder>
          <Title order={4} mb="sm">
            Zmiana hasła
          </Title>
          <PasswordChangeForm />
        </Card>
      )}
      {!me.werkora && <Button
        variant="light"
        color={TONE.danger}
        onClick={async () => {
          try {
            await api('/auth/logout-all', { method: 'POST' })
            clearSession()
            qc.clear()
            window.location.href = '/login'
          } catch (e) {
            notifyError(e)
          }
        }}
      >
        Wyloguj ze wszystkich urządzeń
      </Button>}
    </Stack>
  )
}
