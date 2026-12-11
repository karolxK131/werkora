import { Alert, Badge, Button, Divider, Group, Stack, Text, TextInput } from '@mantine/core'
import { useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useIsAdmin } from '../App'
import { api, download, fmtDateTime, notifyError, notifyOk } from '../api'
import { CrudPage } from '../components/CrudPage'

/** Prawa klienta z RODO (E7-04b): eksport danych i anonimizacja na wniosek – tylko Właściciel i Administrator. */
function ClientGdpr({ row, close }: { row: any; close: () => void }) {
  const qc = useQueryClient()
  const [confirm, setConfirm] = useState('')
  const [open, setOpen] = useState(false)
  if (row.anonymized_at)
    return (
      <Alert color="gray">
        Klient zanonimizowany {fmtDateTime(row.anonymized_at)}. Wystawione mu oferty są przechowywane do końca okresu
        przechowywania (ustawienia firmy), potem usuwane automatycznie.
      </Alert>
    )
  return (
    <Stack gap="xs">
      <Divider label="Dane osobowe (RODO)" labelPosition="left" />
      <Group>
        <Button size="xs" variant="light" onClick={() => download(`/clients/${row.id}/export`).catch(notifyError)}>
          Pobierz wszystkie dane klienta (ZIP)
        </Button>
        <Button size="xs" variant="light" color="red" onClick={() => setOpen(!open)}>
          Anonimizuj na wniosek klienta…
        </Button>
      </Group>
      {open && (
        <Alert color="red" title="Anonimizacja jest nieodwracalna">
          <Text size="sm">
            Dane osobowe znikną z kartoteki, projektów tego klienta, wersji roboczych i dziennika. Wystawione oferty (PDF) i
            zatwierdzone wersje zostaną zatrzymane do końca okresu przechowywania – mogą być potrzebne przy roszczeniach.
            Przed anonimizacją pobierz dane, jeśli klient prosi także o ich kopię.
          </Text>
          <TextInput mt="xs" label={`Wpisz nazwę klienta: ${row.name}`} value={confirm} onChange={(e) => setConfirm(e.currentTarget.value)} />
          <Button
            mt="xs"
            color="red"
            disabled={confirm.trim() !== row.name.trim()}
            onClick={async () => {
              try {
                const r = await api(`/clients/${row.id}/anonymize`, { body: { confirm_name: confirm } })
                notifyOk(`Zanonimizowano. Projekty: ${r.projects}, zatrzymane oferty: ${r.retained_offers} (na ${r.retention_years} lat).`)
                qc.invalidateQueries({ queryKey: ['clients'] })
                close()
              } catch (e) {
                notifyError(e)
              }
            }}
          >
            Anonimizuj
          </Button>
        </Alert>
      )}
    </Stack>
  )
}

export default function Clients() {
  const isAdmin = useIsAdmin()
  return (
    <CrudPage
      title="Klienci"
      endpoint="/clients"
      canDelete
      empty={{ name: '', contact_person: '', email: '', phone: '', address: '', tax_id: '', notes: '' }}
      extra={isAdmin ? (row, close) => <ClientGdpr row={row} close={close} /> : undefined}
      fields={[
        { key: 'name', label: 'Nazwa / imię i nazwisko', list: true, render: (r) => (r.anonymized_at ? <Badge color="gray">{r.name}</Badge> : r.name) },
        { key: 'contact_person', label: 'Osoba kontaktowa', list: true },
        { key: 'phone', label: 'Telefon', list: true },
        { key: 'email', label: 'E-mail', list: true },
        { key: 'tax_id', label: 'NIP', more: true },
        { key: 'address', label: 'Adres', type: 'textarea' },
        { key: 'notes', label: 'Notatki', type: 'textarea', more: true },
      ]}
    />
  )
}
