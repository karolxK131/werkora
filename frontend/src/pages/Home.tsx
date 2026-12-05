import { Card, Stack, Text, Title } from '@mantine/core'
import { ROLE_LABELS } from '../api'
import { useMe } from '../useMe'

// Panel startowy. Karta czasu (etap 4) i dashboard administratora (etap 8) zastąpią ten ekran.
export default function Home() {
  const { data: me } = useMe()
  if (!me) return null
  return (
    <Stack>
      <Title order={2}>Dzień dobry, {me.name}</Title>
      <Card withBorder>
        <Text>
          {me.company_name} · {ROLE_LABELS[me.role]}
        </Text>
        <Text c="dimmed" size="sm" mt="xs">
          Tygodniowa karta czasu pracy pojawi się tutaj w kolejnym etapie.
        </Text>
      </Card>
    </Stack>
  )
}
