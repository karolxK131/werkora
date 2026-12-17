import { Alert, Badge, Button, Card, Code, Group, Menu, Modal, Select, Stack, Table, Text, TextInput, Title } from '@mantine/core'
import { useMediaQuery } from '@mantine/hooks'
import { IconDots, IconPlus } from '@tabler/icons-react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api, fmtDateTime, notifyError, notifyOk, ROLE_LABELS, type Role, type User } from '../api'
import { useMe } from '../useMe'
import { Link } from 'react-router-dom'
import { WERKORA, addPersonUrl } from '../werkora/mode'
import { usePlatformAdmin, usePlatformMembers } from '../werkora/usePlatform'

// rola w Czasie pracy z platformy (Werkora) → rola Czasu pracy
const TIME_ROLE: Record<string, Role> = { owner: 'OWNER', admin: 'ADMIN', manager: 'MANAGER', employee: 'EMPLOYEE', accountant: 'ACCOUNTANT' }

const ASSIGNABLE: Role[] = ['ADMIN', 'MANAGER', 'EMPLOYEE', 'ACCOUNTANT']
const roleOptions = ASSIGNABLE.map((r) => ({ value: r, label: ROLE_LABELS[r] }))

function InitialPassword({ email, password, onClose }: { email: string; password: string; onClose: () => void }) {
  return (
    <Modal opened onClose={onClose} title="Hasło startowe">
      <Stack>
        <Text size="sm">
          Przekaż hasło osobie <b>{email}</b> bezpiecznym kanałem. Jest pokazywane tylko raz, a przy pierwszym logowaniu
          trzeba je zmienić.
        </Text>
        <Code block fz="lg">
          {password}
        </Code>
        <Button onClick={onClose}>Zamknij</Button>
      </Stack>
    </Modal>
  )
}

export default function Users() {
  const qc = useQueryClient()
  const { data: me } = useMe()
  const mobile = useMediaQuery('(max-width: 48em)')
  const users = useQuery({ queryKey: ['users'], queryFn: () => api<User[]>('/users') })
  const platformAdmin = usePlatformAdmin()
  const members = usePlatformMembers(platformAdmin)
  // Werkora: osoby z rolą w Czasie pracy, które jeszcze tu nie weszły (konto Czasu powstaje przy pierwszym wejściu)
  const known = new Set((users.data ?? []).map((u) => u.email.toLowerCase()))
  const waiting = (members.data ?? []).filter((m) => m.active && m.modules.TIME && !known.has(m.email.toLowerCase()))
  const [creating, setCreating] = useState(false)
  const [form, setForm] = useState({ email: '', name: '', role: 'EMPLOYEE' })
  const [shown, setShown] = useState<{ email: string; password: string } | null>(null)

  const refresh = () => qc.invalidateQueries({ queryKey: ['users'] })
  const create = useMutation({
    mutationFn: () => api<{ user: User; initial_password: string }>('/users', { body: form }),
    onSuccess: (r) => {
      setCreating(false)
      setForm({ email: '', name: '', role: 'EMPLOYEE' })
      setShown({ email: r.user.email, password: r.initial_password })
      refresh()
    },
    onError: notifyError,
  })

  async function patch(u: User, body: Partial<User>) {
    try {
      await api(`/users/${u.id}`, { method: 'PATCH', body })
      notifyOk('Zapisano')
      refresh()
    } catch (e) {
      notifyError(e)
    }
  }

  async function reset(u: User) {
    try {
      const r = await api<{ initial_password: string }>(`/users/${u.id}/reset-password`, { method: 'POST' })
      setShown({ email: u.email, password: r.initial_password })
    } catch (e) {
      notifyError(e)
    }
  }

  async function transfer(u: User) {
    if (!window.confirm(`Przekazać rolę szefa osobie ${u.name}? Zostaniesz administratorem.`)) return
    try {
      await api(`/users/${u.id}/transfer-owner`, { method: 'POST' })
      qc.invalidateQueries()
    } catch (e) {
      notifyError(e)
    }
  }

  const actions = (u: User) =>
    WERKORA || u.role === 'OWNER' ? null : (
      <Menu position="bottom-end">
        <Menu.Target>
          <Button variant="subtle" size="compact-sm" aria-label={`Akcje: ${u.name}`}>
            <IconDots size={16} />
          </Button>
        </Menu.Target>
        <Menu.Dropdown>
          <Menu.Item onClick={() => reset(u)}>Nowe hasło startowe</Menu.Item>
          <Menu.Item onClick={() => patch(u, { active: !u.active })} disabled={u.id === me?.id}>
            {u.active ? 'Dezaktywuj' : 'Aktywuj'}
          </Menu.Item>
          {me?.role === 'OWNER' && u.active && <Menu.Item onClick={() => transfer(u)}>Przekaż rolę szefa</Menu.Item>}
        </Menu.Dropdown>
      </Menu>
    )

  const roleCell = (u: User) =>
    WERKORA || u.role === 'OWNER' || u.id === me?.id ? (
      <Badge variant="light">{ROLE_LABELS[u.role]}</Badge>
    ) : (
      <Select
        aria-label={`Rola: ${u.name}`}
        size="xs"
        w={170}
        allowDeselect={false}
        data={roleOptions}
        value={u.role}
        onChange={(v) => v && v !== u.role && patch(u, { role: v as Role })}
      />
    )

  const kartoteka = (u: User) =>
    u.employee_id ? (
      <Text size="sm" component={Link} to={`/pracownicy/${u.employee_id}`} c="werkora" td="underline">
        Kartoteka
      </Text>
    ) : u.role === 'OWNER' ? (
      <Text size="sm" c="dimmed">–</Text>
    ) : (
      <Text size="sm" c="dimmed" title="Załóż kartotekę z tym samym adresem e-mail albo powiąż ją w kartotece (Działania → Powiąż z kontem)">
        brak
      </Text>
    )

  return (
    <Stack>
      <Group justify="space-between">
        <Title order={2}>Użytkownicy</Title>
        {!WERKORA && (
          <Button leftSection={<IconPlus size={16} />} onClick={() => setCreating(true)}>
            Dodaj
          </Button>
        )}
        {WERKORA && platformAdmin && (
          <Group gap="xs">
            <Button variant="default" component="a" href="/ustawienia/uzytkownicy">
              Zmień role
            </Button>
            <Button leftSection={<IconPlus size={16} />} component="a" href={addPersonUrl()}>
              Dodaj osobę
            </Button>
          </Group>
        )}
      </Group>
      {WERKORA && (
        <Alert variant="light" color="werkora" title="Konta Werkora">
          Jedno konto działa we wszystkich modułach. Osoby i ich role ustawia {platformAdmin ? 'się' : 'właściciel lub administrator firmy'} na
          stronie Ustawienia → Użytkownicy i dostęp. Konto łączy się z kartoteką pracownika o tym samym adresie e-mail
          przy pierwszym wejściu do Czasu pracy.
        </Alert>
      )}
      <Alert variant="light">
        Stawki i koszty widzi wyłącznie szef. Zmiana roli lub dezaktywacja wylogowuje osobę ze wszystkich urządzeń.
      </Alert>
      {mobile ? (
        <Stack>
          {users.data?.map((u) => (
            <Card key={u.id} withBorder opacity={u.active ? 1 : 0.6}>
              <Group justify="space-between" wrap="nowrap">
                <div>
                  <Text fw={500}>{u.name}</Text>
                  <Text size="sm" c="dimmed">
                    {u.email}
                  </Text>
                </div>
                {actions(u)}
              </Group>
              <Group mt="xs">
                {roleCell(u)}
                {WERKORA && kartoteka(u)}
              </Group>
            </Card>
          ))}
          {waiting.map((m) => (
            <Card key={`p${m.user_id}`} withBorder opacity={0.75}>
              <Text fw={500}>{m.name}</Text>
              <Text size="sm" c="dimmed">
                {m.email}
              </Text>
              <Group mt="xs">
                <Badge variant="light">{ROLE_LABELS[TIME_ROLE[m.modules.TIME!] ?? 'EMPLOYEE']}</Badge>
                <Text size="sm" c="dimmed">
                  {m.pending ? 'Czeka na 1. logowanie' : 'Nie było jeszcze wejścia do Czasu pracy'}
                </Text>
              </Group>
            </Card>
          ))}
        </Stack>
      ) : (
        <Table.ScrollContainer minWidth={720}>
        <Table striped highlightOnHover>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>Imię i nazwisko</Table.Th>
              <Table.Th>E-mail</Table.Th>
              <Table.Th>Rola</Table.Th>
              <Table.Th>Status</Table.Th>
              {WERKORA && <Table.Th>Kartoteka</Table.Th>}
              <Table.Th>Ostatnie logowanie</Table.Th>
              <Table.Th />
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {users.data?.map((u) => (
              <Table.Tr key={u.id} opacity={u.active ? 1 : 0.6}>
                <Table.Td>{u.name}</Table.Td>
                <Table.Td>{u.email}</Table.Td>
                <Table.Td>{roleCell(u)}</Table.Td>
                <Table.Td>
                  {u.active ? (u.must_change_password ? 'Hasło startowe' : 'Aktywny') : 'Nieaktywny'}
                </Table.Td>
                {WERKORA && <Table.Td>{kartoteka(u)}</Table.Td>}
                <Table.Td>{fmtDateTime(u.last_login_at)}</Table.Td>
                <Table.Td>{actions(u)}</Table.Td>
              </Table.Tr>
            ))}
            {waiting.map((m) => (
              <Table.Tr key={`p${m.user_id}`} opacity={0.75}>
                <Table.Td>{m.name}</Table.Td>
                <Table.Td>{m.email}</Table.Td>
                <Table.Td>
                  <Badge variant="light">{ROLE_LABELS[TIME_ROLE[m.modules.TIME!] ?? 'EMPLOYEE']}</Badge>
                </Table.Td>
                <Table.Td>{m.pending ? 'Czeka na 1. logowanie' : 'Nie było jeszcze wejścia do Czasu pracy'}</Table.Td>
                <Table.Td>–</Table.Td>
                <Table.Td>–</Table.Td>
                <Table.Td />
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
        </Table.ScrollContainer>
      )}

      <Modal opened={creating} onClose={() => setCreating(false)} title="Nowy użytkownik">
        <form
          onSubmit={(e) => {
            e.preventDefault()
            create.mutate()
          }}
        >
          <Stack>
            <TextInput
              label="Imię i nazwisko"
              required
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.currentTarget.value })}
            />
            <TextInput
              label="E-mail"
              type="email"
              required
              value={form.email}
              onChange={(e) => setForm({ ...form, email: e.currentTarget.value })}
            />
            <Select
              label="Rola"
              allowDeselect={false}
              data={roleOptions}
              value={form.role}
              onChange={(v) => v && setForm({ ...form, role: v })}
            />
            <Button type="submit" loading={create.isPending}>
              Utwórz konto
            </Button>
          </Stack>
        </form>
      </Modal>
      {shown && <InitialPassword {...shown} onClose={() => setShown(null)} />}
    </Stack>
  )
}
