import { Button, Center, Paper, Stack, Text, Title } from '@mantine/core'
import { useQueryClient } from '@tanstack/react-query'
import { logout } from '../api'
import PasswordChangeForm from './PasswordChangeForm'

// Hasło startowe lub ustawione przez administratora: do czasu zmiany serwer odrzuca inne operacje (403).
export default function ForcePasswordChange({ email }: { email: string }) {
  const qc = useQueryClient()
  return (
    <Center mih="100dvh" p="md">
      <Paper withBorder p="xl" w={420} maw="100%">
        <Stack>
          <Title order={3}>Ustaw własne hasło</Title>
          <Text size="sm" c="dimmed">
            Konto {email} używa hasła startowego. Przed dalszą pracą ustaw własne hasło.
          </Text>
          <PasswordChangeForm />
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
