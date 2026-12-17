import { Badge, Button, Card, Group, Stack, Table, Text, TextInput, Title } from '@mantine/core'
import { IconDownload, IconSearch } from '@tabler/icons-react'
import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useCanSeeCosts } from '../App'
import { STATUS, api, download, fmtDate, fmtMoney, notifyError } from '../api'

/** Archiwum ofert wszystkich projektów firmy (najnowsze na górze). Wystawia się je w edytorze wyceny. */
export default function Offers() {
  const nav = useNavigate()
  const [q, setQ] = useState('')
  const { data = [], isLoading } = useQuery({ queryKey: ['offers', 'all'], queryFn: () => api('/offers?limit=500') })
  const needle = q.trim().toLowerCase()
  const rows = (data as any[]).filter(
    (o) => !needle || [o.number, o.project_name, o.project_number].some((v) => String(v ?? '').toLowerCase().includes(needle)),
  )

  const costs = useCanSeeCosts()
  return (
    <Stack>
      <Group justify="space-between">
        <div>
          <Title order={2}>Oferty</Title>
          <Text size="sm" c="dimmed">
            Wszystkie wystawione oferty. Nową ofertę wystawisz w projekcie przyciskiem „Wystaw ofertę”.
          </Text>
        </div>
      </Group>
      <Card withBorder className="sticky-card">
        <TextInput
          placeholder="Szukaj po numerze oferty lub projekcie"
          leftSection={<IconSearch size={16} />}
          value={q}
          onChange={(e) => setQ(e.currentTarget.value)}
          mb="sm"
        />
        <div className="table-scroll sticky-ok">
          <Table stickyHeader stickyHeaderOffset="var(--app-shell-header-offset, 56px)">
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Numer</Table.Th>
                <Table.Th>Projekt</Table.Th>
                <Table.Th className="hide-mobile">Status projektu</Table.Th>
                <Table.Th className="hide-mobile">Rodzaj</Table.Th>
                <Table.Th>Wystawiona</Table.Th>
                <Table.Th className="hide-mobile">Ważna do</Table.Th>
                {costs && <Table.Th className="num">Netto</Table.Th>}
                {costs && <Table.Th className="num hide-mobile">Brutto</Table.Th>}
                <Table.Th />
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {rows.map((o) => (
                <Table.Tr key={o.id} className="clickable" onClick={() => nav(`/projekty/${o.project_id}`)}>
                  <Table.Td style={{ whiteSpace: 'nowrap' }}>
                    {o.number}{' '}
                    {o.superseded && (
                      <Badge size="xs" color="gray" title="Dla tego zlecenia wystawiono nowszą ofertę – ta nie jest już aktualna">
                        zastąpiona
                      </Badge>
                    )}{' '}
                    {o.project_in_trash && (
                      <Badge size="xs" color="red" title="Zlecenie jest w koszu – oferta nie liczy się w panelu">
                        zlecenie w koszu
                      </Badge>
                    )}{' '}
                    {o.reconstructed && (
                      <Badge size="xs" color="orange" title="Plik odtworzony z zapisanej wersji, nie oryginał wysłany klientowi">
                        odtworzona
                      </Badge>
                    )}
                  </Table.Td>
                  <Table.Td>
                    <Text size="sm">{o.project_name}</Text>
                    <Text size="xs" c="dimmed">
                      {o.project_number}
                    </Text>
                  </Table.Td>
                  <Table.Td className="hide-mobile">
                    {STATUS[o.project_status] && <Badge color={STATUS[o.project_status].color}>{STATUS[o.project_status].label}</Badge>}
                  </Table.Td>
                  <Table.Td className="hide-mobile">
                    {o.kind === 'detailed' ? 'szczegółowa' : 'uproszczona'} ({o.language})
                  </Table.Td>
                  <Table.Td>{fmtDate(o.issued_at)}</Table.Td>
                  <Table.Td className="hide-mobile">{fmtDate(o.valid_until)}</Table.Td>
                  {costs && <Table.Td className="num">{fmtMoney(o.net, o.currency)}</Table.Td>}
                  {costs && <Table.Td className="num hide-mobile">{fmtMoney(o.gross, o.currency)}</Table.Td>}
                  <Table.Td>
                    <Button
                      size="xs"
                      variant="subtle"
                      leftSection={<IconDownload size={14} />}
                      onClick={(e) => {
                        e.stopPropagation()
                        download(`/offers/${o.id}/pdf`).catch(notifyError)
                      }}
                    >
                      PDF
                    </Button>
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </div>
        {!isLoading && rows.length === 0 && (
          <Text c="dimmed" ta="center" py="lg">
            {data.length ? 'Nic nie znaleziono' : 'Nie wystawiono jeszcze żadnej oferty'}
          </Text>
        )}
      </Card>
    </Stack>
  )
}
