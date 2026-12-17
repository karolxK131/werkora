import { BarChart, DonutChart } from '@mantine/charts'
import { Alert, Badge, ColorSwatch, Button, Card, Group, Loader, SimpleGrid, Stack, Table, Text, Title } from '@mantine/core'
import { IconPlus } from '@tabler/icons-react'
import { useQuery } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'
import { useCanEdit, useCanSeeCosts } from '../App'
import { STATUS, api, fmtDate, fmtMoney } from '../api'

function Kpi({ label, value, hint }: { label: string; value: string | number; hint?: string }) {
  return (
    <Card withBorder padding="md">
      <Text size="xs" c="dimmed" tt="uppercase" fw={600}>
        {label}
      </Text>
      <Text size="xl" fw={700} mt={4} style={{ fontVariantNumeric: 'tabular-nums' }}>
        {value}
      </Text>
      {hint && (
        <Text size="xs" c="dimmed">
          {hint}
        </Text>
      )}
    </Card>
  )
}

export default function Dashboard() {
  const nav = useNavigate()
  const costs = useCanSeeCosts()
  const canEdit = useCanEdit()
  const { data, isLoading } = useQuery({ queryKey: ['dashboard'], queryFn: () => api('/dashboard') })
  if (isLoading || !data) return <Loader />
  // Serwer liczy sumy tylko w walucie raportowej (H-03); projekty w innych walutach są pomijane i zliczane osobno.
  const cur = data.currency || 'PLN'
  const statusData = Object.entries(data.by_status as Record<string, number>).map(([k, v]) => ({
    name: STATUS[k]?.label || k,
    value: v,
    color: STATUS[k]?.chart || 'gray.5',
  }))

  return (
    <Stack>
      <Group justify="space-between">
        <Title order={2}>Panel główny</Title>
        {canEdit && (
          <Button leftSection={<IconPlus size={16} />} onClick={() => nav('/projekty?nowy=1')}>
            Nowa wycena
          </Button>
        )}
      </Group>
      {data.excluded_other_currency > 0 && (
        <Alert color="gray">
          Kwoty i liczniki obejmują tylko projekty w {cur}. Pominięto projekty w innej walucie: {data.excluded_other_currency}.
        </Alert>
      )}
      <SimpleGrid cols={{ base: 2, sm: 3, lg: 6 }}>
        <Kpi label="Wszystkie projekty" value={data.projects_total} />
        <Kpi label="Aktualne wyceny" value={data.current_estimates} />
        <Kpi label="Wysłane oferty" value={data.sent_offers} />
        <Kpi label="Zaakceptowane" value={data.accepted} />
        <Kpi label="Odrzucone" value={data.rejected} />
        <Kpi label="Skuteczność" value={`${data.win_rate_pct.replace('.', ',')}%`} hint="zaakceptowane / wszystkie wysłane oferty" />
      </SimpleGrid>
      {/* wartości ofert i przychód firmy: tylko dla ról z dostępem do kosztów (pracownik ich nie dostaje z API) */}
      {costs && (
      <SimpleGrid cols={{ base: 1, sm: 2, lg: 4 }}>
        <Kpi label="Wartość przygotowanych ofert (netto)" value={fmtMoney(data.offers_value, cur)} />
        <Kpi label="Wartość zaakceptowanych zleceń" value={fmtMoney(data.accepted_value, cur)} />
        {costs && <Kpi label="Szacowany przychód" value={fmtMoney(data.estimated_revenue, cur)} hint={data.note} />}
        {costs && <Kpi label="Szacowana marża" value={fmtMoney(data.estimated_margin, cur)} />}
      </SimpleGrid>
      )}
      <SimpleGrid cols={{ base: 1, md: 3 }}>
        {costs && (
        <Card withBorder style={{ gridColumn: 'span 2' }}>
          <Text fw={600} mb="sm">
            Wartość wycen w ostatnich 6 miesiącach (netto)
          </Text>
          <BarChart
            h={240}
            data={data.monthly.map((m: any) => ({ miesiąc: m.month, wszystkie: Number(m.value), zaakceptowane: Number(m.accepted) }))}
            dataKey="miesiąc"
            series={[
              { name: 'wszystkie', color: 'amber.6' },
              { name: 'zaakceptowane', color: 'green.6' },
            ]}
            valueFormatter={(v) => fmtMoney(v)}
          />
        </Card>
        )}
        <Card withBorder>
          <Text fw={600} mb="sm">
            Projekty wg statusu
          </Text>
          {statusData.length ? (
            <DonutChart data={statusData} withLabelsLine={false} h={200} mx="auto" />
          ) : (
            <Text c="dimmed">Brak projektów</Text>
          )}
          <Stack gap={2} mt="sm">
            {statusData.map((s) => (
              <Group key={s.name} justify="space-between">
                <Group gap={8}>
                  <ColorSwatch color={`var(--mantine-color-${s.color.replace('.', '-')})`} size={10} withShadow={false} />
                  <Text size="sm">{s.name}</Text>
                </Group>
                <Text size="sm" fw={600}>
                  {s.value}
                </Text>
              </Group>
            ))}
          </Stack>
        </Card>
      </SimpleGrid>
      <SimpleGrid cols={{ base: 1, md: 2 }}>
        <Card withBorder>
          <Text fw={600} mb="sm">
            Ostatnio edytowane projekty
          </Text>
          <Table highlightOnHover>
            <Table.Tbody>
              {data.recent_projects.map((p: any) => (
                <Table.Tr key={p.id} className="clickable" onClick={() => nav(`/projekty/${p.id}`)}>
                  <Table.Td>
                    <Text size="sm" fw={500}>
                      {p.name}
                    </Text>
                    <Text size="xs" c="dimmed">
                      {p.number} · {p.client_name}
                    </Text>
                  </Table.Td>
                  <Table.Td>
                    <Badge color={STATUS[p.status]?.color} variant="light">
                      {STATUS[p.status]?.label}
                    </Badge>
                  </Table.Td>
                  {costs && <Table.Td className="num">{fmtMoney(p.total_net, p.currency)}</Table.Td>}
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Card>
        <Card withBorder>
          <Text fw={600} mb="sm">
            Najnowsze oferty
          </Text>
          {data.recent_offers.length === 0 && <Text c="dimmed">Nie wygenerowano jeszcze ofert</Text>}
          <Table highlightOnHover>
            <Table.Tbody>
              {data.recent_offers.map((o: any) => (
                <Table.Tr key={o.id} className="clickable" onClick={() => nav(`/projekty/${o.project_id}`)}>
                  <Table.Td>
                    <Text size="sm" fw={500}>
                      {o.number}
                    </Text>
                    <Text size="xs" c="dimmed">
                      {o.project_name} · {fmtDate(o.issued_at)}
                    </Text>
                  </Table.Td>
                  {costs && <Table.Td className="num">{fmtMoney(o.net, o.currency)}</Table.Td>}
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Card>
      </SimpleGrid>
    </Stack>
  )
}
