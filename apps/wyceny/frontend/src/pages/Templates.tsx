import { ActionIcon, Badge, Button, Card, Drawer, Group, NumberInput, Select, SimpleGrid, Stack, Table, Text, TextInput, Title } from '@mantine/core'
import { IconPlus, IconTrash } from '@tabler/icons-react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useCanEdit } from '../App'
import { api, fmtNum, notifyError, notifyOk } from '../api'

export default function Templates() {
  const qc = useQueryClient()
  const canEdit = useCanEdit()
  const { data = [] } = useQuery({ queryKey: ['templates'], queryFn: () => api('/templates') })
  const asm = useQuery({ queryKey: ['assemblies'], queryFn: () => api('/assemblies') })
  const [t, setT] = useState<any | null>(null)
  const asmOpts = (asm.data || []).map((a: any) => ({ value: a.code, label: `${a.name} [${a.unit}]` }))

  const open = (x: any) => setT(JSON.parse(JSON.stringify({ ...x, sections: x.data?.sections || [] })))
  const setSec = (i: number, s: any) => setT({ ...t, sections: t.sections.map((x: any, j: number) => (j === i ? s : x)) })

  async function save() {
    try {
      const body = { name: t.name, object_type: t.object_type || '', area_m2: t.area_m2 ? String(t.area_m2) : null, description: t.description || '', sections: t.sections.map((s: any) => ({ name: s.name, items: s.items.filter((i: any) => i.assembly).map((i: any) => ({ assembly: i.assembly, quantity: String(i.quantity || 0) })) })) }
      if (t.id) await api(`/templates/${t.id}`, { method: 'PUT', body })
      else await api('/templates', { body })
      qc.invalidateQueries({ queryKey: ['templates'] })
      notifyOk('Zapisano szablon')
      setT(null)
    } catch (e) {
      notifyError(e)
    }
  }

  return (
    <Stack>
      <Group justify="space-between">
        <Title order={2}>Szablony projektów</Title>
        {canEdit && (
          <Button leftSection={<IconPlus size={16} />} onClick={() => open({ name: '', object_type: '', area_m2: '', description: '', data: { sections: [] } })}>
            Nowy szablon
          </Button>
        )}
      </Group>
      <Text size="sm" c="dimmed">
        Szablon = sekcje i zestawy z ilościami. Ilości startowe są przykładowe – dostosuj je do swojej praktyki. Przy tworzeniu wyceny można przeskalować ilości do powierzchni obiektu.
      </Text>
      <Card withBorder>
        <Table highlightOnHover>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>Nazwa</Table.Th>
              <Table.Th>Rodzaj obiektu</Table.Th>
              <Table.Th className="num">m²</Table.Th>
              <Table.Th>Sekcje</Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {data.map((x: any) => (
              <Table.Tr key={x.id} className="clickable" onClick={() => open(x)}>
                <Table.Td>
                  {x.name}{' '}
                  {x.is_demo && (
                    <Badge size="xs" color="orange" variant="light" className="demo-badge">
                      przykładowy
                    </Badge>
                  )}
                </Table.Td>
                <Table.Td>{x.object_type}</Table.Td>
                <Table.Td className="num">{x.area_m2 ? fmtNum(x.area_m2) : ''}</Table.Td>
                <Table.Td>{x.data.sections.length}</Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      </Card>
      <Drawer opened={!!t} onClose={() => setT(null)} position="right" size="xl" title={t?.id ? t.name : 'Nowy szablon'}>
        {t && (
          <Stack>
            <SimpleGrid cols={{ base: 1, sm: 3 }}>
              <TextInput label="Nazwa" value={t.name} disabled={!canEdit} onChange={(e) => setT({ ...t, name: e.currentTarget.value })} />
              <TextInput label="Rodzaj obiektu" value={t.object_type} disabled={!canEdit} onChange={(e) => setT({ ...t, object_type: e.currentTarget.value })} />
              <NumberInput label="Powierzchnia [m²]" value={t.area_m2 ? Number(t.area_m2) : ''} disabled={!canEdit} onChange={(v) => setT({ ...t, area_m2: v })} />
            </SimpleGrid>
            {t.sections.map((s: any, si: number) => (
              <Card withBorder key={si} p="sm">
                <Group mb="xs">
                  <TextInput style={{ flex: 1 }} value={s.name} disabled={!canEdit} onChange={(e) => setSec(si, { ...s, name: e.currentTarget.value })} />
                  {canEdit && (
                    <ActionIcon color="red" variant="subtle" onClick={() => setT({ ...t, sections: t.sections.filter((_: any, j: number) => j !== si) })} aria-label="Usuń sekcję">
                      <IconTrash size={16} />
                    </ActionIcon>
                  )}
                </Group>
                {s.items.map((it: any, ii: number) => (
                  <Group key={ii} gap="xs" mb={4} wrap="nowrap">
                    <Select
                      searchable
                      style={{ flex: 1 }}
                      data={asmOpts}
                      value={it.assembly}
                      disabled={!canEdit}
                      onChange={(v) => setSec(si, { ...s, items: s.items.map((x: any, j: number) => (j === ii ? { ...x, assembly: v } : x)) })}
                    />
                    <NumberInput w={100} value={Number(it.quantity)} disabled={!canEdit} onChange={(v) => setSec(si, { ...s, items: s.items.map((x: any, j: number) => (j === ii ? { ...x, quantity: v } : x)) })} />
                    {canEdit && (
                      <ActionIcon variant="subtle" color="red" onClick={() => setSec(si, { ...s, items: s.items.filter((_: any, j: number) => j !== ii) })} aria-label="Usuń">
                        <IconTrash size={14} />
                      </ActionIcon>
                    )}
                  </Group>
                ))}
                {canEdit && (
                  <Button size="xs" variant="subtle" w="fit-content" onClick={() => setSec(si, { ...s, items: [...s.items, { assembly: null, quantity: 1 }] })}>
                    + pozycja
                  </Button>
                )}
              </Card>
            ))}
            {canEdit && (
              <Group justify="space-between">
                <Button variant="light" onClick={() => setT({ ...t, sections: [...t.sections, { name: 'Nowa sekcja', items: [] }] })}>
                  Dodaj sekcję
                </Button>
                <Group>
                  {t.id && (
                    <Button
                      variant="subtle"
                      color="red"
                      onClick={async () => {
                        if (!window.confirm('Usunąć szablon? Istniejące wyceny nie zostaną zmienione.')) return
                        await api(`/templates/${t.id}`, { method: 'DELETE' })
                        qc.invalidateQueries({ queryKey: ['templates'] })
                        setT(null)
                      }}
                    >
                      Usuń
                    </Button>
                  )}
                  <Button onClick={save} disabled={!t.name}>
                    Zapisz szablon
                  </Button>
                </Group>
              </Group>
            )}
          </Stack>
        )}
      </Drawer>
    </Stack>
  )
}
