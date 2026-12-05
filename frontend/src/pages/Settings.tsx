import { Alert, Badge, Button, Card, ColorInput, FileButton, Group, Image, Modal, NumberInput, PasswordInput, Select, SimpleGrid, Stack, Table, Tabs, Text, TextInput, Textarea, Title } from '@mantine/core'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { useMe } from '../App'
import { api, download, fmtDateTime, getToken, notifyError, notifyOk, setToken } from '../api'
import { SurchargeEditor } from './project/SettingsTab'

function Company({ isAdmin }: { isAdmin: boolean }) {
  const qc = useQueryClient()
  const { data } = useQuery({ queryKey: ['company'], queryFn: () => api('/settings/company') })
  const [f, setF] = useState<any>(null)
  const [logoV, setLogoV] = useState(0)
  const [logoUrl, setLogoUrl] = useState<string | null>(null)
  useEffect(() => {
    if (data) setF(data)
  }, [data])
  useEffect(() => {
    if (!data?.has_logo) return
    fetch('/api/settings/company/logo', { headers: { Authorization: `Bearer ${getToken()}` } })
      .then((r) => (r.ok ? r.blob() : null))
      .then((b) => b && setLogoUrl(URL.createObjectURL(b)))
  }, [data?.has_logo, logoV])
  if (!f) return null
  const set = (k: string, v: any) => setF({ ...f, [k]: v })

  async function save(extra: any = {}) {
    try {
      const body = { ...f, ...extra }
      for (const k of ['id', 'created_at', 'updated_at', 'has_logo', 'logo_mime']) delete body[k]
      body.hours_per_day = String(body.hours_per_day)
      const r = await api('/settings/company', { method: 'PUT', body })
      qc.setQueryData(['company'], r)
      notifyOk('Zapisano ustawienia firmy')
    } catch (e) {
      notifyError(e)
    }
  }

  return (
    <Stack>
      <Card withBorder>
        <Text fw={600} mb="sm">
          Dane firmy (nagłówek oferty)
        </Text>
        <SimpleGrid cols={{ base: 1, sm: 2 }}>
          <TextInput label="Nazwa firmy" value={f.name} disabled={!isAdmin} onChange={(e) => set('name', e.currentTarget.value)} />
          <TextInput label="NIP" value={f.tax_id} disabled={!isAdmin} onChange={(e) => set('tax_id', e.currentTarget.value)} />
          <TextInput label="Telefon" value={f.phone} disabled={!isAdmin} onChange={(e) => set('phone', e.currentTarget.value)} />
          <TextInput label="E-mail" value={f.email} disabled={!isAdmin} onChange={(e) => set('email', e.currentTarget.value)} />
          <TextInput label="Strona www" value={f.website} disabled={!isAdmin} onChange={(e) => set('website', e.currentTarget.value)} />
          <TextInput label="Rachunek bankowy" value={f.bank_account} disabled={!isAdmin} onChange={(e) => set('bank_account', e.currentTarget.value)} />
        </SimpleGrid>
        <Textarea mt="sm" label="Adres" autosize value={f.address} disabled={!isAdmin} onChange={(e) => set('address', e.currentTarget.value)} />
        <Group mt="md" align="flex-end">
          {logoUrl && <Image src={logoUrl} h={50} w="auto" fit="contain" />}
          {isAdmin && (
            <FileButton
              accept="image/png,image/jpeg"
              onChange={async (file) => {
                if (!file) return
                const form = new FormData()
                form.append('file', file)
                try {
                  await api('/settings/company/logo', { form, method: 'POST' })
                  qc.invalidateQueries({ queryKey: ['company'] })
                  setLogoV(logoV + 1)
                  notifyOk('Wgrano logo')
                } catch (e) {
                  notifyError(e)
                }
              }}
            >
              {(props) => (
                <Button variant="default" {...props}>
                  Wgraj logo (PNG/JPG)
                </Button>
              )}
            </FileButton>
          )}
          <ColorInput label="Kolor oferty" w={160} value={f.offer_color} disabled={!isAdmin} onChange={(v) => set('offer_color', v)} format="hex" />
          <TextInput label="Podpis (imię, nazwisko, funkcja)" value={f.signature_name} disabled={!isAdmin} onChange={(e) => set('signature_name', e.currentTarget.value)} />
        </Group>
      </Card>
      <Card withBorder>
        <Text fw={600} mb="sm">
          Domyślne warunki ofert
        </Text>
        <SimpleGrid cols={{ base: 1, sm: 3 }}>
          <NumberInput label="Ważność oferty [dni]" min={1} value={f.offer_validity_days} disabled={!isAdmin} onChange={(v) => set('offer_validity_days', Number(v))} />
          <TextInput label="Prefiks numeru projektu" value={f.project_number_prefix} disabled={!isAdmin} onChange={(e) => set('project_number_prefix', e.currentTarget.value)} />
        </SimpleGrid>
        <Textarea mt="sm" label="Warunki płatności" autosize value={f.payment_terms} disabled={!isAdmin} onChange={(e) => set('payment_terms', e.currentTarget.value)} />
        <Textarea mt="sm" label="Warunki gwarancji" autosize value={f.warranty_terms} disabled={!isAdmin} onChange={(e) => set('warranty_terms', e.currentTarget.value)} />
        <Textarea mt="sm" label="Wyłączenia z zakresu" autosize value={f.exclusions} disabled={!isAdmin} onChange={(e) => set('exclusions', e.currentTarget.value)} />
        <TextInput mt="sm" label="Stopka oferty" value={f.offer_footer} disabled={!isAdmin} onChange={(e) => set('offer_footer', e.currentTarget.value)} />
      </Card>
      <Card withBorder>
        <Text fw={600} mb="sm">
          Domyślne ustawienia nowych wycen
        </Text>
        <SimpleGrid cols={{ base: 1, sm: 3 }} mb="md">
          <NumberInput label="Wielkość zespołu" min={1} value={f.crew_size} disabled={!isAdmin} onChange={(v) => set('crew_size', Number(v))} />
          <NumberInput label="Godzin pracy dziennie" min={1} max={24} decimalSeparator="," value={Number(f.hours_per_day)} disabled={!isAdmin} onChange={(v) => set('hours_per_day', v)} />
        </SimpleGrid>
        <Text size="sm" fw={500} mb={4}>
          Domyślne narzuty (kopiowane do każdego nowego projektu)
        </Text>
        <SurchargeEditor value={f.default_surcharges} canEdit={isAdmin} onSave={(rows) => save({ default_surcharges: rows })} />
      </Card>
      {isAdmin && (
        <Group justify="flex-end">
          <Button onClick={() => save()}>Zapisz ustawienia firmy</Button>
        </Group>
      )}
    </Stack>
  )
}

function Users() {
  const qc = useQueryClient()
  const me = useMe()
  const { data = [] } = useQuery({ queryKey: ['users'], queryFn: () => api('/auth/users') })
  const [edit, setEdit] = useState<any | null>(null)
  const isAdmin = me.data?.role === 'admin'
  const ROLES = [
    { value: 'admin', label: 'Administrator' },
    { value: 'estimator', label: 'Kosztorysant (edycja)' },
    { value: 'viewer', label: 'Podgląd' },
  ]
  return (
    <Stack>
      <Table striped>
        <Table.Thead>
          <Table.Tr>
            <Table.Th>Imię i nazwisko</Table.Th>
            <Table.Th>E-mail</Table.Th>
            <Table.Th>Rola</Table.Th>
            <Table.Th>Status</Table.Th>
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {data.map((u: any) => (
            <Table.Tr key={u.id} className={isAdmin ? 'clickable' : ''} onClick={() => isAdmin && setEdit({ ...u, password: '' })}>
              <Table.Td>{u.name}</Table.Td>
              <Table.Td>{u.email}</Table.Td>
              <Table.Td>{ROLES.find((r) => r.value === u.role)?.label}</Table.Td>
              <Table.Td>{u.active ? <Badge color="teal">aktywny</Badge> : <Badge color="gray">nieaktywny</Badge>}</Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
      {isAdmin && (
        <Button w="fit-content" onClick={() => setEdit({ email: '', name: '', role: 'estimator', password: '', active: true })}>
          Dodaj użytkownika
        </Button>
      )}
      <Modal opened={!!edit} onClose={() => setEdit(null)} title={edit?.id ? 'Edycja użytkownika' : 'Nowy użytkownik'}>
        {edit && (
          <Stack>
            <TextInput label="E-mail" value={edit.email} disabled={!!edit.id} onChange={(e) => setEdit({ ...edit, email: e.currentTarget.value })} />
            <TextInput label="Imię i nazwisko" value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.currentTarget.value })} />
            <Select label="Rola" data={ROLES} value={edit.role} onChange={(v) => setEdit({ ...edit, role: v })} allowDeselect={false} />
            <Select
              label="Status"
              data={[
                { value: 'true', label: 'aktywny' },
                { value: 'false', label: 'nieaktywny' },
              ]}
              value={String(edit.active)}
              onChange={(v) => setEdit({ ...edit, active: v === 'true' })}
              allowDeselect={false}
            />
            <PasswordInput label={edit.id ? 'Nowe hasło (opcjonalnie; użytkownik zmieni je przy logowaniu)' : 'Hasło startowe (min. 10 znaków; użytkownik zmieni je przy logowaniu)'} value={edit.password} onChange={(e) => setEdit({ ...edit, password: e.currentTarget.value })} />
            <Button
              onClick={async () => {
                try {
                  const body = { ...edit, password: edit.password || null }
                  if (edit.id) await api(`/auth/users/${edit.id}`, { method: 'PUT', body })
                  else await api('/auth/users', { body })
                  qc.invalidateQueries({ queryKey: ['users'] })
                  setEdit(null)
                } catch (e) {
                  notifyError(e)
                }
              }}
            >
              Zapisz
            </Button>
          </Stack>
        )}
      </Modal>
    </Stack>
  )
}

function Account() {
  const [f, setF] = useState({ old_password: '', new_password: '' })
  return (
    <Stack maw={360}>
      <PasswordInput label="Obecne hasło" value={f.old_password} onChange={(e) => setF({ ...f, old_password: e.currentTarget.value })} />
      <PasswordInput label="Nowe hasło (min. 10 znaków, litery i cyfry)" value={f.new_password} onChange={(e) => setF({ ...f, new_password: e.currentTarget.value })} />
      <Button
        onClick={async () => {
          try {
            const r = await api<{ access_token: string }>('/auth/change-password', { body: f })
            setToken(r.access_token) // pozostałe sesje tego konta zostały wylogowane
            notifyOk('Zmieniono hasło. Inne sesje tego konta zostały wylogowane.')
            setF({ old_password: '', new_password: '' })
          } catch (e) {
            notifyError(e)
          }
        }}
      >
        Zmień hasło
      </Button>
    </Stack>
  )
}

function Backup() {
  const log = useQuery({ queryKey: ['audit'], queryFn: () => api('/admin/audit?limit=100') })
  return (
    <Stack>
      <Alert>
        Eksport JSON to wgląd w dane (projekty, wersje, materiały, ceny, zestawy, klientów, bez haseł i logo). To nie
        jest kopia zapasowa: nie da się z niego odtworzyć bazy. Kopia bazy SQLite powstaje automatycznie przy każdym
        uruchomieniu start.bat (katalog backend\backups). Ręcznie: python -m app.backup create, odtworzenie: python -m
        app.backup restore PLIK --yes (opis w README).
      </Alert>
      <Button w="fit-content" onClick={() => download('/admin/backup').catch(notifyError)}>
        Pobierz eksport danych (JSON)
      </Button>
      <Title order={5}>Dziennik operacji (ostatnie 100)</Title>
      <div className="table-scroll">
        <Table striped>
          <Table.Tbody>
            {(log.data || []).map((a: any, i: number) => (
              <Table.Tr key={i}>
                <Table.Td style={{ whiteSpace: 'nowrap' }}>{fmtDateTime(a.ts)}</Table.Td>
                <Table.Td>{a.user}</Table.Td>
                <Table.Td>
                  {a.action} · {a.entity} {a.entity_id ?? ''}
                </Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      </div>
    </Stack>
  )
}

export default function Settings() {
  const me = useMe()
  const isAdmin = me.data?.role === 'admin'
  return (
    <Stack>
      <Title order={2}>Ustawienia</Title>
      <Card withBorder>
        <Tabs defaultValue="company">
          <Tabs.List mb="md">
            <Tabs.Tab value="company">Firma i oferty</Tabs.Tab>
            <Tabs.Tab value="users">Użytkownicy</Tabs.Tab>
            <Tabs.Tab value="account">Moje konto</Tabs.Tab>
            {isAdmin && <Tabs.Tab value="backup">Kopie zapasowe i dziennik</Tabs.Tab>}
          </Tabs.List>
          <Tabs.Panel value="company">
            <Company isAdmin={isAdmin} />
          </Tabs.Panel>
          <Tabs.Panel value="users">
            <Users />
          </Tabs.Panel>
          <Tabs.Panel value="account">
            <Account />
          </Tabs.Panel>
          {isAdmin && (
            <Tabs.Panel value="backup">
              <Backup />
            </Tabs.Panel>
          )}
        </Tabs>
      </Card>
    </Stack>
  )
}
