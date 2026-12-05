import { ActionIcon, Alert, Badge, Card, Grid, Group, Stack, Table, Text, Title } from '@mantine/core'
import { IconArrowLeft, IconFileTypePdf } from '@tabler/icons-react'
import { useQuery } from '@tanstack/react-query'
import { Fragment } from 'react'
import { useNavigate } from 'react-router-dom'
import { STATUS, api, download, fmtMoney, fmtNum, notifyError } from '../../api'

const KIND_LABEL: Record<string, string> = { material: 'Materiał', labor: 'Robocizna', equipment: 'Sprzęt', other: 'Inne' }

/**
 * Podgląd projektu dla roli Pracownik (employee): tylko odczyt, bez kosztów, cen zakupu, stawek,
 * narzutów i marż. Serwer i tak nie przysyła tych pól (allowlista w backend/app/permissions.py) –
 * ten widok jedynie nie próbuje ich rysować i nie wywołuje tras, do których pracownik nie ma dostępu.
 */
export function EmployeeProjectView({ p }: { p: any }) {
  const nav = useNavigate()
  const c = p.calculation || {}
  const cur = p.currency
  const offers = useQuery({ queryKey: ['offers', p.id], queryFn: () => api(`/offers?project_id=${p.id}`) })
  const variants = useQuery({ queryKey: ['variants', p.id, p.updated_at], queryFn: () => api(`/projects/${p.id}/variants`) })
  // Składniki pozycji (materiały i czynności z ilościami) z drzewa projektu – bez cen.
  const components = new Map<string, any[]>()
  for (const s of p.sections || []) for (const it of s.items || []) components.set(String(it.id), it.components || [])

  const row = (label: string, v: string, bold = false) => (
    <Group justify="space-between" gap="xs" wrap="nowrap">
      <Text size="sm" fw={bold ? 700 : 400}>
        {label}
      </Text>
      <Text size="sm" fw={bold ? 700 : 500} className="num">
        {v}
      </Text>
    </Group>
  )

  return (
    <Stack>
      <Group gap="xs">
        <ActionIcon variant="subtle" onClick={() => nav('/projekty')} aria-label="Wróć">
          <IconArrowLeft />
        </ActionIcon>
        <div>
          <Group gap="xs">
            <Title order={3}>{p.name}</Title>
            {p.is_demo && (
              <Badge color="orange" className="demo-badge">
                DEMO – dane fikcyjne
              </Badge>
            )}
            {p.variant_name && <Badge variant="outline">Wariant: {p.variant_name}</Badge>}
            <Badge color={STATUS[p.status]?.color}>{STATUS[p.status]?.label ?? p.status}</Badge>
          </Group>
          <Text size="sm" c="dimmed">
            {p.number} · {p.client?.name || 'bez klienta'} · {p.investment_address || 'adres nieustalony'}
          </Text>
        </div>
      </Group>
      <Alert color="gray" p="xs">
        Podgląd bez kosztów – Twoja rola w firmie to „Pracownik”. Zmiany w wycenie wprowadza kosztorysant lub administrator.
      </Alert>
      <Grid>
        <Grid.Col span={{ base: 12, lg: 9 }}>
          <Stack>
            {(c.sections || []).map((s: any) => (
              <Card withBorder key={s.id}>
                <Group justify="space-between" mb="xs">
                  <Text fw={600}>{s.name}</Text>
                  <Text size="sm" c="dimmed">
                    {fmtNum(s.labor_hours, 1)} h · {fmtMoney(s.value, cur)} netto
                  </Text>
                </Group>
                <div className="table-scroll">
                  <Table striped>
                    <Table.Thead>
                      <Table.Tr>
                        <Table.Th>Pozycja</Table.Th>
                        <Table.Th>J.m.</Table.Th>
                        <Table.Th className="num">Ilość</Table.Th>
                        <Table.Th className="num">Roboczogodziny</Table.Th>
                        <Table.Th className="num">Cena jedn. netto</Table.Th>
                        <Table.Th className="num">Wartość netto</Table.Th>
                      </Table.Tr>
                    </Table.Thead>
                    <Table.Tbody>
                      {(s.items || []).map((it: any) => (
                        <Fragment key={it.id}>
                          <Table.Tr>
                            <Table.Td>
                              {it.name}
                              {(components.get(String(it.id)) || []).length > 0 && (
                                <Text size="xs" c="dimmed">
                                  {(components.get(String(it.id)) || [])
                                    .map((k: any) => `${KIND_LABEL[k.kind] ?? k.kind}: ${k.name} ${fmtNum(k.qty_per_unit, 2)} ${k.unit}`)
                                    .join(' · ')}
                                </Text>
                              )}
                            </Table.Td>
                            <Table.Td>{it.unit}</Table.Td>
                            <Table.Td className="num">{fmtNum(it.quantity, 2)}</Table.Td>
                            <Table.Td className="num">{fmtNum(it.labor_hours, 1)}</Table.Td>
                            <Table.Td className="num">{fmtMoney(it.unit_price)}</Table.Td>
                            <Table.Td className="num">{fmtMoney(it.value)}</Table.Td>
                          </Table.Tr>
                        </Fragment>
                      ))}
                    </Table.Tbody>
                  </Table>
                </div>
              </Card>
            ))}
            {(c.sections || []).length === 0 && <Text c="dimmed">Projekt nie ma jeszcze pozycji.</Text>}
            <Card withBorder>
              <Text fw={600} mb="xs">
                Oferty
              </Text>
              {(offers.data || []).length === 0 ? (
                <Text size="sm" c="dimmed">
                  Brak wystawionych ofert.
                </Text>
              ) : (
                <Table>
                  <Table.Tbody>
                    {(offers.data || []).map((o: any) => (
                      <Table.Tr key={o.id}>
                        <Table.Td>{o.number}</Table.Td>
                        <Table.Td className="num">{fmtMoney(o.gross, o.currency)} brutto</Table.Td>
                        <Table.Td>
                          <ActionIcon variant="subtle" aria-label="Pobierz PDF" onClick={() => download(`/offers/${o.id}/pdf`).catch(notifyError)}>
                            <IconFileTypePdf size={18} />
                          </ActionIcon>
                        </Table.Td>
                      </Table.Tr>
                    ))}
                  </Table.Tbody>
                </Table>
              )}
            </Card>
            {(variants.data || []).length > 1 && (
              <Card withBorder>
                <Text fw={600} mb="xs">
                  Warianty
                </Text>
                <Table>
                  <Table.Tbody>
                    {(variants.data || []).map((v: any) => (
                      <Table.Tr key={v.id} className="clickable" onClick={() => nav(`/projekty/${v.id}`)}>
                        <Table.Td>{v.variant_name || v.name}</Table.Td>
                        <Table.Td className="num">{fmtMoney(v.net, cur)} netto</Table.Td>
                        <Table.Td className="num">{fmtNum(v.labor_hours, 1)} h</Table.Td>
                      </Table.Tr>
                    ))}
                  </Table.Tbody>
                </Table>
              </Card>
            )}
          </Stack>
        </Grid.Col>
        <Grid.Col span={{ base: 12, lg: 3 }}>
          <Card withBorder className="sticky-summary">
            <Text fw={700} mb="xs">
              Podsumowanie
            </Text>
            <Stack gap={4}>
              {row('Cena netto', fmtMoney(c.net, cur), true)}
              {row(`VAT ${fmtNum(c.vat_rate)}%`, fmtMoney(c.vat, cur))}
              {row('Cena brutto', fmtMoney(c.gross, cur), true)}
              {row('Roboczogodziny', `${fmtNum(c.labor_hours, 1)} h`)}
              {c.duration_days != null && row('Czas realizacji', `${fmtNum(c.duration_days, 1)} dni`)}
              {p.deadline && row('Termin', String(p.deadline))}
            </Stack>
            {p.scope_description && (
              <Text size="sm" mt="sm" style={{ whiteSpace: 'pre-wrap' }}>
                {p.scope_description}
              </Text>
            )}
          </Card>
        </Grid.Col>
      </Grid>
    </Stack>
  )
}
