/** Dokumenty pracownika (po MVP): kartoteka (kadry), moje dokumenty (pracownik), terminy ważności. */
import { ActionIcon, Anchor, Badge, Button, Card, FileInput, Group, Loader, Modal, Select, Stack, Table, Text, Textarea, TextInput, Title, Tooltip } from '@mantine/core'
import { IconDownload, IconPaperclip, IconPencil, IconTrash, IconUpload } from '@tabler/icons-react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api, fmtDate, notifyError, notifyOk } from '../api'
import { can, useMe } from '../useMe'
import { TONE } from '../theme'

export type EmployeeDocument = {
  id: number
  employee_id: number
  employee_name: string | null
  category: string
  category_label: string
  title: string
  issued_on: string | null
  valid_until: string | null
  notes: string | null
  validity: 'valid' | 'expiring' | 'expired' | null
  has_file: boolean
  file_name: string | null
  file_size: number | null
  can_edit: boolean
}

type Category = { code: string; label: string; confidential: boolean }

export const ACCEPT = '.pdf,.jpg,.jpeg,.png,.docx,.xlsx'

export function Validity({ d }: { d: Pick<EmployeeDocument, 'valid_until' | 'validity'> }) {
  if (!d.valid_until) return <Text size="sm" c="dimmed">bezterminowo</Text>
  const color = d.validity === 'expired' ? TONE.danger : d.validity === 'expiring' ? TONE.warning : TONE.success
  const label = d.validity === 'expired' ? 'po terminie' : d.validity === 'expiring' ? 'kończy się' : 'ważny'
  return (
    <Group gap={6} wrap="nowrap">
      <Text size="sm">{fmtDate(d.valid_until)}</Text>
      <Badge size="xs" variant="light" color={color}>{label}</Badge>
    </Group>
  )
}

function DownloadLink({ d }: { d: EmployeeDocument }) {
  if (!d.has_file) return <Text size="xs" c="dimmed">bez pliku</Text>
  return (
    <Anchor size="sm" href={`/api/v1/documents/${d.id}/download`}>
      <Group gap={4} wrap="nowrap"><IconDownload size={14} />{d.file_name}</Group>
    </Anchor>
  )
}

const EMPTY = { category: 'medical', title: '', issued_on: '', valid_until: '', notes: '' }

function DocumentForm({ employeeId, doc, onClose }: { employeeId: number; doc: EmployeeDocument | null; onClose: () => void }) {
  const qc = useQueryClient()
  const cats = useQuery({ queryKey: ['document-categories'], queryFn: () => api<Category[]>('/documents/categories') })
  const [f, setF] = useState(doc ? {
    category: doc.category, title: doc.title, issued_on: doc.issued_on ?? '', valid_until: doc.valid_until ?? '', notes: doc.notes ?? '',
  } : EMPTY)
  const [file, setFile] = useState<File | null>(null)
  const [busy, setBusy] = useState(false)
  const save = async () => {
    setBusy(true)
    try {
      if (doc) {
        await api(`/documents/${doc.id}`, { method: 'PUT', body: {
          category: f.category, title: f.title, issued_on: f.issued_on || null, valid_until: f.valid_until || null, notes: f.notes || null,
        } })
        if (file) {
          const fd = new FormData()
          fd.append('file', file)
          await api(`/documents/${doc.id}/file`, { method: 'POST', body: fd })
        }
      } else {
        const fd = new FormData()
        Object.entries(f).forEach(([k, v]) => v && fd.append(k, v))
        if (file) fd.append('file', file)
        await api(`/employees/${employeeId}/documents`, { method: 'POST', body: fd })
      }
      notifyOk('Zapisano dokument')
      qc.invalidateQueries({ queryKey: ['documents'] })
      qc.invalidateQueries({ queryKey: ['reminders'] })
      onClose()
    } catch (e) {
      notifyError(e)
    } finally {
      setBusy(false)
    }
  }
  return (
    <Modal opened onClose={onClose} title={doc ? 'Dokument' : 'Nowy dokument'}>
      <Stack gap="xs">
        <Select label="Rodzaj" allowDeselect={false} value={f.category} onChange={(v) => v && setF({ ...f, category: v })}
                data={(cats.data ?? []).map((c) => ({ value: c.code, label: c.label }))} />
        <TextInput label="Nazwa" required placeholder="np. Badania okresowe, SEP E do 1 kV" value={f.title}
                   onChange={(e) => setF({ ...f, title: e.currentTarget.value })} />
        <Group grow>
          <TextInput type="date" label="Data wystawienia" value={f.issued_on} onChange={(e) => setF({ ...f, issued_on: e.currentTarget.value })} />
          <TextInput type="date" label="Ważny do" description="puste = bezterminowo" value={f.valid_until}
                     onChange={(e) => setF({ ...f, valid_until: e.currentTarget.value })} />
        </Group>
        <Textarea label="Uwagi" autosize minRows={1} value={f.notes} onChange={(e) => setF({ ...f, notes: e.currentTarget.value })} />
        <FileInput label={doc?.has_file ? 'Zastąp plik' : 'Plik (skan)'} placeholder="PDF, JPG, PNG, DOCX, XLSX – do 10 MB"
                   clearable accept={ACCEPT} value={file} onChange={setFile} leftSection={<IconUpload size={16} />} />
        <Group>
          <Button loading={busy} disabled={!f.title.trim()} onClick={save}>Zapisz</Button>
          <Button variant="default" onClick={onClose}>Anuluj</Button>
        </Group>
      </Stack>
    </Modal>
  )
}

/** Sekcja „Dokumenty” w kartotece pracownika (kadry). */
export function EmployeeDocuments({ employeeId }: { employeeId: number }) {
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ['documents', 'employee', employeeId], queryFn: () => api<EmployeeDocument[]>(`/employees/${employeeId}/documents`) })
  const [edit, setEdit] = useState<EmployeeDocument | 'new' | null>(null)
  const remove = async (d: EmployeeDocument) => {
    if (!window.confirm(`Usunąć dokument „${d.title}” razem z plikiem?`)) return
    try {
      await api(`/documents/${d.id}`, { method: 'DELETE' })
      notifyOk('Usunięto dokument')
      qc.invalidateQueries({ queryKey: ['documents'] })
      qc.invalidateQueries({ queryKey: ['reminders'] })
    } catch (e) {
      notifyError(e)
    }
  }
  return (
    <Card withBorder>
      <Group justify="space-between" mb="sm">
        <Title order={4}>Dokumenty</Title>
        <Button size="xs" leftSection={<IconPaperclip size={14} />} onClick={() => setEdit('new')}>Dodaj dokument</Button>
      </Group>
      {q.isLoading && <Loader size="sm" />}
      {q.data?.length === 0 && <Text size="sm" c="dimmed">Brak dokumentów. Dodaj umowę, badania lekarskie, szkolenie BHP albo uprawnienia.</Text>}
      {!!q.data?.length && (
        <Table.ScrollContainer minWidth={640}>
          <Table verticalSpacing={6}>
            <Table.Thead>
              <Table.Tr><Table.Th>Rodzaj</Table.Th><Table.Th>Nazwa</Table.Th><Table.Th>Ważny do</Table.Th><Table.Th>Plik</Table.Th><Table.Th /></Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {q.data.map((d) => (
                <Table.Tr key={d.id} data-testid="document-row">
                  <Table.Td><Text size="sm">{d.category_label}</Text></Table.Td>
                  <Table.Td>
                    <Text size="sm" fw={500}>{d.title}</Text>
                    {d.issued_on && <Text size="xs" c="dimmed">wystawiony {fmtDate(d.issued_on)}</Text>}
                    {d.notes && <Text size="xs" c="dimmed">{d.notes}</Text>}
                  </Table.Td>
                  <Table.Td><Validity d={d} /></Table.Td>
                  <Table.Td><DownloadLink d={d} /></Table.Td>
                  <Table.Td>
                    {d.can_edit && (
                      <Group gap={2} wrap="nowrap" justify="flex-end">
                        <Tooltip label="Zmień"><ActionIcon variant="subtle" aria-label="Zmień" onClick={() => setEdit(d)}><IconPencil size={16} /></ActionIcon></Tooltip>
                        <Tooltip label="Usuń"><ActionIcon variant="subtle" color={TONE.danger} aria-label="Usuń" onClick={() => remove(d)}><IconTrash size={16} /></ActionIcon></Tooltip>
                      </Group>
                    )}
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      )}
      {edit && <DocumentForm employeeId={employeeId} doc={edit === 'new' ? null : edit} onClose={() => setEdit(null)} />}
    </Card>
  )
}

/** „Moje dokumenty” – na koncie pracownika (tylko odczyt). */
export function MyDocuments() {
  const q = useQuery({ queryKey: ['documents', 'mine'], queryFn: () => api<EmployeeDocument[]>('/me/documents') })
  if (!q.data?.length) return null
  return (
    <Card withBorder>
      <Title order={4} mb="sm">Moje dokumenty</Title>
      <Stack gap="xs">
        {q.data.map((d) => (
          <Group key={d.id} justify="space-between" wrap="nowrap">
            <div>
              <Text size="sm" fw={500}>{d.title}</Text>
              <Text size="xs" c="dimmed">{d.category_label}</Text>
            </div>
            <Stack gap={2} align="flex-end">
              <Validity d={d} />
              <DownloadLink d={d} />
            </Stack>
          </Group>
        ))}
      </Stack>
    </Card>
  )
}

/** Strona „Terminy dokumentów”: po terminie i kończące się w wybranym okresie. */
export default function DocumentsExpiring() {
  const { data: me } = useMe()
  const [days, setDays] = useState('60')
  const q = useQuery({ queryKey: ['documents', 'expiring', days], queryFn: () => api<EmployeeDocument[]>(`/documents/expiring?days=${days}`) })
  return (
    <Stack maw={900}>
      <Group justify="space-between">
        <Title order={2}>Terminy dokumentów</Title>
        <Select w={200} allowDeselect={false} value={days} onChange={(v) => v && setDays(v)}
                data={[{ value: '30', label: 'najbliższe 30 dni' }, { value: '60', label: 'najbliższe 60 dni' },
                  { value: '90', label: 'najbliższe 90 dni' }, { value: '365', label: 'najbliższy rok' }]} />
      </Group>
      <Text size="sm" c="dimmed">
        {can(me, 'documents.manage')
          ? 'Badania lekarskie, szkolenia BHP i uprawnienia po terminie albo kończące się w wybranym okresie. Liczy się najnowszy dokument danego rodzaju, więc po dodaniu nowych badań stare znikają z listy. Dokumenty dodaje się w kartotece pracownika.'
          : 'Badania lekarskie i szkolenia BHP Twojego zespołu po terminie albo kończące się w wybranym okresie. Nowe badania dopisują kadry.'}
      </Text>
      {q.isLoading && <Loader />}
      {q.data?.length === 0 && <Text c="dimmed">Nic nie wymaga uwagi.</Text>}
      {!!q.data?.length && (
        <Card withBorder padding={0}>
          <Table.ScrollContainer minWidth={560}>
            <Table verticalSpacing={8} horizontalSpacing="md">
              <Table.Thead>
                <Table.Tr><Table.Th>Pracownik</Table.Th><Table.Th>Dokument</Table.Th><Table.Th>Ważny do</Table.Th></Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {q.data.map((d) => (
                  <Table.Tr key={d.id} data-testid="expiring-row">
                    <Table.Td><Anchor component={Link} to={`/pracownicy/${d.employee_id}`} size="sm">{d.employee_name}</Anchor></Table.Td>
                    <Table.Td><Text size="sm">{d.title}</Text><Text size="xs" c="dimmed">{d.category_label}</Text></Table.Td>
                    <Table.Td><Validity d={d} /></Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>
        </Card>
      )}
    </Stack>
  )
}
