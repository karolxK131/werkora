import { Alert, Badge, Button, Card, Group, Progress, SimpleGrid, Stack, Table, Text } from '@mantine/core'
import { IconPlayerPlay } from '@tabler/icons-react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, fmtMoney, fmtNum, notifyError } from '../../api'

/** Realizacja: wycena zestawiona z rzeczywistymi kosztami z raportów z budowy (materiał, godziny pracy). */

function Compare({ label, plan, actual, cur, unit, note }: { label: string; plan: string; actual: string; cur?: string; unit?: string; note?: string | null }) {
  const p = Number(plan)
  const a = Number(actual)
  const pct = p > 0 && !note ? Math.round((a / p) * 100) : null  // z komunikatem zamiast liczby nie liczymy procentu
  const over = pct !== null && pct > 100
  const show = (v: string) => (unit ? `${fmtNum(v)} ${unit}` : fmtMoney(v, cur))
  return (
    <Card withBorder>
      <Text size="xs" c="dimmed" tt="uppercase" fw={600}>
        {label}
      </Text>
      <Group justify="space-between" mt={6} align="flex-end">
        <div>
          <Text size="xl" fw={700} c={over ? 'red' : undefined}>
            {note ? '—' : show(actual)}
          </Text>
          <Text size="xs" c="dimmed">
            wycena: {show(plan)}
          </Text>
          {note && (
            <Text size="xs" c="orange" mt={4}>
              {note}
            </Text>
          )}
        </div>
        {pct !== null && (
          <Badge color={over ? 'red' : 'green'} variant="light">
            {pct}%
          </Badge>
        )}
      </Group>
      {pct !== null && <Progress mt="xs" value={Math.min(pct, 100)} color={over ? 'red' : 'green'} size="sm" />}
    </Card>
  )
}

export function ExecutionTab({ p, canEdit }: { p: any; canEdit: boolean }) {
  const qc = useQueryClient()
  const nav = useNavigate()
  const [busy, setBusy] = useState(false)
  const { data } = useQuery<any>({ queryKey: ['plan-vs-actual', p.id], queryFn: () => api(`/projects/${p.id}/plan-vs-actual`) })

  async function start() {
    setBusy(true)
    try {
      await api(`/projects/${p.id}/status`, { body: { status: 'in_execution' } })
      qc.invalidateQueries({ queryKey: ['project', String(p.id)] })
      qc.invalidateQueries({ queryKey: ['project'] })
    } catch (e) {
      notifyError(e)
    } finally {
      setBusy(false)
    }
  }

  if (!data) return null
  const cur = data.currency
  const e = data.estimate
  const a = data.actual
  const noCards = Number(a.labor_hours) === 0 ? (a.labor_message as string | null) : null  // brak zatwierdzonych kart
  return (
    <Stack>
      {p.status !== 'in_execution' && p.status !== 'completed' && (
        <Alert color={p.status === 'accepted' ? 'green' : 'gray'} p="sm">
          <Group justify="space-between">
            <Text size="sm">
              {p.status === 'accepted'
                ? 'Klient zaakceptował wycenę. Rozpocznij realizację – projekt pojawi się na liście budów u pracowników na pierwszym miejscu.'
                : 'Po akceptacji klienta zmień status na „W realizacji”. Pracownicy mogą wysyłać raporty już teraz.'}
            </Text>
            {canEdit && p.status === 'accepted' && (
              <Button size="xs" leftSection={<IconPlayerPlay size={14} />} loading={busy} onClick={start}>
                Rozpocznij realizację
              </Button>
            )}
          </Group>
        </Alert>
      )}
      <SimpleGrid cols={{ base: 1, sm: 2, md: 4 }}>
        <Compare label="Koszt razem" plan={String(Number(e.material_cost) + Number(e.labor_cost))} actual={a.cost_total} cur={cur} />
        <Compare label="Materiał" plan={e.material_cost} actual={a.material_cost} cur={cur} />
        <Compare label="Robocizna (karty czasu)" plan={e.labor_cost} actual={a.labor_cost} cur={cur} note={noCards ?? a.labor_message} />
        <Compare label="Godziny pracy (karty czasu)" plan={e.labor_hours} actual={a.labor_hours} unit="h" note={noCards} />
      </SimpleGrid>
      {(Number(a.pending_hours) > 0 || Number(a.reported_hours) > 0) && (
        <Text size="xs" c="dimmed">
          {Number(a.pending_hours) > 0 && <>Karty wysłane, jeszcze niezatwierdzone: {fmtNum(a.pending_hours)} h (nie liczą się do kosztu). </>}
          {Number(a.reported_hours) > 0 && <>Zgłoszone w raportach z budowy: {fmtNum(a.reported_hours)} h (informacyjnie).</>}
        </Text>
      )}
      <Text size="xs" c="dimmed">
        Wycena netto dla klienta: {fmtMoney(e.net, cur)}. Porównanie obejmuje koszt materiału i robocizny z kosztorysu (bez narzutów
        {Number(e.other_cost) > 0 ? `, sprzętu i kosztów dodatkowych ${fmtMoney(e.other_cost, cur)}` : ''}) i materiał z {data.reports} raportów z budowy. Godziny i koszt pracy pochodzą z zatwierdzonych kart Czasu pracy (stawki pracowników, koszt z zamkniętych miesięcy).{' '}
        <Text span c="blue" className="clickable" onClick={() => nav(`/projekty?widok=raporty`)}>
          Raporty z budowy
        </Text>
      </Text>

      <Card withBorder>
        <Text fw={600} mb="xs">
          Materiał: wycena a zużycie
        </Text>
        <div className="table-scroll">
          <Table>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Materiał</Table.Th>
                <Table.Th className="num">W wycenie</Table.Th>
                <Table.Th className="num">Zużyto</Table.Th>
                <Table.Th className="num">Koszt wg wyceny</Table.Th>
                <Table.Th className="num">Koszt rzeczywisty</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {data.materials.map((m: any) => {
                const over = Number(m.used_qty) > Number(m.planned_qty)
                return (
                  <Table.Tr key={`${m.name}|${m.unit}`}>
                    <Table.Td>
                      {m.name}{' '}
                      {m.extra && (
                        <Badge size="xs" color="orange" variant="light">
                          dodatkowy
                        </Badge>
                      )}
                    </Table.Td>
                    <Table.Td className="num">
                      {fmtNum(m.planned_qty, 3)} {m.unit}
                    </Table.Td>
                    <Table.Td className="num" style={{ color: over ? 'var(--mantine-color-red-7)' : undefined }}>
                      {fmtNum(m.used_qty, 3)} {m.unit}
                    </Table.Td>
                    <Table.Td className="num">{fmtMoney(m.planned_cost)}</Table.Td>
                    <Table.Td className="num">{m.price_missing ? <Text c="orange" size="sm">brak ceny</Text> : fmtMoney(m.used_cost)}</Table.Td>
                  </Table.Tr>
                )
              })}
            </Table.Tbody>
          </Table>
        </div>
      </Card>

      {data.workers.length > 0 && (
        <Card withBorder>
          <Text fw={600} mb="xs">
            Godziny pracowników (karty czasu)
          </Text>
          <Table>
            <Table.Tbody>
              {data.workers.map((w: any) => (
                <Table.Tr key={w.name}>
                  <Table.Td>{w.name}</Table.Td>
                  <Table.Td className="num">{fmtNum(w.approved_hours)} h zatwierdzone</Table.Td>
                  <Table.Td className="num">{Number(w.pending_hours) > 0 ? `${fmtNum(w.pending_hours)} h do zatwierdzenia` : ''}</Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Card>
      )}
    </Stack>
  )
}
