import { Badge, Button, Card, Group, Select, Stack, Table, Text, TextInput } from '@mantine/core'
import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, download, fmtDateTime, fmtMoney, fmtNum, notifyError, notifyOk } from '../../api'
import type { Mut } from '../ProjectEditor'

const ST: Record<string, { label: string; color: string }> = {
  added: { label: 'dodana', color: 'teal' },
  removed: { label: 'usunięta', color: 'red' },
  changed: { label: 'zmieniona', color: 'yellow' },
  same: { label: 'bez zmian', color: 'gray' },
}

const TOT: Record<string, string> = {
  net: 'Cena netto',
  gross: 'Cena brutto',
  direct_cost: 'Koszty bezpośrednie',
  cost_total: 'Koszt całkowity',
  margin: 'Marża',
  labor_hours: 'Roboczogodziny',
  cost_M: 'Materiały',
  cost_R: 'Robocizna',
  cost_S: 'Sprzęt',
  cost_T: 'Transport',
  cost_D: 'Koszty dodatkowe',
}

export function VersionsTab({ p, mut, canEdit, locked = false }: { p: any; mut: Mut; canEdit: boolean; locked?: boolean }) {
  const [label, setLabel] = useState('')
  const [saving, setSaving] = useState(false)
  const [a, setA] = useState<string | null>(p.versions[0] ? String(p.versions[0].id) : null)
  const [b, setB] = useState<string | null>('current')
  const [onlyChanges, setOnlyChanges] = useState(true)
  const cmp = useQuery({
    queryKey: ['compare', p.id, a, b, p.updated_at],
    queryFn: () => api(`/projects/${p.id}/compare?a=${a}&b=${b}`),
    enabled: !!a && !!b && a !== b,
  })
  const opts = [{ value: 'current', label: 'Stan bieżący' }, ...p.versions.map((v: any) => ({ value: String(v.id), label: `v${v.number} – ${v.label}` }))]

  return (
    <Stack>
      {canEdit && (
        <Card withBorder>
          <Group align="flex-end">
            <TextInput label="Opis nowej wersji" placeholder="np. po rozmowie z klientem" value={label} onChange={(e) => setLabel(e.currentTarget.value)} style={{ flex: 1 }} />
            <Button
              loading={saving}
              disabled={saving}
              onClick={async () => {
                if (saving) return // podwójne kliknięcie nie tworzy dwóch identycznych wersji
                setSaving(true)
                try {
                  await mut(`/projects/${p.id}/versions`, { body: { label } })
                  setLabel('')
                  notifyOk('Zapisano wersję')
                } catch {
                  /* komunikat pokazał już mut */
                } finally {
                  setSaving(false)
                }
              }}
            >
              Zapisz wersję
            </Button>
          </Group>
        </Card>
      )}
      <Card withBorder>
        <Text fw={600} mb="sm">
          Wersje (nic nie jest nadpisywane – przywrócenie zapisuje najpierw bieżący stan)
        </Text>
        <div className="table-scroll">
          <Table>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Nr</Table.Th>
                <Table.Th>Opis</Table.Th>
                <Table.Th>Data</Table.Th>
                <Table.Th style={{ minWidth: 120 }}>Status</Table.Th>
                <Table.Th className="num">Netto</Table.Th>
                <Table.Th className="num">Brutto</Table.Th>
                <Table.Th />
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {p.versions.map((v: any) => (
                <Table.Tr key={v.id}>
                  <Table.Td>v{v.number}</Table.Td>
                  <Table.Td>{v.label}</Table.Td>
                  <Table.Td>{fmtDateTime(v.created_at)}</Table.Td>
                  <Table.Td>
                    {v.status === 'approved' ? (
                      <Badge color="green" variant="light" style={{ maxWidth: "none" }} title={v.approved_at ? `zatwierdzona ${fmtDateTime(v.approved_at)}` : undefined}>
                        zatwierdzona
                      </Badge>
                    ) : (
                      <Badge color="gray" variant="outline" style={{ maxWidth: "none" }}>
                        robocza
                      </Badge>
                    )}
                  </Table.Td>
                  <Table.Td className="num">{fmtMoney(v.net)}</Table.Td>
                  <Table.Td className="num">{fmtMoney(v.gross)}</Table.Td>
                  <Table.Td>
                    <Group gap={4} wrap="nowrap">
                      <Button size="xs" variant="subtle" onClick={() => download(`/projects/${p.id}/export/xlsx?version_id=${v.id}`).catch(notifyError)}>
                        Excel
                      </Button>
                      {canEdit && v.status !== 'approved' && (
                        <Button
                          size="xs"
                          variant="subtle"
                          onClick={() =>
                            window.confirm(`Zatwierdzić wersję v${v.number}? Zatwierdzonej wersji nie da się zmienić ani usunąć.`) &&
                            mut(`/versions/${v.id}/approve`).then(() => notifyOk(`Wersja v${v.number} zatwierdzona`), () => {})
                          }
                        >
                          Zatwierdź
                        </Button>
                      )}
                      {canEdit && !locked && (
                        <Button
                          size="xs"
                          variant="subtle"
                          color="orange"
                          onClick={() => window.confirm(`Przywrócić wersję v${v.number}? Bieżący stan zostanie zapisany jako nowa wersja.`) && mut(`/versions/${v.id}/restore`)}
                        >
                          Przywróć
                        </Button>
                      )}
                    </Group>
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </div>
      </Card>
      {p.versions.length > 0 && (
        <Card withBorder>
          <Text fw={600} mb="sm">
            Porównanie wersji
          </Text>
          <Group mb="sm">
            <Select label="Wersja A" data={opts} value={a} onChange={setA} w={280} />
            <Select label="Wersja B" data={opts} value={b} onChange={setB} w={280} />
            <Button variant="subtle" mt={24} onClick={() => setOnlyChanges(!onlyChanges)}>
              {onlyChanges ? 'Pokaż wszystkie pozycje' : 'Tylko zmiany'}
            </Button>
          </Group>
          {cmp.data && (
            <Stack>
              <div className="table-scroll">
                <Table>
                  <Table.Thead>
                    <Table.Tr>
                      <Table.Th />
                      <Table.Th className="num">A</Table.Th>
                      <Table.Th className="num">B</Table.Th>
                      <Table.Th className="num">Różnica</Table.Th>
                    </Table.Tr>
                  </Table.Thead>
                  <Table.Tbody>
                    {Object.entries(cmp.data.totals).map(([k, v]: any) => (
                      <Table.Tr key={k}>
                        <Table.Td>{TOT[k] || k}</Table.Td>
                        <Table.Td className="num">{k === 'labor_hours' ? fmtNum(v.a) : fmtMoney(v.a)}</Table.Td>
                        <Table.Td className="num">{k === 'labor_hours' ? fmtNum(v.b) : fmtMoney(v.b)}</Table.Td>
                        <Table.Td className="num" style={{ color: Number(v.diff) > 0 ? 'var(--mantine-color-teal-7)' : Number(v.diff) < 0 ? 'var(--mantine-color-red-7)' : undefined }}>
                          {k === 'labor_hours' ? fmtNum(v.diff) : fmtMoney(v.diff)}
                        </Table.Td>
                      </Table.Tr>
                    ))}
                  </Table.Tbody>
                </Table>
              </div>
              <div className="table-scroll">
                <Table>
                  <Table.Thead>
                    <Table.Tr>
                      <Table.Th>Sekcja</Table.Th>
                      <Table.Th>Pozycja</Table.Th>
                      <Table.Th>Zmiana</Table.Th>
                      <Table.Th className="num">Ilość A</Table.Th>
                      <Table.Th className="num">Ilość B</Table.Th>
                      <Table.Th className="num">Wartość A</Table.Th>
                      <Table.Th className="num">Wartość B</Table.Th>
                      <Table.Th className="num">Różnica</Table.Th>
                    </Table.Tr>
                  </Table.Thead>
                  <Table.Tbody>
                    {cmp.data.items
                      .filter((x: any) => !onlyChanges || x.status !== 'same')
                      .map((x: any, i: number) => (
                        <Table.Tr key={i}>
                          <Table.Td>{x.section}</Table.Td>
                          <Table.Td>{x.name}</Table.Td>
                          <Table.Td>
                            <Badge color={ST[x.status].color} variant="light">
                              {ST[x.status].label}
                            </Badge>
                          </Table.Td>
                          <Table.Td className="num">{fmtNum(x.qty_a)}</Table.Td>
                          <Table.Td className="num">{fmtNum(x.qty_b)}</Table.Td>
                          <Table.Td className="num">{fmtMoney(x.value_a)}</Table.Td>
                          <Table.Td className="num">{fmtMoney(x.value_b)}</Table.Td>
                          <Table.Td className="num">{fmtMoney(x.value_diff)}</Table.Td>
                        </Table.Tr>
                      ))}
                  </Table.Tbody>
                </Table>
              </div>
            </Stack>
          )}
        </Card>
      )}
    </Stack>
  )
}

export function VariantsTab({ p, onCreate, canEdit }: { p: any; onCreate: () => void; canEdit: boolean }) {
  const nav = useNavigate()
  const { data = [] } = useQuery({ queryKey: ['variants', p.id, p.updated_at], queryFn: () => api(`/projects/${p.id}/variants`) })
  return (
    <Card withBorder>
      <Group justify="space-between" mb="sm">
        <Text fw={600}>Warianty cenowe</Text>
        {canEdit && <Button onClick={onCreate}>Nowy wariant</Button>}
      </Group>
      {data.length === 0 ? (
        <Text c="dimmed">Ten projekt nie ma wariantów. Utwórz wariant (np. ekonomiczny / premium), aby porównać ceny – każdy liczony jest niezależnie.</Text>
      ) : (
        <div className="table-scroll">
          <Table highlightOnHover>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Wariant</Table.Th>
                <Table.Th className="num">Materiały</Table.Th>
                <Table.Th className="num">Robocizna</Table.Th>
                <Table.Th className="num">Rbh</Table.Th>
                <Table.Th className="num">Netto</Table.Th>
                <Table.Th className="num">Brutto</Table.Th>
                <Table.Th className="num">Marża</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {data.map((v: any) => (
                <Table.Tr key={v.id} className="clickable" onClick={() => nav(`/projekty/${v.id}`)} fw={v.id === p.id ? 700 : 400}>
                  <Table.Td>
                    {v.variant_name || v.name} <Text span size="xs" c="dimmed">{v.number}</Text>
                  </Table.Td>
                  <Table.Td className="num">{fmtMoney(v.costs.M)}</Table.Td>
                  <Table.Td className="num">{fmtMoney(v.costs.R)}</Table.Td>
                  <Table.Td className="num">{fmtNum(v.labor_hours, 1)}</Table.Td>
                  <Table.Td className="num">{fmtMoney(v.net)}</Table.Td>
                  <Table.Td className="num">{fmtMoney(v.gross)}</Table.Td>
                  <Table.Td className="num">
                    {fmtMoney(v.margin)} ({fmtNum(v.margin_pct)}%)
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </div>
      )}
    </Card>
  )
}
