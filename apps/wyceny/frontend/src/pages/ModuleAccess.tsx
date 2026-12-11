// Werkora: kto ma dostęp do których modułów (Czas pracy, Projektowanie) – właściciel i administrator.
// Rolę w Wycenach ustawia się na karcie „Użytkownicy” (rola w firmie); tu tylko pozostałe moduły.
import { Badge, Select, Stack, Table, Text } from '@mantine/core'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { api, notifyError, notifyOk } from '../api'

type Members = {
  modules: string[]
  module_roles: Record<string, string[]>
  members: { user_id: number; name: string; email: string; tenant_role: string; active: boolean; modules: Record<string, string> }[]
}

export const MODULE_NAME: Record<string, string> = { TIME: 'Czas pracy', ESTIMATE: 'Wyceny', PROJECTS: 'Projektowanie' }
export const MODULE_ROLE_LABEL: Record<string, string> = {
  admin: 'Administrator',
  manager: 'Kierownik',
  employee: 'Pracownik',
  accountant: 'Księgowość',
  designer: 'Projektant',
  viewer: 'Podgląd',
  owner: 'Właściciel',
  estimator: 'Kosztorysant',
}

export default function ModuleAccess() {
  const qc = useQueryClient()
  const { data } = useQuery<Members>({ queryKey: ['platform-members'], queryFn: () => api('/platform/members') })
  if (!data) return null
  const editable = data.modules.filter((m) => m in data.module_roles)
  if (editable.length === 0)
    return <Text c="dimmed">Firma ma tylko moduł Wyceny – dostęp ustawiasz rolą na karcie „Użytkownicy”.</Text>

  async function setRole(userId: number, module: string, role: string | null) {
    try {
      await api(`/platform/members/${userId}/modules`, { method: 'PUT', body: { module, role } })
      notifyOk(role ? `Nadano dostęp: ${MODULE_NAME[module]}` : `Odebrano dostęp: ${MODULE_NAME[module]}`)
      qc.invalidateQueries({ queryKey: ['platform-members'] })
      qc.invalidateQueries({ queryKey: ['platform-me'] })
    } catch (e) {
      notifyError(e)
    }
  }

  return (
    <Stack>
      <Table>
        <Table.Thead>
          <Table.Tr>
            <Table.Th>Osoba</Table.Th>
            {data.modules.map((m) => (
              <Table.Th key={m}>{MODULE_NAME[m] ?? m}</Table.Th>
            ))}
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {data.members.map((u) => {
            const full = u.tenant_role === 'owner' || u.tenant_role === 'admin'
            return (
              <Table.Tr key={u.user_id}>
                <Table.Td>
                  <Text size="sm" fw={500}>{u.name}</Text>
                  <Text size="xs" c="dimmed">{u.email}</Text>
                </Table.Td>
                {data.modules.map((m) => {
                  const role = u.modules[m]
                  if (full || !(m in data.module_roles))
                    return (
                      <Table.Td key={m}>
                        {role ? <Badge variant="light">{MODULE_ROLE_LABEL[role] ?? role}</Badge> : <Text size="sm" c="dimmed">brak</Text>}
                      </Table.Td>
                    )
                  return (
                    <Table.Td key={m}>
                      <Select
                        size="xs"
                        aria-label={`${MODULE_NAME[m]} – ${u.name}`}
                        data={[{ value: '', label: 'Brak dostępu' }, ...data.module_roles[m].map((r) => ({ value: r, label: MODULE_ROLE_LABEL[r] ?? r }))]}
                        value={role ?? ''}
                        onChange={(v) => setRole(u.user_id, m, v || null)}
                        allowDeselect={false}
                        disabled={!u.active}
                      />
                    </Table.Td>
                  )
                })}
              </Table.Tr>
            )
          })}
        </Table.Tbody>
      </Table>
      <Text size="xs" c="dimmed">
        Właściciel i administrator firmy mają pełny dostęp do wszystkich modułów. Osoba bez Wycen (np. monter) dostaje
        rolę „Bez dostępu do Wycen” na karcie „Użytkownicy”, a tutaj rolę w Czasie pracy.
      </Text>
    </Stack>
  )
}
