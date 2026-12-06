import { Button, Card, Group, Modal, NumberInput, Select, SimpleGrid, Stack, Switch, Table, Text, TextInput, Textarea, Title } from '@mantine/core'
import { IconPlus } from '@tabler/icons-react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { type ReactNode, useState } from 'react'
import { useCanEdit } from '../App'
import { api, notifyError, notifyOk } from '../api'

export type Field = {
  key: string
  label: string
  type?: 'text' | 'textarea' | 'number' | 'select' | 'switch'
  options?: string[]
  list?: boolean
  render?: (row: any) => ReactNode
}

/** Prosta, wielokrotnie używana strona listy z edycją w oknie (klienci, dostawcy). */
export function CrudPage({ title, endpoint, fields, empty, intro, canDelete, extra }: { title: string; endpoint: string; fields: Field[]; empty: any; intro?: string; canDelete?: boolean; extra?: (row: any, close: () => void) => ReactNode }) {
  const qc = useQueryClient()
  const canEdit = useCanEdit()
  const [q, setQ] = useState('')
  const { data = [] } = useQuery({ queryKey: [endpoint.slice(1)], queryFn: () => api(endpoint) })
  const [edit, setEdit] = useState<any | null>(null)
  const rows = data.filter((r: any) => !q || JSON.stringify(r).toLowerCase().includes(q.toLowerCase()))

  async function save() {
    try {
      const body: any = {}
      fields.forEach((f) => (body[f.key] = f.type === 'number' ? String(edit[f.key] ?? 0) : edit[f.key]))
      if (edit.id) await api(`${endpoint}/${edit.id}`, { method: 'PUT', body })
      else await api(endpoint, { body })
      qc.invalidateQueries({ queryKey: [endpoint.slice(1)] })
      setEdit(null)
      notifyOk('Zapisano')
    } catch (e) {
      notifyError(e)
    }
  }

  return (
    <Stack>
      <Group justify="space-between">
        <Title order={2}>{title}</Title>
        {canEdit && (
          <Button leftSection={<IconPlus size={16} />} onClick={() => setEdit({ ...empty })}>
            Dodaj
          </Button>
        )}
      </Group>
      {intro && (
        <Text size="sm" c="dimmed">
          {intro}
        </Text>
      )}
      <Card withBorder>
        <TextInput placeholder="Szukaj" mb="sm" value={q} onChange={(e) => setQ(e.currentTarget.value)} />
        <div className="table-scroll">
          <Table highlightOnHover striped>
            <Table.Thead>
              <Table.Tr>
                {fields
                  .filter((f) => f.list)
                  .map((f) => (
                    <Table.Th key={f.key}>{f.label}</Table.Th>
                  ))}
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {rows.map((r: any) => (
                <Table.Tr key={r.id} className="clickable" onClick={() => setEdit({ ...r })}>
                  {fields
                    .filter((f) => f.list)
                    .map((f) => (
                      <Table.Td key={f.key}>{f.render ? f.render(r) : String(r[f.key] ?? '')}</Table.Td>
                    ))}
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </div>
      </Card>
      <Modal opened={!!edit} onClose={() => setEdit(null)} title={edit?.id ? 'Edycja' : 'Nowy wpis'} size="lg">
        {edit && (
          <Stack>
            <SimpleGrid cols={{ base: 1, sm: 2 }}>
              {fields
                .filter((f) => f.type !== 'textarea')
                .map((f) => {
                  const set = (v: any) => setEdit({ ...edit, [f.key]: v })
                  if (f.type === 'select') return <Select key={f.key} label={f.label} data={f.options || []} value={edit[f.key]} onChange={set} disabled={!canEdit} />
                  if (f.type === 'number') return <NumberInput key={f.key} label={f.label} decimalSeparator="," value={Number(edit[f.key] || 0)} onChange={set} disabled={!canEdit} />
                  if (f.type === 'switch') return <Switch key={f.key} label={f.label} checked={!!edit[f.key]} onChange={(e) => set(e.currentTarget.checked)} disabled={!canEdit} mt="lg" />
                  return <TextInput key={f.key} label={f.label} value={edit[f.key] || ''} onChange={(e) => set(e.currentTarget.value)} disabled={!canEdit} />
                })}
            </SimpleGrid>
            {fields
              .filter((f) => f.type === 'textarea')
              .map((f) => (
                <Textarea key={f.key} label={f.label} autosize minRows={2} value={edit[f.key] || ''} onChange={(e) => setEdit({ ...edit, [f.key]: e.currentTarget.value })} disabled={!canEdit} />
              ))}
            {edit.id && extra && extra(edit, () => setEdit(null))}
            {canEdit && (
              <Group justify="space-between">
                {canDelete && edit.id ? (
                  <Button
                    variant="subtle"
                    color="red"
                    onClick={async () => {
                      if (!window.confirm('Usunąć wpis?')) return
                      try {
                        await api(`${endpoint}/${edit.id}`, { method: 'DELETE' })
                        qc.invalidateQueries({ queryKey: [endpoint.slice(1)] })
                        setEdit(null)
                      } catch (e) {
                        notifyError(e)
                      }
                    }}
                  >
                    Usuń
                  </Button>
                ) : (
                  <span />
                )}
                <Button onClick={save}>Zapisz</Button>
              </Group>
            )}
          </Stack>
        )}
      </Modal>
    </Stack>
  )
}
