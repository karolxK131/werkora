import { Badge, Button, Card, Group, Modal, SegmentedControl, SimpleGrid, Stack, Table, Text, TextInput, Title } from '@mantine/core'
import { useMediaQuery } from '@mantine/hooks'
import { IconPlus, IconSearch } from '@tabler/icons-react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, CONTRACT_LABELS, type Employee, type EmployeeListItem, fmtFte, isoToday, notifyError, STATUS_LABELS } from '../api'
import EmailDuplicateWarning from '../components/EmailDuplicateWarning'
import TermsFields from '../components/TermsFields'
import { emptyTerms, termsBody } from '../terms'
import { can, useMe } from '../useMe'

function NewEmployee({ onClose }: { onClose: () => void }) {
  const qc = useQueryClient()
  const nav = useNavigate()
  const [p, setP] = useState({ first_name: '', last_name: '', email: '', phone: '', employee_no: '' })
  const [terms, setTerms] = useState(emptyTerms(isoToday()))
  const create = useMutation({
    mutationFn: () =>
      api<Employee>('/employees', {
        body: {
          ...p,
          email: p.email || null,
          phone: p.phone || null,
          employee_no: p.employee_no || null,
          cooperation_start: terms.valid_from,
          terms: termsBody(terms),
        },
      }),
    onSuccess: (e) => {
      qc.invalidateQueries({ queryKey: ['employees'] })
      onClose()
      nav(`/pracownicy/${e.id}`)
    },
    onError: notifyError,
  })
  return (
    <Modal opened onClose={onClose} title="Nowy pracownik" size="lg">
      <form
        onSubmit={(e) => {
          e.preventDefault()
          create.mutate()
        }}
      >
        <Stack>
          <SimpleGrid cols={{ base: 1, sm: 2 }}>
            <TextInput label="Imię" required value={p.first_name} onChange={(e) => setP({ ...p, first_name: e.currentTarget.value })} />
            <TextInput label="Nazwisko" required value={p.last_name} onChange={(e) => setP({ ...p, last_name: e.currentTarget.value })} />
            <TextInput label="E-mail służbowy" type="email" value={p.email} onChange={(e) => setP({ ...p, email: e.currentTarget.value })} />
            <TextInput label="Telefon" type="tel" value={p.phone} onChange={(e) => setP({ ...p, phone: e.currentTarget.value })} />
            <TextInput label="Numer ewidencyjny" value={p.employee_no} onChange={(e) => setP({ ...p, employee_no: e.currentTarget.value })} />
          </SimpleGrid>
          <EmailDuplicateWarning email={p.email} />
          <Title order={5}>Warunki współpracy</Title>
          <TermsFields value={terms} onChange={setTerms} dateLabel="Początek współpracy" />
          <Button type="submit" loading={create.isPending}>
            Dodaj pracownika
          </Button>
        </Stack>
      </form>
    </Modal>
  )
}

export default function Employees() {
  const { data: me } = useMe()
  const nav = useNavigate()
  const mobile = useMediaQuery('(max-width: 48em)')
  const [status, setStatus] = useState('active')
  const [q, setQ] = useState('')
  const [adding, setAdding] = useState(false)
  const list = useQuery({
    queryKey: ['employees', status, q],
    queryFn: () =>
      api<EmployeeListItem[]>(`/employees?${new URLSearchParams({ ...(status !== 'all' && { status }), ...(q && { q }) })}`),
  })
  const contract = (e: EmployeeListItem) =>
    e.contract_type ? `${CONTRACT_LABELS[e.contract_type]}${e.contract_type === 'UOP' ? `, ${fmtFte(e.fte)}` : ''}` : '–'

  return (
    <Stack>
      <Group justify="space-between">
        <Title order={2}>Pracownicy</Title>
        {can(me, 'employee.manage') && (
          <Button leftSection={<IconPlus size={16} />} onClick={() => setAdding(true)}>
            Dodaj
          </Button>
        )}
      </Group>
      <Group>
        <TextInput
          placeholder="Szukaj"
          leftSection={<IconSearch size={16} />}
          value={q}
          onChange={(e) => setQ(e.currentTarget.value)}
          style={{ flex: 1, minWidth: 200 }}
        />
        <SegmentedControl
          value={status}
          onChange={setStatus}
          data={[
            { value: 'active', label: 'Aktywni' },
            { value: 'planned', label: 'Przyszli' },
            { value: 'ended', label: 'Zakończeni' },
            { value: 'all', label: 'Wszyscy' },
          ]}
        />
      </Group>
      {list.data?.length === 0 && <Text c="dimmed">Brak pracowników do wyświetlenia.</Text>}
      {mobile ? (
        <Stack>
          {list.data?.map((e) => (
            <Card key={e.id} withBorder onClick={() => nav(`/pracownicy/${e.id}`)} style={{ cursor: 'pointer' }}>
              <Group justify="space-between" wrap="nowrap">
                <Text fw={500}>
                  {e.last_name} {e.first_name}
                </Text>
                <Badge color={STATUS_LABELS[e.status].color} variant="light">
                  {STATUS_LABELS[e.status].label}
                </Badge>
              </Group>
              <Text size="sm" c="dimmed">
                {[e.position, e.team].filter(Boolean).join(' · ') || contract(e)}
              </Text>
            </Card>
          ))}
        </Stack>
      ) : (
        <Table striped highlightOnHover>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>Nazwisko i imię</Table.Th>
              <Table.Th>Stanowisko</Table.Th>
              <Table.Th>Zespół</Table.Th>
              <Table.Th>Umowa</Table.Th>
              <Table.Th>Status</Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {list.data?.map((e) => (
              <Table.Tr key={e.id} onClick={() => nav(`/pracownicy/${e.id}`)} style={{ cursor: 'pointer' }}>
                <Table.Td>
                  {e.last_name} {e.first_name}
                </Table.Td>
                <Table.Td>{e.position ?? '–'}</Table.Td>
                <Table.Td>{e.team ?? '–'}</Table.Td>
                <Table.Td>{contract(e)}</Table.Td>
                <Table.Td>
                  <Badge color={STATUS_LABELS[e.status].color} variant="light">
                    {STATUS_LABELS[e.status].label}
                  </Badge>
                </Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      )}
      {adding && <NewEmployee onClose={() => setAdding(false)} />}
    </Stack>
  )
}
